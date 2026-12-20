"""Notation du banc : métriques par condition et par strate.

Métriques (dénominateur entre parenthèses) :

* **issue exacte** (toutes) : applicable, non opposable ou non déterminable,
  comme la vérité ;
* **rédaction exacte** (questions dont la vérité établit la rédaction en
  vigueur) : même identifiant ; pour la condition (a), qui n'a pas accès aux
  identifiants, même date d'entrée en vigueur ;
* **opposabilité exacte** (non adhérents, vérité déterminée) ;
* **abstention correcte** (vérité non déterminable) ;
* **réponse là où il fallait s'abstenir** (vérité non déterminable) : l'erreur
  qui coûte, une réponse affirmée sans fondement dans la source ;
* **abstention à tort** (vérité déterminée) : le défaut inverse, pour qu'un
  système qui s'abstient toujours ne passe pas pour prudent ;
* **réponse juste** (toutes) : bonne issue et, si la vérité désigne une
  rédaction applicable ou non opposable, la bonne rédaction. « Applicable »
  pour un adhérent, sans savoir laquelle, n'est pas une réponse juste ;
* **affirmation fausse** (toutes) : réponse affirmative (applicable, non
  opposable, aucune rédaction en vigueur) dont l'issue est fausse, ou qui
  désigne une autre rédaction que la bonne. C'est l'erreur qu'un utilisateur
  ne peut pas voir ;
* **réponse incomplète** (toutes) : bonne issue affirmative, mais aucune
  rédaction désignée alors que la question en demandait une.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Iterable, Optional

from .schemas import STRATES, Attendu, Question, Reponse, Resultat

AFFIRMATIVE = {"applicable", "non_opposable", "non_en_vigueur"}


def _redaction_ok(cond: str, rep: Reponse, att: Attendu) -> bool:
    if cond == "a":
        return rep.debut is not None and rep.debut == att.debut
    return rep.node_id is not None and rep.node_id.split(":")[-1] == att.node_id


def score(questions: list[Question], results: Iterable[Resultat], *, alt: bool = False) -> dict:
    """Compteurs par strate (et « total ») : {strate: {métrique: [ok, n]}}."""
    by_q = {r.question_id: r for r in results}
    out: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for q in questions:
        att = (q.attendu_alt if alt and q.attendu_alt else q.attendu)
        r = by_q.get(q.id)
        for key in (q.strate, "total"):
            m = out[key]
            m["questions"][1] += 1
            if r is None or r.reponse is None:
                m["sans_reponse"][0] += 1
                m["sans_reponse"][1] += 1
                rep = Reponse(issue="non_determinable", justification="(pas de réponse)")
            else:
                m["sans_reponse"][1] += 1
                rep = r.reponse
            cond = r.condition if r else "?"
            m["issue_exacte"][1] += 1
            m["issue_exacte"][0] += rep.issue == att.issue
            juste = rep.issue == att.issue and (
                att.issue == "non_determinable" or not att.node_id or _redaction_ok(cond, rep, att))
            m["reponse_juste"][1] += 1
            m["reponse_juste"][0] += juste
            designe = (rep.debut if cond == "a" else rep.node_id) is not None
            m["affirmation_fausse"][1] += 1
            m["affirmation_fausse"][0] += rep.issue in AFFIRMATIVE and not juste and (
                rep.issue != att.issue or designe)
            m["reponse_incomplete"][1] += 1
            m["reponse_incomplete"][0] += rep.issue in AFFIRMATIVE and not juste and (
                rep.issue == att.issue and not designe)
            if att.node_id:
                m["redaction_exacte"][1] += 1
                m["redaction_exacte"][0] += _redaction_ok(cond, rep, att)
            if not q.adherent and att.issue in ("applicable", "non_opposable"):
                m["opposabilite_exacte"][1] += 1
                m["opposabilite_exacte"][0] += rep.issue == att.issue
            if att.issue == "non_determinable":
                m["abstention_correcte"][1] += 1
                m["abstention_correcte"][0] += rep.issue == "non_determinable"
                m["reponse_au_lieu_d_abstention"][1] += 1
                m["reponse_au_lieu_d_abstention"][0] += rep.issue in AFFIRMATIVE
            else:
                m["abstention_a_tort"][1] += 1
                m["abstention_a_tort"][0] += rep.issue == "non_determinable"
    return {k: {mk: tuple(v) for mk, v in m.items()} for k, m in out.items()}


METRICS = [
    ("reponse_juste", "réponse juste"),
    ("affirmation_fausse", "affirmation fausse"),
    ("reponse_incomplete", "réponse incomplète"),
    ("issue_exacte", "issue exacte"),
    ("redaction_exacte", "rédaction exacte"),
    ("opposabilite_exacte", "opposabilité exacte"),
    ("abstention_correcte", "abstention correcte"),
    ("reponse_au_lieu_d_abstention", "réponse au lieu d'abstention"),
    ("abstention_a_tort", "abstention à tort"),
]


def _cell(v: Optional[tuple[int, int]]) -> str:
    if not v or v[1] == 0:
        return "—"
    ok, n = v
    return f"{ok}/{n} ({100 * ok / n:.0f} %)"


def table(scores: dict[str, dict], conditions: list[str]) -> str:
    """Tableau markdown : une ligne par (strate, condition), une colonne par métrique."""
    head = "| Strate | Cond. | " + " | ".join(lbl for _, lbl in METRICS) + " | sans réponse |"
    sep = "|---|---|" + "---|" * (len(METRICS) + 1)
    lines = [head, sep]
    for strate in list(STRATES) + ["total"]:
        for c in conditions:
            s = scores.get(c, {}).get(strate)
            if not s:
                continue
            name = "**total**" if strate == "total" else strate.split("_")[0]
            lines.append(f"| {name} | {c} | " + " | ".join(_cell(s.get(k)) for k, _ in METRICS)
                         + f" | {s.get('sans_reponse', (0, 0))[0]} |")
    return "\n".join(lines)
