"""Lecture directe des XML du miroir : le chemin séparé qui fonde la vérité du banc.

Le banc point-in-time évalue `pit`, donc la base que construisent les étages
1 à 3. Si la vérité sortait de cette base, le banc mesurerait la base contre
elle-même : une erreur d'ingestion y serait à la fois la question et la
réponse attendue. Ce module relit donc les archives DILA du miroir **sans
rien importer** de `juris.cookbook` ni de `juris.query` : son propre parcours
des archives, son propre parseur XML, son propre aplatissement du texte.

Il applique aussi ce que la construction de la base ignore au 2 décembre
2026 : les listes de suppression (`liste_suppression_kali.dat`) que porte
chaque delta. Un article retiré par la DILA n'existe plus dans la vérité.

Ce qu'il produit, sous `JURIS_DATA_ROOT/eval/pit_v1/corpus_xml.sqlite` :

    articles      dernière version publiée de chaque article, métadonnées
                  brutes (dates, état, sections, versions, liens) et texte
    textes        dernière version de chaque texte (`TEXTE_VERSION`), dont
                  le libellé d'extension et le titre complet
    suppressions  identifiants retirés par une liste de suppression
    meta          archives rejouées, pour l'idempotence

Les dates restent des chaînes `AAAA-MM-JJ` ; la sentinelle `2999-01-01`
devient `NULL` dès l'entrée. Aucune interprétation juridique ici : elle vit
dans `truth.py`, où chaque règle est écrite et justifiée.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import tarfile
import unicodedata
from pathlib import Path
from typing import Iterator, Optional
from xml.etree import ElementTree as ET

from ..config import racine_donnees

DATA_ROOT = racine_donnees()
BENCH_DIR = DATA_ROOT / "eval" / "pit_v1"
CORPUS_PATH = BENCH_DIR / "corpus_xml.sqlite"

_GLOBAL_RE = re.compile(r"^Freemium_kali_global_(\d{8}-\d{6})\.tar\.gz$")
_DELTA_RE = re.compile(r"^KALI_(\d{8}-\d{6})\.tar\.gz$")
_ID_RE = re.compile(r"(KALI[A-Z]{4}\d{12})")

SCHEMA = """
CREATE TABLE IF NOT EXISTS articles (
    id            TEXT PRIMARY KEY,
    num           TEXT,
    titre         TEXT,
    etat          TEXT,
    debut         TEXT,
    fin           TEXT,
    idcc          TEXT,
    cont_id       TEXT,
    cont_titre    TEXT,
    texte_cid     TEXT,
    texte_titre   TEXT,
    sections      TEXT,   -- JSON : un niveau par entrée, chaque niveau liste ses intitulés datés
    versions      TEXT,   -- JSON : VERSIONS/VERSION/LIEN_ART
    liens         TEXT,   -- JSON : LIENS/LIEN
    text          TEXT,
    text_norm_hash TEXT,
    archive       TEXT NOT NULL,
    path          TEXT NOT NULL,
    sha256        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_art_idcc_num ON articles(idcc, num);
CREATE INDEX IF NOT EXISTS idx_art_texte ON articles(texte_cid);
CREATE INDEX IF NOT EXISTS idx_art_hash ON articles(text_norm_hash);

CREATE TABLE IF NOT EXISTS textes (
    id            TEXT PRIMARY KEY,
    cid           TEXT,
    nature        TEXT,
    num           TEXT,
    etat          TEXT,
    debut         TEXT,
    fin           TEXT,
    titre         TEXT,
    titrefull     TEXT,
    libelle_extension     TEXT,
    libelle_elargissement TEXT,
    archive       TEXT NOT NULL,
    path          TEXT NOT NULL,
    sha256        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_textes_cid ON textes(cid);

CREATE TABLE IF NOT EXISTS suppressions (
    id       TEXT NOT NULL,
    archive  TEXT NOT NULL,
    path     TEXT NOT NULL,
    present  INTEGER NOT NULL      -- 1 si l'identifiant existait au moment de la suppression
);

CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""

SENTINEL = "2999-01-01"


# ---------------------------------------------------------------------------
# Archives : ordre de rejeu
# ---------------------------------------------------------------------------


def list_archives(raw_dir: Path) -> list[Path]:
    """Archives KALI du miroir, instantané global d'abord puis deltas datés.

    Réimplémenté ici plutôt qu'importé de `juris.corpus.dila` : l'ordre de
    rejeu fait partie de ce que la vérité doit établir par elle-même.
    """
    out: list[tuple[int, str, Path]] = []
    for p in raw_dir.glob("*.tar.gz"):
        if m := _GLOBAL_RE.match(p.name):
            out.append((0, m.group(1), p))
        elif m := _DELTA_RE.match(p.name):
            out.append((1, m.group(1), p))
    return [p for _, _, p in sorted(out, key=lambda t: (t[0], t[1]))]


# ---------------------------------------------------------------------------
# Utilitaires XML
# ---------------------------------------------------------------------------


def _t(el: Optional[ET.Element]) -> Optional[str]:
    if el is None or el.text is None:
        return None
    v = el.text.strip()
    return v or None


def _date(raw: Optional[str]) -> Optional[str]:
    """`AAAA-MM-JJ` ou `None` ; la sentinelle et l'invalide deviennent `None`."""
    if not raw:
        return None
    raw = raw.strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw) or raw >= SENTINEL:
        return None
    return raw


_BLOCKS = {"p", "div", "tr", "li", "br", "table", "h1", "h2", "h3", "h4"}


def flatten(el: Optional[ET.Element]) -> Optional[str]:
    """Texte lisible d'un bloc HTML-dans-XML, frontières de blocs conservées."""
    if el is None:
        return None
    parts: list[str] = []

    def walk(node: ET.Element) -> None:
        block = node.tag.lower() in _BLOCKS
        if block:
            parts.append("\n")
        if node.text:
            parts.append(node.text)
        for child in node:
            walk(child)
            if child.tail:
                parts.append(child.tail)
        if block:
            parts.append("\n")

    walk(el)
    lines = (" ".join(line.split()) for line in "".join(parts).splitlines())
    out = "\n".join(line for line in lines if line)
    return out or None


def norm_hash(text: Optional[str]) -> Optional[str]:
    """Empreinte du texte normalisé (casse, accents, ponctuation), chiffres gardés.

    Sert à repérer les jumeaux exacts entre conventions. Les chiffres restent :
    un taux ou un seuil est souvent toute la différence entre deux articles.
    """
    if not text:
        return None
    t = unicodedata.normalize("NFKD", text.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[^\w\s]", " ", t)
    t = " ".join(t.split())
    if len(t.split()) < 25:          # trop court pour qu'une collision signifie quelque chose
        return None
    return hashlib.sha256(t.encode()).hexdigest()


# ---------------------------------------------------------------------------
# Parseurs
# ---------------------------------------------------------------------------


def _sections(texte: Optional[ET.Element]) -> list[list[dict]]:
    """Chemin des sections : un niveau par `TM` imbriqué, intitulés datés."""
    levels: list[list[dict]] = []
    node = texte
    while node is not None:
        tm = node.find("TM")
        if tm is None:
            break
        levels.append([
            {"id": x.get("id"), "titre": (x.text or "").strip(),
             "debut": _date(x.get("debut")), "fin": _date(x.get("fin"))}
            for x in tm.findall("TITRE_TM")
        ])
        node = tm
    return levels


def parse_article(root: ET.Element) -> Optional[dict]:
    meta = root.find("./META/META_SPEC/META_ARTICLE")
    ident = _t(root.find("./META/META_COMMUN/ID"))
    if meta is None or not ident:
        return None
    texte = root.find("./CONTEXTE/TEXTE")
    cont = root.find("./CONTEXTE/CONTENEUR")
    titre_txt = texte.find("TITRE_TXT") if texte is not None else None
    text = flatten(root.find("./BLOC_TEXTUEL/CONTENU"))
    return {
        "id": ident,
        "num": _t(meta.find("NUM")),
        "titre": _t(meta.find("TITRE")),
        "etat": _t(meta.find("ETAT")),
        "debut": _date(_t(meta.find("DATE_DEBUT"))),
        "fin": _date(_t(meta.find("DATE_FIN"))),
        "idcc": (cont.get("num") or None) if cont is not None else None,
        "cont_id": cont.get("cid") if cont is not None else None,
        "cont_titre": cont.get("titre") if cont is not None else None,
        "texte_cid": texte.get("cid") if texte is not None else None,
        "texte_titre": _t(titre_txt),
        "sections": json.dumps(_sections(texte), ensure_ascii=False),
        "versions": json.dumps([
            {"id": x.get("id"), "debut": _date(x.get("debut")), "fin": _date(x.get("fin")),
             "etat": x.get("etat"), "num": x.get("num")}
            for x in root.findall("./VERSIONS/VERSION/LIEN_ART")
        ], ensure_ascii=False),
        "liens": json.dumps([
            {"type": x.get("typelien"), "sens": x.get("sens"), "cidtexte": x.get("cidtexte") or None,
             "id": x.get("id") or None, "date": _date(x.get("datesignatexte")),
             "nature": x.get("naturetexte") or None, "numtexte": x.get("numtexte") or None,
             "label": (x.text or "").strip() or None}
            for x in root.findall("./LIENS/LIEN")
        ], ensure_ascii=False),
        "text": text,
        "text_norm_hash": norm_hash(text),
    }


def parse_texte(root: ET.Element) -> Optional[dict]:
    ident = _t(root.find("./META/META_COMMUN/ID"))
    ver = root.find("./META/META_SPEC/META_TEXTE_VERSION")
    chron = root.find("./META/META_SPEC/META_TEXTE_CHRONICLE")
    if not ident or ver is None:
        return None
    return {
        "id": ident,
        "cid": _t(chron.find("CID")) if chron is not None else None,
        "nature": _t(root.find("./META/META_COMMUN/NATURE")),
        "num": _t(chron.find("NUM")) if chron is not None else None,
        "etat": _t(ver.find("ETAT")),
        "debut": _date(_t(ver.find("DATE_DEBUT"))),
        "fin": _date(_t(ver.find("DATE_FIN"))),
        "titre": _t(ver.find("TITRE")),
        "titrefull": _t(ver.find("TITREFULL")),
        "libelle_extension": _t(ver.find("LIBELLE_EXTENSION")),
        "libelle_elargissement": _t(ver.find("LIBELLE_ELARGISSEMENT")),
    }


# ---------------------------------------------------------------------------
# Construction
# ---------------------------------------------------------------------------


def _members(path: Path) -> Iterator[tuple[str, bytes]]:
    with tarfile.open(path, "r:gz") as tf:
        for m in tf:
            if not m.isfile():
                continue
            if not (m.name.endswith(".xml") or m.name.endswith(".dat")):
                continue
            fh = tf.extractfile(m)
            if fh is not None:
                yield m.name, fh.read()


_ART_COLS = ["id", "num", "titre", "etat", "debut", "fin", "idcc", "cont_id", "cont_titre",
             "texte_cid", "texte_titre", "sections", "versions", "liens", "text",
             "text_norm_hash", "archive", "path", "sha256"]
_TXT_COLS = ["id", "cid", "nature", "num", "etat", "debut", "fin", "titre", "titrefull",
             "libelle_extension", "libelle_elargissement", "archive", "path", "sha256"]


def _insert(db: sqlite3.Connection, table: str, cols: list[str], rows: list[dict]) -> None:
    if not rows:
        return
    db.executemany(
        f"INSERT OR REPLACE INTO {table}({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
        [tuple(r.get(c) for c in cols) for r in rows],
    )


def build_corpus(
    out: Path = CORPUS_PATH,
    raw_dir: Path = DATA_ROOT / "raw" / "kali",
    *,
    force: bool = False,
    verbose: bool = True,
) -> dict[str, object]:
    """Rejoue les archives du miroir dans `corpus_xml.sqlite`. Idempotent.

    Rien n'est refait si les archives présentes sont celles déjà rejouées
    (mêmes noms, mêmes tailles) ; `force=True` reconstruit de zéro.
    """
    archives = list_archives(raw_dir)
    signature = json.dumps([(p.name, p.stat().st_size) for p in archives])
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists() and not force:
        db = sqlite3.connect(out)
        row = db.execute("SELECT value FROM meta WHERE key='archives'").fetchone() \
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='meta'").fetchone() else None
        db.close()
        if row and row[0] == signature:
            return {"statut": "à jour", "archives": len(archives)}
    if out.exists():
        out.unlink()

    db = sqlite3.connect(out)
    db.executescript(SCHEMA)
    counts = {"archives": 0, "fichiers": 0, "articles_lus": 0, "textes_lus": 0,
              "xml_illisibles": 0, "suppressions": 0}
    for arc in archives:
        arts: list[dict] = []
        txts: list[dict] = []
        dels: list[str] = []
        for name, raw in _members(arc):
            counts["fichiers"] += 1
            if name.endswith(".dat"):
                if "suppression" in name:
                    dels += [ln.strip() for ln in raw.decode("utf-8", "replace").splitlines() if ln.strip()]
                continue
            if "/article/" not in name and "/texte/version/" not in name:
                continue
            try:
                root = ET.fromstring(raw)
            except ET.ParseError:
                counts["xml_illisibles"] += 1
                continue
            prov = {"archive": arc.name, "path": name, "sha256": hashlib.sha256(raw).hexdigest()}
            if root.tag == "ARTICLE":
                rec = parse_article(root)
                if rec:
                    arts.append({**rec, **prov})
                    counts["articles_lus"] += 1
            elif root.tag == "TEXTE_VERSION":
                rec = parse_texte(root)
                if rec:
                    txts.append({**rec, **prov})
                    counts["textes_lus"] += 1
            if len(arts) >= 5000:
                _insert(db, "articles", _ART_COLS, arts)
                arts = []
        _insert(db, "articles", _ART_COLS, arts)
        _insert(db, "textes", _TXT_COLS, txts)
        # Les suppressions s'appliquent après les fichiers de la même archive.
        for path in dels:
            m = _ID_RE.search(path)
            if not m:
                continue
            ident = m.group(1)
            table = "articles" if ident.startswith("KALIARTI") else (
                "textes" if ident.startswith("KALITEXT") and "/texte/" in path else None)
            present = 0
            if table:
                present = db.execute(f"DELETE FROM {table} WHERE id = ?", (ident,)).rowcount
            db.execute("INSERT INTO suppressions(id, archive, path, present) VALUES (?,?,?,?)",
                       (ident, arc.name, path, int(present > 0)))
            counts["suppressions"] += 1
        db.commit()
        counts["archives"] += 1
        if verbose:
            print(f"  ✓ {arc.name}", flush=True)
    db.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('archives', ?)", (signature,))
    db.commit()
    counts["articles"] = db.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
    counts["textes"] = db.execute("SELECT COUNT(*) FROM textes").fetchone()[0]
    db.close()
    return counts


def connect(path: Path = CORPUS_PATH) -> sqlite3.Connection:
    """Connexion en lecture seule au corpus du banc."""
    if not path.exists():
        raise FileNotFoundError(
            f"{path} absent : lancer d'abord `scripts/banc.py bench corpus`")
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db
