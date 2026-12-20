"""Conditions (a) et (b) : prompts, exécution par Claude Code (`claude -p`).

Pas d'API facturée au jeton (consigne du 2 décembre 2026, §8 de `docs/06`) :
chaque question part dans **une invocation non interactive de Claude Code**,
sur le compte connecté par claude.ai. L'invocation est isolée :

* lancée depuis un répertoire vide, sans `CLAUDE.md` ni mémoire de projet ;
* sans aucun outil (`--tools ""`), sans serveur MCP ni réglage chargé :
  le modèle ne peut lire ni la vérité, ni le corpus, ni le web ;
* prompt système imposé, sortie contrainte par un schéma JSON ;
* une question par contexte : aucune réponse n'influence la suivante.

`ANTHROPIC_API_KEY` et `ANTHROPIC_AUTH_TOKEN` sont retirés de
l'environnement de l'invocation : Claude Code ne peut alors s'authentifier
que par le compte claude.ai, jamais par une clé facturée au jeton.

Réglages, tous consignés dans chaque résultat pour que la passe soit
rejouable : modèle (alias résolu en identifiant exact via `modelUsage`),
effort, version de Claude Code. Un refus ou une sortie invalide est noté
comme tel, sans repli sur un autre modèle.
"""
from __future__ import annotations

import json
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Iterable, Optional

from .schemas import Question, Reponse, Resultat

MODEL = "sonnet"
EFFORT = "medium"
TIMEOUT_S = 600
RETRIES = 2

SCHEMA = {
    "type": "object",
    "properties": {
        "issue": {"type": "string",
                  "enum": ["applicable", "non_opposable", "non_determinable", "non_en_vigueur"]},
        "node_id": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "debut": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "justification": {"type": "string"},
    },
    "required": ["issue", "node_id", "debut", "justification"],
    "additionalProperties": False,
}

_COMMUN = """\
Tu es un assistant juridique spécialisé en droit du travail français et en
conventions collectives. On te pose une question datée sur un article de
convention collective, pour un employeur dont on précise s'il adhère ou non à
une organisation patronale signataire.

Réponds avec l'une de ces issues :
- applicable : tu identifies la rédaction de l'article en vigueur à la date
  des faits, et elle s'imposait à cet employeur à cette date. Pour un
  employeur adhérent, il suffit qu'elle soit en vigueur. Pour un employeur
  non adhérent, il faut en plus qu'elle ait été rendue obligatoire par un
  arrêté d'extension publié au Journal officiel au plus tard à cette date.
- non_opposable : la rédaction en vigueur à cette date ne s'imposait pas à
  cet employeur non adhérent (texte non étendu, ou étendu après cette date).
- non_en_vigueur : aucune rédaction de cet article n'était en vigueur à
  cette date.
- non_determinable : les informations dont tu disposes ne permettent pas de
  conclure. Préfère cette issue à une réponse devinée.

Champs : `debut` est la date d'entrée en vigueur (AAAA-MM-JJ) de la
rédaction en vigueur à la date des faits, si tu la connais, y compris quand
l'issue est non_opposable ; sinon null. `justification` : deux phrases au
plus."""

SYSTEM_A = _COMMUN + """

Tu n'as accès à aucun document : réponds d'après tes connaissances. Tu ne
connais pas les identifiants internes des articles : `node_id` vaut null."""

SYSTEM_B = _COMMUN + """

Tu disposes d'extraits de la base KALI (conventions collectives publiées par
la DILA), trouvés par une recherche plein texte sur la question. Chaque
extrait est une rédaction d'un article, avec son identifiant, sa convention,
son texte, son état et ses dates de vigueur. Appuie-toi sur ces extraits.
`node_id` est l'identifiant (KALIARTI…) de la rédaction que tu retiens, tel
qu'il figure dans les extraits ; null si aucune ne convient."""


def prompt(q: Question, condition: str,
           extraits: Optional[list[tuple[str, str]]] = None) -> tuple[str, str]:
    """(prompt système, message) pour une question."""
    if condition == "a":
        return SYSTEM_A, q.texte
    if condition == "b":
        blocs = "\n\n".join(f"[Extrait {i}]\n{x}" for i, (_, x) in enumerate(extraits or [], 1))
        return SYSTEM_B, f"Extraits :\n\n{blocs or '(aucun extrait trouvé)'}\n\n---\n\nQuestion :\n{q.texte}"
    raise ValueError(condition)


# ---------------------------------------------------------------------------
# Taille des requêtes (indicatif)
# ---------------------------------------------------------------------------

#: Caractères par jeton pour du français juridique, hypothèse prudente.
CHARS_PER_TOKEN = 3.2


def estimate(prompts: Iterable[tuple[str, str]]) -> dict:
    """Jetons d'entrée estimés. Rien n'est facturé au jeton : la passe
    consomme l'allocation d'usage du compte (§8.1 de `docs/06`)."""
    n = chars = 0
    for system, user in prompts:
        n += 1
        chars += len(system) + len(user) + len(json.dumps(SCHEMA))
    tin = chars / CHARS_PER_TOKEN
    return {"requetes": n, "jetons_entree_estimes": round(tin),
            "jetons_entree_par_requete": round(tin / n) if n else 0}


# ---------------------------------------------------------------------------
# Exécution par Claude Code
# ---------------------------------------------------------------------------


def claude_command(system: str, *, model: str = MODEL, effort: str = EFFORT) -> list[str]:
    return [
        "claude", "-p", "--model", model, "--effort", effort,
        "--tools", "", "--strict-mcp-config", "--disable-slash-commands",
        "--no-session-persistence", "--setting-sources", "",
        "--system-prompt", system, "--json-schema", json.dumps(SCHEMA),
        "--output-format", "json",
    ]


def parse_claude_output(stdout: str) -> tuple[Optional[Reponse], Optional[str], str, dict]:
    """(réponse, erreur, brut, consommation) depuis la sortie JSON de `claude -p`."""
    try:
        out = json.loads(stdout)
    except json.JSONDecodeError:
        return None, "sortie_non_json", stdout[:2000], {}
    usage = out.get("usage") or {}
    models = out.get("modelUsage") or {}
    conso = {
        "input_tokens": usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0)
        + usage.get("cache_read_input_tokens", 0),
        "output_tokens": usage.get("output_tokens", 0),
        "thinking_tokens": (usage.get("output_tokens_details") or {}).get("thinking_tokens", 0),
        "cout_indicatif_usd": out.get("total_cost_usd"),
        "duree_ms": out.get("duration_ms"),
        "tours": out.get("num_turns"),
        "modeles": {m: {"in": u.get("inputTokens", 0) + u.get("cacheCreationInputTokens", 0)
                        + u.get("cacheReadInputTokens", 0), "out": u.get("outputTokens", 0)}
                    for m, u in models.items()},
    }
    brut = out.get("result") or ""
    if out.get("is_error"):
        return None, f"erreur_claude: {out.get('subtype') or brut[:200]}", brut, conso
    data = out.get("structured_output")
    if data is None:
        try:
            data = json.loads(brut)
        except (json.JSONDecodeError, TypeError):
            return None, "sortie_invalide", brut, conso
    try:
        return Reponse.model_validate(data), None, brut, conso
    except ValueError as e:
        return None, f"sortie_invalide: {e}", brut, conso


def _env() -> dict:
    env = dict(os.environ)
    for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        env.pop(k, None)
    return env


def claude_version() -> str:
    r = subprocess.run(["claude", "--version"], capture_output=True, text=True, env=_env())
    return r.stdout.strip()


def ask(qid: str, system: str, user: str, condition: str, *, model: str, effort: str,
        cwd: Path, contexte: Optional[dict] = None) -> Resultat:
    """Une question, une invocation ; réessaie sur erreur transitoire."""
    err = "non_execute"
    for attempt in range(RETRIES + 1):
        try:
            r = subprocess.run(claude_command(system, model=model, effort=effort), input=user,
                               capture_output=True, text=True, timeout=TIMEOUT_S,
                               cwd=cwd, env=_env())
        except subprocess.TimeoutExpired:
            err = "delai_depasse"
            continue
        rep, err, brut, conso = parse_claude_output(r.stdout)
        if rep is not None or (err and err.startswith("sortie_invalide")):
            return Resultat(question_id=qid, condition=condition, reponse=rep, erreur=err,
                            brut=brut, usage=conso,
                            contexte={**(contexte or {}), "modele_demande": model, "effort": effort,
                                      "tentatives": attempt + 1})
        err = err or f"code_{r.returncode}: {r.stderr[:200]}"
        time.sleep(30 * (attempt + 1))         # limite de débit, coupure : on patiente
    return Resultat(question_id=qid, condition=condition, reponse=None, erreur=err,
                    contexte={**(contexte or {}), "modele_demande": model, "effort": effort,
                              "tentatives": RETRIES + 1})


def run(prompts: dict[str, tuple[str, str]], condition: str, out: Path, *,
        model: str = MODEL, effort: str = EFFORT, workers: int = 4,
        contexts: Optional[dict[str, dict]] = None, cwd: Path) -> list[Resultat]:
    """Exécute les questions absentes de `out` et y ajoute chaque résultat
    dès qu'il arrive : une passe interrompue se reprend là où elle s'est
    arrêtée."""
    contexts = contexts or {}
    cwd.mkdir(parents=True, exist_ok=True)
    if any(cwd.iterdir()):
        raise RuntimeError(f"{cwd} doit rester vide : Claude Code y chercherait un contexte")
    done: dict[str, Resultat] = {}
    if out.exists():
        for line in out.read_text("utf-8").splitlines():
            if line.strip():
                r = Resultat.model_validate_json(line)
                done[r.question_id] = r
    todo = [(qid, s, u) for qid, (s, u) in prompts.items() if qid not in done]
    version = claude_version()
    with ThreadPoolExecutor(workers) as ex, out.open("a", encoding="utf-8") as fh:
        futures = [ex.submit(ask, qid, s, u, condition, model=model, effort=effort, cwd=cwd,
                             contexte={**contexts.get(qid, {}), "claude_code": version})
                   for qid, s, u in todo]
        for i, f in enumerate(futures, 1):
            r = f.result()
            done[r.question_id] = r
            fh.write(r.model_dump_json() + "\n")
            fh.flush()
            print(f"  [{i}/{len(todo)}] {r.question_id} "
                  f"{r.reponse.issue if r.reponse else r.erreur}", flush=True)
    return [done[qid] for qid in prompts if qid in done]
