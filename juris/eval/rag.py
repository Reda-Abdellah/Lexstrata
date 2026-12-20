"""Condition (b) : RAG naïf, BM25 (FTS5 de SQLite) sur toutes les rédactions.

Naïf au sens de l'architecture, pas de l'information : chaque rédaction est
indexée avec ses métadonnées en clair (convention, texte, sections, numéro,
état, dates de vigueur), et le modèle les voit dans les extraits. Ce qui
manque est le **filtre** : la recherche porte sur toutes les rédactions, à
toutes les dates, de toutes les conventions, et la requête est la question
rédigée telle quelle. On mesure ainsi ce que coûte l'absence de filtre
exact, pas l'absence de métadonnées.

L'index est propre au banc (`JURIS_DATA_ROOT/eval/pit_v1/rag_fts.sqlite`),
construit depuis `corpus_xml`, hors de la base évaluée.
"""
from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
from pathlib import Path

from .corpus_xml import BENCH_DIR, CORPUS_PATH

RAG_PATH = BENCH_DIR / "rag_fts.sqlite"
TOP_K = 8
CHUNK_CHARS = 1500

_ETAT = {
    "VIGUEUR": "en vigueur",
    "VIGUEUR_ETEN": "en vigueur, étendu",
    "VIGUEUR_NON_ETEN": "en vigueur, non étendu",
    "REMPLACE": "remplacé",
    "ABROGE": "abrogé",
    "MODIFIE": "modifié",
    "PERIME": "périmé",
}

_STOP = set("""
a au aux avec ce ces cet cette dans de des du elle en est et etait il la le les leur
lui ou par pas pour qu que qui sa se ses son sur ta te un une vos votre a l d s n
quelle quel quels quelles cet cette date faits fait texte article employeur
organisation patronale signataire adherent non emplacement section convention
collective idcc redaction vigueur applicable
""".split())


def header(r: sqlite3.Row) -> str:
    sections = [max(lv, key=lambda x: x.get("debut") or "")["titre"]
                for lv in json.loads(r["sections"] or "[]") if lv]
    etat = _ETAT.get(r["etat"] or "", r["etat"] or "?")
    return (
        f"Identifiant : {r['id']}\n"
        f"Convention : IDCC {r['idcc'] or '?'} — {r['cont_titre'] or '?'}\n"
        f"Texte : {r['texte_titre'] or '?'}\n"
        f"Emplacement : {' > '.join(sections) or '(pas de section)'}\n"
        f"Article {r['num'] or '?'} — {etat} — en vigueur du {r['debut'] or '(non précisé)'} "
        f"au {r['fin'] or '(non précisé)'}"
    )


def build_index(out: Path = RAG_PATH, corpus: Path = CORPUS_PATH, *, force: bool = False) -> dict:
    """Index FTS5 : une ligne par rédaction, en-tête + texte intégral. Idempotent."""
    stamp = str(corpus.stat().st_mtime_ns)
    if out.exists() and not force:
        db = sqlite3.connect(out)
        try:
            row = db.execute("SELECT value FROM meta WHERE key='corpus'").fetchone()
        except sqlite3.OperationalError:
            row = None
        n = db.execute("SELECT COUNT(*) FROM chunks").fetchone()[0] if row else 0
        db.close()
        if row and row[0] == stamp:
            return {"statut": "à jour", "redactions": n}
    if out.exists():
        out.unlink()
    src = sqlite3.connect(f"file:{corpus}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    db = sqlite3.connect(out)
    db.executescript("""
        CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE chunks (id TEXT PRIMARY KEY, extrait TEXT);
        CREATE VIRTUAL TABLE fts USING fts5(id UNINDEXED, contenu,
            tokenize = 'unicode61 remove_diacritics 2');
    """)
    n = 0
    batch_c, batch_f = [], []
    for r in src.execute("SELECT * FROM articles"):
        h = header(r)
        body = r["text"] or ""
        extrait = h + "\n" + (body[:CHUNK_CHARS] + (" […]" if len(body) > CHUNK_CHARS else ""))
        batch_c.append((r["id"], extrait))
        batch_f.append((r["id"], h + "\n" + body))
        n += 1
        if len(batch_c) >= 5000:
            db.executemany("INSERT INTO chunks VALUES (?,?)", batch_c)
            db.executemany("INSERT INTO fts(id, contenu) VALUES (?,?)", batch_f)
            batch_c, batch_f = [], []
    db.executemany("INSERT INTO chunks VALUES (?,?)", batch_c)
    db.executemany("INSERT INTO fts(id, contenu) VALUES (?,?)", batch_f)
    db.execute("INSERT INTO fts(fts) VALUES ('optimize')")
    db.execute("INSERT INTO meta VALUES ('corpus', ?)", (stamp,))
    db.commit()
    db.close()
    src.close()
    return {"statut": "construit", "redactions": n}


def _fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def query_of(question_text: str) -> str:
    """Requête BM25 : les mots de la question, sans mots vides, en OU."""
    toks = re.findall(r"\w+", _fold(question_text))
    seen = dict.fromkeys(t for t in toks if t not in _STOP)
    return " OR ".join(f'"{t}"' for t in seen)


class Retriever:
    def __init__(self, path: Path = RAG_PATH) -> None:
        if not path.exists():
            raise FileNotFoundError(f"{path} absent : `scripts/banc.py bench rag-index`")
        self.db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)

    def search(self, question_text: str, k: int = TOP_K) -> list[tuple[str, str]]:
        """(identifiant, extrait) des k rédactions les mieux classées."""
        q = query_of(question_text)
        rows = self.db.execute(
            "SELECT f.id, c.extrait FROM fts f JOIN chunks c ON c.id = f.id "
            "WHERE fts MATCH ? ORDER BY bm25(fts) LIMIT ?",
            (q, k),
        ).fetchall()
        return [(r[0], r[1]) for r in rows]
