"""Index plein texte (FTS5) des articles : trouver de quoi parle un article.

Il sert une seule question : *de quoi* parle-t-on, quand on ne connaît pas
le numéro de l'article. Il ne décide jamais quel texte s'applique. Dans
`PointInTime`, la requête plein texte est un filtre de plus sur l'ensemble
désigné par les filtres exacts (date, IDCC, numéro, opposabilité) ; le
classement BM25 n'ordonne que ce qu'ils ont retenu, et aucune coupe « top k »
n'a lieu avant eux. C'est l'inverse du RAG naïf du banc (`juris/eval/rag.py`),
qui coupe à 8 extraits avant tout filtre.

Forme de l'index, mesurée sur un article sur dix (30 820 articles, 45,8 M
caractères) avant de choisir :

    sans contenu, texte seul             17,3 Mo
    sans contenu, texte + titres         22,1 Mo   ← retenu
    contenu stocké, texte seul           80,5 Mo
    sans contenu, detail=column          10,7 Mo   (perd les expressions exactes)
    sans contenu, prefix='2 3'           38,2 Mo

* **Sans contenu** (`content=''`) : le texte est déjà dans `nodes` ; le
  recopier coûterait 4,6 fois la taille de l'index. L'extrait se calcule en
  Python sur `nodes.text`.
* **Table de correspondance** `nodes_fts_docs` (clé `INTEGER PRIMARY KEY`) :
  le `rowid` implicite de `nodes` peut changer à un `VACUUM` ; une clé
  déclarée, non. Elle porte aussi l'empreinte de ce qui a été indexé, d'où
  l'idempotence : rejouer sans changement amont n'écrit rien.
* **Deux colonnes** : `texte`, et `titres` (chemin convention › texte ›
  section, puis titre de l'article). Le sujet d'un article KALI est souvent
  dans son titre ou sa section (« Période d'essai ») plus que dans son corps.
* **Tokeniseur** `unicode61 remove_diacritics 2` : casse et accents ignorés
  (« periode » trouve « période »). Ni racinisation, ni mots vides : le
  pluriel se cherche par préfixe (`licenci*`).
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
import unicodedata
from pathlib import Path
from typing import Optional

TABLE = "nodes_fts"
DOCS = "nodes_fts_docs"
ETAT = "nodes_fts_etat"

#: Version du format de l'index : tokeniseur, colonnes, règle d'empreinte.
#: La changer fait reconstruire l'index au prochain `indexer()`.
VERSION = "1"
TOKENIZER = "unicode61 remove_diacritics 2"
COLONNES = ("texte", "titres")

_DDL = f"""
CREATE VIRTUAL TABLE IF NOT EXISTS {TABLE} USING fts5(
    texte, titres, content='', contentless_delete=1, tokenize='{TOKENIZER}'
);
CREATE TABLE IF NOT EXISTS {DOCS} (
    id        INTEGER PRIMARY KEY,      -- rowid dans {TABLE}
    node_id   TEXT NOT NULL UNIQUE,
    empreinte TEXT NOT NULL             -- text_hash et titres indexés
);
CREATE TABLE IF NOT EXISTS {ETAT} (key TEXT PRIMARY KEY, value TEXT);
"""


class IndexAbsent(RuntimeError):
    """La base n'a pas d'index plein texte : la recherche ne se replie sur rien."""

    def __init__(self, path: Path | str) -> None:
        super().__init__(
            f"index plein texte absent de {path} : `juris.py index` (ou `build`) "
            "le construit, sur une base ouverte en écriture"
        )


# ---------------------------------------------------------------------------
# Fragments SQL lus par PointInTime
# ---------------------------------------------------------------------------


def clause_filtre() -> str:
    """Condition sur `nodes` : l'article répond à `:requete`."""
    return (f"node_id IN (SELECT d.node_id FROM {DOCS} d WHERE d.id IN "
            f"(SELECT rowid FROM {TABLE} WHERE {TABLE} MATCH :requete))")


def cte_classement() -> str:
    """CTE `m(m_node, m_score)` : tous les articles qui répondent, avec leur
    BM25. Elle est jointe à `nodes` sous les filtres exacts, puis triée."""
    return (f"WITH m AS MATERIALIZED (SELECT d.node_id AS m_node, bm25({TABLE}) AS m_score "
            f"FROM {TABLE} JOIN {DOCS} d ON d.id = {TABLE}.rowid "
            f"WHERE {TABLE} MATCH :requete) ")


def compte_seul() -> str:
    return f"SELECT COUNT(*) FROM {TABLE} WHERE {TABLE} MATCH :requete"


def disponible(store) -> bool:
    names = {r[0] for r in store.query(
        "SELECT name FROM sqlite_master WHERE name IN (?,?,?)", (TABLE, DOCS, ETAT))}
    return names == {TABLE, DOCS, ETAT}


# ---------------------------------------------------------------------------
# Requête : texte libre → expression FTS5 sûre
# ---------------------------------------------------------------------------

_TOKEN = re.compile(r"[^\W_]+")          # ce que unicode61 garde : lettres et chiffres
_MORCEAU = re.compile(r'"([^"]*)"(\*?)|(\S+)')


def _morceaux(texte: str) -> list[tuple[str, list[str], bool]]:
    """('terme' | 'OR', jetons, préfixe) pour chaque morceau de la requête."""
    out: list[tuple[str, list[str], bool]] = []
    for m in _MORCEAU.finditer(texte):
        phrase, star_p, mot = m.group(1), m.group(2), m.group(3)
        if mot in ("OU", "OR"):
            out.append(("OR", [], False))
            continue
        if mot in ("ET", "AND"):
            continue
        raw = phrase if phrase is not None else mot
        star = bool(star_p) if phrase is not None else mot.endswith("*")
        toks = _TOKEN.findall(raw)
        if toks:
            out.append(("terme", toks, star))
    return out


def expression(texte: str, *, champ: Optional[str] = None) -> str:
    """Traduit une requête libre en expression FTS5, sans erreur de syntaxe.

    * des mots : tous requis (ET implicite) ;
    * `"période d'essai"` : expression exacte ; un mot à apostrophe ou à
      tiret (`d'essai`, `L.1234-5`) en est une aussi ;
    * `licenci*` : préfixe ;
    * `OU` (ou `OR`) en capitales entre deux termes : l'un ou l'autre ;
      l'ET lie plus fort que le OU, comme dans FTS5.

    `champ` restreint à une colonne (`texte` ou `titres`). Aucune autre
    syntaxe FTS5 ne passe : chaque terme est cité.
    """
    if champ is not None and champ not in COLONNES:
        raise ValueError(f"champ inconnu : {champ} (attendu : {', '.join(COLONNES)})")
    parts: list[str] = []
    for kind, toks, star in _morceaux(texte):
        if kind == "OR":
            if parts and parts[-1] != "OR":
                parts.append("OR")
            continue
        parts.append('"' + " ".join(toks) + '"' + ("*" if star else ""))
    while parts and parts[-1] == "OR":
        parts.pop()
    if not parts:
        raise ValueError("requête vide : aucun mot à chercher")
    expr = " ".join(parts)
    return f"{{{champ}}} : ({expr})" if champ else expr


# ---------------------------------------------------------------------------
# Extrait : calculé sur nodes.text, l'index ne garde pas le texte
# ---------------------------------------------------------------------------


def _plier(texte: str) -> tuple[str, list[int]]:
    """Texte sans accents ni capitales, et position d'origine de chaque caractère."""
    out: list[str] = []
    pos: list[int] = []
    for i, c in enumerate(texte):
        f = "".join(x for x in unicodedata.normalize("NFD", c)
                    if not unicodedata.combining(x)).lower()
        out.append(f)
        pos.extend([i] * len(f))
    return "".join(out), pos


def extrait(texte: Optional[str], requete: str, largeur: int = 300) -> str:
    """Fenêtre de `largeur` caractères autour du terme le plus long trouvé."""
    if not texte:
        return ""
    plie, pos = _plier(texte)
    termes = sorted(((toks, star) for kind, toks, star in _morceaux(requete) if kind == "terme"),
                    key=lambda t: -len(" ".join(t[0])))
    debut = 0
    for toks, star in termes:
        pat = (r"(?<![^\W_])" + r"[\W_]+".join(re.escape(_plier(t)[0]) for t in toks)
               + ("" if star else r"(?![^\W_])"))
        m = re.search(pat, plie)
        if m:
            debut = pos[m.start()]
            break
    a = max(0, debut - largeur // 3)
    b = min(len(texte), a + largeur)
    corps = " ".join(texte[a:b].split())
    return ("… " if a > 0 else "") + corps + (" …" if b < len(texte) else "")


# ---------------------------------------------------------------------------
# Construction, idempotente
# ---------------------------------------------------------------------------


def titres(title: Optional[str], path: Optional[str]) -> str:
    """Colonne `titres` : chemin convention › texte › section, puis titre."""
    try:
        elems = json.loads(path) if path else []
    except ValueError:
        elems = []
    return " › ".join([e for e in elems if e] + ([title] if title else []))


def _empreinte(text_hash: Optional[str], title: Optional[str], path: Optional[str]) -> str:
    """Empreinte de ce qui est indexé, sur les colonnes brutes : `titres()` en
    dérive de façon déterministe (le changer demande de changer `VERSION`)."""
    return hashlib.sha256(
        f"{text_hash or ''}\x1f{title or ''}\x1f{path or ''}".encode()).hexdigest()[:16]


def _lire_etat(db: sqlite3.Connection) -> dict[str, str]:
    try:
        return {k: v for k, v in db.execute(f"SELECT key, value FROM {ETAT}")}
    except sqlite3.OperationalError:
        return {}


def indexer(store, *, force: bool = False, lot: int = 2000) -> dict[str, object]:
    """Met l'index au niveau de `nodes` : ajoute, retire, réindexe ce qui a changé.

    Un article est réindexé quand son empreinte (`text_hash` et titres)
    change. Rejouer sans changement amont ne fait aucune écriture.
    `force` (ou un changement de `VERSION`) reconstruit l'index depuis zéro.
    """
    if getattr(store, "readonly", False):
        raise PermissionError("index plein texte : la base est ouverte en lecture seule")
    if sqlite3.sqlite_version_info < (3, 43, 0):
        raise RuntimeError(f"FTS5 contentless_delete demande SQLite ≥ 3.43 "
                           f"(ici {sqlite3.sqlite_version})")
    t0 = time.time()
    db = store.db
    etat = _lire_etat(db)
    rebuilt = force or (bool(etat) and etat.get("version") != VERSION)
    if rebuilt:
        for t in (TABLE, DOCS, ETAT):
            db.execute(f"DROP TABLE IF EXISTS {t}")
        db.commit()
    created = not disponible(store)
    if created:
        db.executescript(_DDL)

    indexed = {nid: (i, emp) for i, nid, emp in db.execute(
        f"SELECT id, node_id, empreinte FROM {DOCS}")}
    voulu = {nid: _empreinte(h, t, p) for nid, h, t, p in db.execute(
        "SELECT node_id, text_hash, title, path FROM nodes WHERE kind = 'article'")}
    retirer = sorted(i for nid, (i, emp) in indexed.items() if voulu.get(nid) != emp)
    ajouter = sorted(nid for nid, emp in voulu.items() if indexed.get(nid, (None, None))[1] != emp)
    out: dict[str, object] = {
        "version": VERSION, "articles": len(voulu),
        "retires": len(retirer), "ajoutes": len(ajouter),
    }
    if not (retirer or ajouter or created):
        out.update(statut="à jour", secondes=round(time.time() - t0, 1))
        return out

    for i in range(0, len(retirer), lot):
        ids = [(x,) for x in retirer[i:i + lot]]
        db.executemany(f"DELETE FROM {TABLE} WHERE rowid = ?", ids)
        db.executemany(f"DELETE FROM {DOCS} WHERE id = ?", ids)
    for i in range(0, len(ajouter), lot):
        part = ajouter[i:i + lot]
        rows = db.execute(
            "SELECT node_id, text, text_hash, title, path FROM nodes WHERE node_id IN ("
            + ",".join("?" * len(part)) + ") ORDER BY node_id", part).fetchall()
        for nid, text, h, title, path in rows:
            cur = db.execute(f"INSERT INTO {DOCS}(node_id, empreinte) VALUES (?,?)",
                             (nid, _empreinte(h, title, path)))
            db.execute(f"INSERT INTO {TABLE}(rowid, texte, titres) VALUES (?,?,?)",
                       (cur.lastrowid, text or "", titres(title, path)))
    # Fusion des segments : après une construction complète seulement ; les
    # mises à jour quotidiennes restent à la fusion automatique de FTS5.
    if created:
        db.execute(f"INSERT INTO {TABLE}({TABLE}) VALUES ('optimize')")
    db.executemany(f"INSERT OR REPLACE INTO {ETAT}(key, value) VALUES (?,?)", [
        ("version", VERSION), ("tokenizer", TOKENIZER),
        ("documents", str(len(voulu))),
    ])
    db.commit()
    out.update(statut="reconstruit" if rebuilt else "construit" if created else "mis à jour",
               secondes=round(time.time() - t0, 1))
    return out


def etat(store) -> dict[str, object]:
    """Présence, version, nombre de documents et taille de l'index."""
    if not disponible(store):
        return {"present": False}
    e = _lire_etat(store.db)
    out: dict[str, object] = {
        "present": True, "version": e.get("version"), "a_jour_du_code": e.get("version") == VERSION,
        "tokenizer": e.get("tokenizer"),
        "documents": store.query(f"SELECT COUNT(*) FROM {DOCS}")[0][0],
    }
    # Tables d'ombre de FTS5, table de correspondance et son index d'unicité.
    noms = [f"{TABLE}_{s}" for s in ("data", "idx", "config", "docsize")] + [
        DOCS, ETAT, f"sqlite_autoindex_{DOCS}_1", f"sqlite_autoindex_{ETAT}_1"]
    try:
        out["octets"] = sum(
            store.query("SELECT COALESCE(SUM(pgsize), 0) FROM dbstat WHERE name = ?",
                        (n,))[0][0] for n in noms)
    except sqlite3.OperationalError:      # dbstat absent de cette compilation
        out["octets"] = None
    return out
