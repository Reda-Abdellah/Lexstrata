"""Banc point-in-time v1 — point d'entrée.

    scripts/banc.py bench corpus          # relit les XML du miroir (≈ 4 min)
    scripts/banc.py bench questions       # tire les questions et leur vérité (≈ 30 s)
    scripts/banc.py bench rag-index       # index BM25 du RAG naïf
    scripts/banc.py bench retrieval       # rappel du RAG à k, sans modèle
    scripts/banc.py bench estimate        # taille des requêtes de (a) et (b), sans appel
    scripts/banc.py bench run -c c        # condition (c) : la base, par pit
    scripts/banc.py bench run -c a --execute [--limit N] [--model sonnet]   # claude -p
    scripts/banc.py bench score           # tableau par condition et par strate
    scripts/banc.py bench verif           # feuille de vérification Légifrance
    scripts/banc.py bench audit-extension # étage 2 contre la vérité, fonds entier

Tout est écrit sous `JURIS_DATA_ROOT/eval/pit_v1/`. Les questions sont figées
une fois tirées : `questions --force` les retire (même graine, même corpus
→ mêmes questions).
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import datetime
from pathlib import Path

from ..config import base_par_defaut
from .corpus_xml import BENCH_DIR, CORPUS_PATH, build_corpus, connect
from .schemas import STRATES, Question, Resultat

QUESTIONS = BENCH_DIR / "questions_v1.jsonl"
INFO = BENCH_DIR / "questions_v1.info.json"
RUNS = BENCH_DIR / "runs"


def load_questions(path: Path = QUESTIONS) -> list[Question]:
    if not path.exists():
        sys.exit(f"{path} absent : `scripts/banc.py bench questions`")
    return [Question.model_validate_json(l) for l in path.read_text("utf-8").splitlines() if l]


def _write_run(cond: str, results: list[Resultat], tag: str = "") -> Path:
    RUNS.mkdir(parents=True, exist_ok=True)
    p = RUNS / f"{cond}{('_' + tag) if tag else ''}_{datetime.now():%Y%m%d-%H%M%S}.jsonl"
    p.write_text("".join(r.model_dump_json() + "\n" for r in results), "utf-8")
    return p


def latest_run(cond: str) -> Path | None:
    runs = sorted(RUNS.glob(f"{cond}_*.jsonl")) if RUNS.exists() else []
    return runs[-1] if runs else None


def cmd_corpus(a):
    print(json.dumps(build_corpus(force=a.force), ensure_ascii=False, indent=2))


def cmd_questions(a):
    if QUESTIONS.exists() and not a.force:
        print(f"{QUESTIONS} existe déjà : questions figées (--force pour retirer)")
        return
    from .questions import sample
    from .truth import Truth
    qs, info = sample(Truth(connect()), per_stratum=a.per_stratum, seed=a.seed)
    QUESTIONS.write_text("".join(q.model_dump_json() + "\n" for q in qs), "utf-8")
    info["questions"] = len(qs)
    info["tirees_le"] = datetime.now().isoformat(timespec="seconds")
    INFO.write_text(json.dumps(info, ensure_ascii=False, indent=2), "utf-8")
    print(json.dumps(info, ensure_ascii=False, indent=2))


def cmd_rag_index(a):
    from .rag import build_index
    print(json.dumps(build_index(force=a.force), ensure_ascii=False))


RAG_CACHE = BENCH_DIR / "rag_k{k}.jsonl"


def _search_one(args):
    from .rag import Retriever
    qid, text, k = args
    global _RET
    if "_RET" not in globals():
        _RET = Retriever()
    return qid, _RET.search(text, k=k)


def retrieve(qs: list[Question], k: int, workers: int = 8) -> dict[str, list[tuple[str, str]]]:
    """Extraits du RAG naïf pour chaque question, depuis le cache s'il existe.

    La recherche est déterministe (index figé, requête = texte de la question) ;
    la mettre en cache évite de la refaire entre l'estimation et l'exécution.
    """
    path = Path(str(RAG_CACHE).format(k=k))
    cache: dict[str, list] = {}
    if path.exists():
        for l in path.read_text("utf-8").splitlines():
            r = json.loads(l)
            cache[r["id"]] = [tuple(x) for x in r["extraits"]]
    todo = [(q.id, q.texte, k) for q in qs if q.id not in cache]
    if todo:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(workers) as ex, path.open("a", encoding="utf-8") as fh:
            for qid, hits in ex.map(_search_one, todo):
                cache[qid] = hits
                fh.write(json.dumps({"id": qid, "extraits": hits}, ensure_ascii=False) + "\n")
                fh.flush()
    return cache


def cmd_retrieval(a):
    qs = load_questions()
    cache = retrieve(qs, a.k, a.workers)
    per: dict[str, list[int]] = {}
    for q in qs:
        ids = [i for i, _ in cache[q.id]]
        ok_node = q.attendu.node_id in ids if q.attendu.node_id else None
        ok_chron = bool(set(ids) & set(q.chronique))
        for key in (q.strate, "total"):
            s = per.setdefault(key, [0, 0, 0, 0])
            if ok_node is not None:
                s[0] += ok_node
                s[1] += 1
            s[2] += ok_chron
            s[3] += 1
    print(f"Rappel du RAG naïf à k = {a.k} (rédaction attendue | une rédaction de la chronique)")
    for key in list(STRATES) + ["total"]:
        if key in per:
            a1, n1, a2, n2 = per[key]
            print(f"  {key:22} {a1}/{n1} ({100 * a1 / max(n1, 1):.0f} %)   {a2}/{n2} ({100 * a2 / n2:.0f} %)")


def _prompts(cond: str, qs: list[Question]) -> tuple[dict[str, tuple[str, str]], dict[str, dict]]:
    from .llm import prompt
    from .rag import TOP_K
    prompts, ctx = {}, {}
    cache = retrieve(qs, TOP_K) if cond == "b" else {}
    for q in qs:
        if cond == "b":
            ex = cache[q.id]
            prompts[q.id] = prompt(q, "b", ex)
            ctx[q.id] = {"recuperes": [i for i, _ in ex]}
        else:
            prompts[q.id] = prompt(q, "a")
    return prompts, ctx


def cmd_estimate(a):
    from .llm import estimate
    qs = load_questions()
    for cond in ("a", "b"):
        prompts, _ = _prompts(cond, qs)
        print(f"({cond}) " + json.dumps(estimate(prompts.values()), ensure_ascii=False))


def _select(qs: list[Question], a) -> list[Question]:
    if a.ids:
        wanted = set(a.ids.split(","))
        qs = [q for q in qs if q.id in wanted]
    if a.limit:
        # pilote : les premières questions de chaque strate, pour garder le mélange
        by: dict[str, list[Question]] = {}
        for q in qs:
            by.setdefault(q.strate, []).append(q)
        qs = [q for s in by.values() for q in s[: max(1, a.limit // len(by))]]
    return qs


def cmd_run(a):
    qs = _select(load_questions(), a)
    if a.condition == "c":
        from .base_pit import BaseCondition
        bc = BaseCondition(a.db, include_inherited=a.include_inherited,
                           read_anomalies=not a.ignore_anomalies,
                           close_by_successor=a.close_by_successor)
        res = [bc.answer(q) for q in qs]
        bc.close()
        p = _write_run(a.condition, res, a.tag)
        print(f"{len(res)} réponses → {p}")
        return
    from .llm import estimate, run
    prompts, ctx = _prompts(a.condition, qs)
    print(json.dumps({**estimate(prompts.values()), "modele": a.model, "effort": a.effort},
                     ensure_ascii=False))
    if not a.execute:
        print("estimation seule : ajouter --execute pour lancer Claude Code")
        return
    RUNS.mkdir(parents=True, exist_ok=True)
    tag = a.tag or a.model
    out = Path(a.out) if a.out else RUNS / f"{a.condition}_{tag}_{datetime.now():%Y%m%d-%H%M%S}.jsonl"
    res = run(prompts, a.condition, out, model=a.model, effort=a.effort, workers=a.workers,
              contexts=ctx, cwd=BENCH_DIR / "claude_cwd")
    print(f"{len(res)} réponses → {out}")


def cmd_score(a):
    from .scoring import score, table
    qs = load_questions()
    runs: dict[str, list[Resultat]] = {}
    for cond in ("a", "b", "c"):
        p = Path(getattr(a, f"run_{cond}")) if getattr(a, f"run_{cond}") else latest_run(cond)
        if not p:
            continue
        runs[cond] = [Resultat.model_validate_json(l) for l in p.read_text("utf-8").splitlines() if l]
        print(f"({cond}) {p.name}", file=sys.stderr)
    # Un pilote ne couvre qu'une partie des questions : on note toutes les
    # conditions sur les questions communes à tous les passages chargés.
    common = set.intersection(*({r.question_id for r in rs} for rs in runs.values())) if runs else set()
    if len(common) < len(qs):
        qs = [q for q in qs if q.id in common]
        print(f"notation restreinte aux {len(qs)} questions communes aux passages", file=sys.stderr)
    scores = {c: score(qs, rs, alt=a.alt) for c, rs in runs.items()}
    print(table(scores, list(runs)))


def cmd_audit(a):
    from .audit import audit_extension
    from .truth import Truth
    out = audit_extension(Truth(connect()), a.db)
    (BENCH_DIR / "audit_extension.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


def cmd_verif(a):
    """Échantillon stratifié pour vérification manuelle sur Légifrance."""
    qs = load_questions()
    rng = random.Random(a.seed)
    lines = [
        "# Vérification manuelle de la vérité du banc sur Légifrance", "",
        "Pour chaque question : ouvrir l'article et le texte, vérifier la rédaction en vigueur",
        "à la date, puis, pour un non adhérent, l'extension du texte qui a introduit la rédaction.",
        "Noter `ok` ou l'écart dans la dernière colonne.", "",
        "| Q | Date | Employeur | IDCC · art. | Attendu | Raison | Article | Texte | Verdict |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for strate in STRATES:
        pool = [q for q in qs if q.strate == strate]
        for q in sorted(rng.sample(pool, min(a.per_stratum, len(pool))), key=lambda q: q.id):
            d, t = q.designation, q.attendu
            node = t.node_id or (q.chronique[0] if q.chronique else "")
            lines.append(
                f"| {q.id} | {q.date} | {'adhérent' if q.adherent else 'non adhérent'} "
                f"| {d.idcc} · {d.num} | {t.issue} {t.node_id or ''} ({t.debut or '—'}) | {t.raison} "
                f"| [{node}](https://www.legifrance.gouv.fr/conv_coll/article/{node}) "
                f"| [{d.texte_cid}](https://www.legifrance.gouv.fr/conv_coll/id/{d.texte_cid}) |  |")
    out = BENCH_DIR / "verification_legifrance.md"
    out.write_text("\n".join(lines) + "\n", "utf-8")
    print(out)


def main() -> None:
    p = argparse.ArgumentParser(prog="scripts/banc.py bench", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("corpus"); s.add_argument("--force", action="store_true"); s.set_defaults(f=cmd_corpus)
    s = sub.add_parser("questions")
    s.add_argument("--per-stratum", type=int, default=40)
    s.add_argument("--seed", type=int, default=20261202)
    s.add_argument("--force", action="store_true")
    s.set_defaults(f=cmd_questions)
    s = sub.add_parser("rag-index"); s.add_argument("--force", action="store_true"); s.set_defaults(f=cmd_rag_index)
    s = sub.add_parser("retrieval")
    s.add_argument("-k", type=int, default=8)
    s.add_argument("--workers", type=int, default=8)
    s.set_defaults(f=cmd_retrieval)
    s = sub.add_parser("estimate"); s.set_defaults(f=cmd_estimate)
    s = sub.add_parser("run")
    s.add_argument("-c", "--condition", choices=["a", "b", "c"], required=True)
    s.add_argument("--execute", action="store_true", help="lance réellement Claude Code (claude -p)")
    s.add_argument("--model", default="sonnet", help="alias ou identifiant de modèle pour claude -p")
    s.add_argument("--effort", default="medium")
    s.add_argument("--workers", type=int, default=4, help="invocations claude -p en parallèle")
    s.add_argument("--out", help="fichier de résultats à compléter (reprise d'une passe)")
    s.add_argument("--limit", type=int, help="pilote : environ N questions, toutes strates")
    s.add_argument("--ids", help="identifiants de questions, séparés par des virgules")
    s.add_argument("--tag", default="", help="suffixe du fichier de résultats")
    s.add_argument("--db", default=str(base_par_defaut()))
    s.add_argument("--include-inherited", action="store_true",
                   help="(c) : extension héritée du texte comptée opposable (pit après DATA-01)")
    s.add_argument("--ignore-anomalies", action="store_true",
                   help="(c) : pit sans lecture des trous, chevauchements et bornes inversées "
                        "consignés (avant ACCES-03)")
    s.add_argument("--close-by-successor", action="store_true",
                   help="(c) : règle R2, rédaction REMPLACE/MODIFIE sans fin close par la suivante")
    s.set_defaults(f=cmd_run)
    s = sub.add_parser("score")
    for c in "abc":
        s.add_argument(f"--run-{c}")
    s.add_argument("--alt", action="store_true", help="vérité alternative (règle du texte introducteur)")
    s.set_defaults(f=cmd_score)
    s = sub.add_parser("audit-extension", help="étage 2 contre la règle R4, fonds entier")
    s.add_argument("--db", default=str(base_par_defaut()))
    s.set_defaults(f=cmd_audit)
    s = sub.add_parser("verif")
    s.add_argument("--per-stratum", type=int, default=5)
    s.add_argument("--seed", type=int, default=7)
    s.set_defaults(f=cmd_verif)
    a = p.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
