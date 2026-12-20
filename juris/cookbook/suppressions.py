"""Listes de suppression des deltas DILA : lues, appliquées au rejeu, consignées.

DATA-17, décision 0027. Un delta DILA ne publie pas seulement des fichiers :
il porte aussi, à sa racine, des **listes de suppression**, un fichier par
liste, une ligne par élément retiré du fonds (relevé du 7 décembre 2026 sur
les 46 deltas du miroir, §4 ter de `docs/03`) :

    20261117-212708/liste_suppression_legi.dat          un chemin de fichier par ligne
    20261117-212708/liste_suppression_legi_dossier.dat  un répertoire de texte, suivi de « D »
    20261124-221545/liste_suppression_kali.dat          idem, sur KALI

Une ligne est un **chemin**, pas un identifiant : le chemin du fichier dans
l'arborescence du fonds, sans `.xml` (`legi/global/…/LEGITEXT…/article/LEGI/
ARTI/…/LEGIARTI000049258365`). Les instantanés n'en portent pas.

**Une liste s'applique avant les fichiers de son delta.** 356 lignes LEGI
désignent un chemin que le même delta publie ; Légifrance rend ces articles
(`LEGIARTI000053674048`, `LEGIARTI000043280962`), quand il rend 404 pour
ceux qu'aucun fichier ne remplace (`LEGIARTI000049258365`,
`LEGIARTI000050735028`). Un delta qui supprime et publie le même chemin le
remplace. `build` lit la liste avec les fichiers, en une passe, et l'applique
après eux, ce qui revient au même : un nœud que le delta vient d'écrire est
gardé.

Ce que `build` fait d'une ligne, dans l'ordre du rejeu :

* le nœud qu'elle désigne est **retiré de `nodes`** s'il y est, lu **à ce
  chemin**, et écrit pour la dernière fois par une archive antérieure au
  delta. Sa ligne entière est gardée dans la table `suppressions` (colonne
  `noeud`), et le journal des changements reçoit l'événement `deleted`, daté
  par l'archive. L'historique reste lisible ; la base ne rend plus la
  rédaction, à aucune date : en droit, l'absence d'un texte se lit comme son
  inexistence ;
* une ligne qui ne retire rien est consignée aussi, avec ce qui l'explique
  (`EFFETS`) : un fichier jamais lu, hors du périmètre déclaré, déplacé (un
  texte passé de `TNC_en_vigueur` à `TNC_non_vigueur` : le nouveau chemin est
  publié, l'ancien supprimé), remplacé par le même delta, ou republié par un
  delta postérieur ;
* un fichier `texte/struct` n'a pas de nœud (des arêtes seulement). Les
  arêtes ne portent pas de provenance : aucune n'est retirée, ni par une
  suppression ni par une republication (limite de la table `edges`,
  antérieure à DATA-17).

Un nœud retiré puis republié par un delta postérieur revient dans `nodes`
(événement `restored`). L'application est idempotente : rejouer une archive
déjà appliquée n'écrit rien. Une base rejouée avant DATA-17 voit ses listes
lues au build suivant, sans `--force` (`archives.suppressions`, `run.build`).

Mesures, en lecture seule ::

    # effet en base, à blanc avant d'appliquer, lu dans `suppressions` après
    python -m juris.cookbook.suppressions mesurer --db base.sqlite --fond legi
    # sens des lignes, sur toutes les archives du miroir, sans base
    python -m juris.cookbook.suppressions releve --fond legi
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import re
import sqlite3
import sys
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence

from ..corpus.dila import Archive, Mirror
from ..schemas.common import Fond

SCHEMA = """
CREATE TABLE IF NOT EXISTS suppressions (
    archive      TEXT NOT NULL,     -- delta qui porte la liste
    archive_date TEXT NOT NULL,     -- date de la suppression : celle du delta
    liste        TEXT NOT NULL,     -- fichier de liste dans l'archive
    ligne        INTEGER NOT NULL,  -- numéro de la ligne dans la liste, à partir de 1
    sha256       TEXT NOT NULL,     -- SHA-256 du fichier de liste
    fond         TEXT NOT NULL,
    cle          TEXT NOT NULL,     -- chemin désigné, sans `.xml`
    nature       TEXT NOT NULL,     -- voir NATURES
    node_id      TEXT NOT NULL DEFAULT '',  -- nœud désigné, ou retiré sous un dossier ; '' : aucun
    effet        TEXT NOT NULL,     -- voir EFFETS
    noeud        TEXT,              -- ligne de `nodes` retirée, en JSON (effet 'retire')
    PRIMARY KEY (archive, liste, ligne, node_id)
);
CREATE INDEX IF NOT EXISTS idx_suppr_node ON suppressions(node_id);
"""

_COLS = ("archive", "archive_date", "liste", "ligne", "sha256", "fond", "cle", "nature",
         "node_id", "effet", "noeud")

#: Nature de l'élément désigné, lue sur le chemin.
NATURES = ("article", "section", "texte_version", "texte_struct", "conteneur", "dossier",
           "accord", "document", "autre")

#: Ce qu'une ligne a fait en base. Une ligne `retire` ne change plus d'effet :
#: le retrait a eu lieu, la republication éventuelle est au journal.
EFFETS = {
    "retire": "nœud en base, lu à ce chemin par une archive antérieure à ce delta : retiré",
    "absent": "aucun nœud de cet identifiant en base : fichier jamais lu",
    "hors_perimetre": "fichier LEGI hors des textes déclarés : jamais lu",
    "deja_retire": "nœud retiré par une ligne d'un delta antérieur",
    "autre_chemin": "nœud en base, lu à un autre chemin (déplacé) : gardé",
    "republie_meme_delta": "nœud republié à ce chemin par ce même delta (remplacement) : gardé",
    "republie_depuis": "nœud en base, republié par une archive postérieure : gardé",
    "structure": "fichier `texte/struct` d'un texte lu : des arêtes, sans nœud ni provenance ; "
                 "rien retiré",
    "dossier": "répertoire de texte ; ses nœuds retirés ont chacun leur ligne",
    "illisible": "ligne sans chemin du fonds",
    "document": "fichier bureautique d'un accord (ACCO) : son texte, jamais lu ; aucun nœud, "
                "rien retiré",
}

_ID_RE = re.compile(r"(?P<fond>[A-Z]{4})(?P<nature>[A-Z]{4})\d+$")
#: Répertoire du texte d'un chemin LEGI (`…/JORFTEXT000043247053`), pour les dossiers.
_REP_TEXTE_RE = re.compile(r"^(.*?/[A-Z]{4}TEXT\d+)/")
# ACCO (DATA-12) : le XML de métadonnées d'un accord (`acco/global/ACCO/TEXT/…/
# ACCOTEXT…`) est un nœud ; son document bureautique (`acco/global/bureautique/
# …docx`), que la même liste supprime à la ligne suivante, n'en est pas un.
_NATURE_CHEMIN = (("/article/", "article"), ("/section_ta/", "section"),
                  ("/texte/version/", "texte_version"), ("/texte/struct/", "texte_struct"),
                  ("/conteneur/", "conteneur"), ("/ACCO/TEXT/", "accord"),
                  ("/bureautique/", "document"))


# ---------------------------------------------------------------------------
# Lecture des listes
# ---------------------------------------------------------------------------


def est_liste(nom: str) -> bool:
    """Le membre d'archive est-il une liste de suppression ?"""
    base = nom.rsplit("/", 1)[-1]
    return base.startswith("liste_suppression") and base.endswith(".dat")


def cle(path: str, fond: Fond) -> Optional[str]:
    """Chemin d'un fichier dans le fonds, sans horodatage ni `.xml`.

    `20261117-212708/legi/global/…/LEGIARTI….xml` et la ligne de liste
    `legi/global/…/LEGIARTI…` donnent la même clé. `None` hors du fonds."""
    i = path.find(f"{fond.value}/global/")
    if i < 0:
        return None
    c = path[i:].strip()
    return c[:-4] if c.endswith(".xml") else c


def node_id_de(identifiant: Optional[str]) -> Optional[str]:
    """`LEGIARTI000049258365` → `legi_arti:LEGIARTI000049258365` : la règle
    générale des identifiants DILA, celle des parseurs (`stage1_legi.node_id`)."""
    if not identifiant:
        return None
    m = _ID_RE.fullmatch(identifiant)
    if not m:
        return None
    return f"{m['fond'].lower()}_{m['nature'].lower()}:{identifiant}"


@dataclass(frozen=True)
class Entree:
    """Une ligne d'une liste de suppression."""

    liste: str              # membre de l'archive (`20261117-212708/liste_suppression_legi.dat`)
    ligne: int              # à partir de 1
    sha256: str             # du fichier de liste
    cle: Optional[str]      # chemin désigné, sans `.xml` ; None : ligne illisible
    dossier: bool           # liste `_dossier` : un répertoire de texte entier
    identifiant: Optional[str]   # dernier segment du chemin (LEGIARTI…, JORFTEXT…)
    nature: str

    @property
    def node_id(self) -> Optional[str]:
        if self.dossier or self.nature in ("texte_struct", "document", "autre"):
            return None
        return node_id_de(self.identifiant)


def lire_liste(nom: str, raw: bytes, fond: Fond) -> list[Entree]:
    """Les lignes d'une liste, telles que la source les écrit.

    Une liste `_dossier` suffixe chaque chemin d'un drapeau (« D ») : seul le
    premier mot est le chemin."""
    sha = hashlib.sha256(raw).hexdigest()
    dossier = nom.endswith("_dossier.dat")
    out: list[Entree] = []
    for i, brut in enumerate(raw.decode("utf-8", "replace").splitlines(), start=1):
        if not brut.strip():
            continue
        c = cle(brut.split()[0], fond)
        ident = c.rsplit("/", 1)[-1] if c else None
        if c is None:
            nature = "autre"
        elif dossier:
            nature = "dossier"
        else:
            nature = next((n for motif, n in _NATURE_CHEMIN if motif in c), "autre")
        out.append(Entree(liste=nom, ligne=i, sha256=sha, cle=c, dossier=dossier,
                          identifiant=ident, nature=nature))
    return out


def listes_d_archive(mirror: Mirror, arc: Archive) -> list[tuple[str, bytes]]:
    """Les listes de suppression d'une archive, lues en flux (rien d'extrait).

    Un instantané n'en porte pas (relevé sur les deux instantanés du miroir,
    §4 ter de `docs/03`) : il n'est pas relu pour rien."""
    if arc.kind == "global":
        return []
    if arc.fond is Fond.ACCO:
        # Une archive ACCO peut n'être au miroir que par son préfixe XML (DATA-12).
        from ..corpus.acco_releve import membres_metadonnees
        return [(n, r) for n, r in membres_metadonnees(mirror.root, arc) if est_liste(n)]
    return [(n, r) for n, r in mirror.iter_members(arc, suffix=".dat") if est_liste(n)]


# ---------------------------------------------------------------------------
# Évaluation et application
# ---------------------------------------------------------------------------


def ensure_table(db: sqlite3.Connection) -> None:
    """Crée la table `suppressions` à sa première écriture, jamais à la lecture."""
    db.executescript(SCHEMA)


def table_presente(db: sqlite3.Connection) -> bool:
    return bool(db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='suppressions'").fetchone())


def _rangs(db: sqlite3.Connection) -> dict[str, tuple[int, str]]:
    """Rang de rejeu de chaque archive consignée : (global avant delta, horodatage)."""
    return {r[0]: (0 if r[1] == "global" else 1, r[2])
            for r in db.execute("SELECT name, kind, stamp FROM archives")}


def _rang(arc: Archive) -> tuple[int, str]:
    return (0 if arc.kind == "global" else 1, arc.stamp.isoformat())


def _chemin_du_noeud(row: sqlite3.Row, fond: Fond) -> Optional[str]:
    try:
        prov = json.loads(row["provenance"])
    except (TypeError, ValueError):
        return None
    return cle(prov.get("path_in_archive") or "", fond)


def _dans_perimetre(c: str, perimetre: Optional[Sequence[str]]) -> bool:
    """Le chemin est-il rangé sous un texte déclaré ? Sans périmètre (KALI) : oui."""
    if perimetre is None:
        return True
    return any(f"/{u}/" in c + "/" for u in perimetre)


def evaluer(
    db: sqlite3.Connection,
    arc: Archive,
    entrees: Sequence[Entree],
    *,
    perimetre: Optional[Sequence[str]] = None,
    retires: Optional[set[str]] = None,
) -> list[dict[str, Any]]:
    """Ce que chaque ligne fait en base, sans rien écrire.

    Rend une ligne de la table `suppressions` par entrée, plus une par nœud
    retiré sous un dossier ; `noeud` porte alors la ligne de `nodes` à
    retirer. `retires` : nœuds déjà retirés par une ligne évaluée plus tôt
    (mesure à blanc de plusieurs archives) ; tenu à jour.
    """
    fond = arc.fond
    rangs = _rangs(db)
    rangs[arc.name] = _rang(arc)
    deja: dict[tuple[str, int, str], str] = {}
    avant: dict[str, tuple[int, str]] = {}     # nœud → rang du premier delta qui l'a retiré
    if table_presente(db):
        deja = {(r[0], r[1], r[2]): r[3] for r in db.execute(
            "SELECT liste, ligne, node_id, effet FROM suppressions WHERE archive = ?", (arc.name,))}
        for nid, a in db.execute("SELECT node_id, archive FROM suppressions "
                                 "WHERE effet = 'retire' AND archive <> ?", (arc.name,)):
            if a in rangs:
                avant[nid] = min(avant.get(nid, rangs[a]), rangs[a])
    retires = retires if retires is not None else set()
    out: list[dict[str, Any]] = []

    def ligne(e: Entree, node_id: str, effet: str, noeud: Optional[dict] = None) -> dict:
        return {"archive": arc.name, "archive_date": arc.archive_date.isoformat(),
                "liste": e.liste, "ligne": e.ligne, "sha256": e.sha256, "fond": fond.value,
                "cle": e.cle or "", "nature": e.nature, "node_id": node_id, "effet": effet,
                "noeud": noeud}

    def juger(e: Entree, row: Optional[sqlite3.Row], nid: str) -> tuple[str, Optional[dict]]:
        # Absent de `nodes` : déjà retiré par cette ligne (rejeu), par une ligne
        # antérieure, ou jamais lu.
        if row is None or nid in retires:
            if deja.get((e.liste, e.ligne, nid)) == "retire":
                return "retire", None
            if nid in retires or avant.get(nid, rangs[arc.name]) < rangs[arc.name]:
                return "deja_retire", None
            return ("absent" if _dans_perimetre(e.cle, perimetre) else "hors_perimetre"), None
        chemin = _chemin_du_noeud(row, fond) or ""
        if chemin != e.cle and not (e.dossier and chemin.startswith(e.cle + "/")):
            return "autre_chemin", None
        # La liste d'un delta s'applique avant ses fichiers (vérifié sur
        # Légifrance, §4 ter de `docs/03`) : un fichier que le même delta
        # publie à ce chemin le remplace, il n'est pas retiré.
        vu = rangs.get(row["last_seen"])
        if vu is not None and vu == rangs[arc.name]:
            return "republie_meme_delta", None
        if vu is not None and vu > rangs[arc.name]:
            return "republie_depuis", None
        return "retire", dict(row)

    for e in entrees:
        if e.cle is None:
            out.append(ligne(e, "", "illisible"))
            continue
        if e.dossier:
            hors = not _dans_perimetre(e.cle, perimetre)
            out.append(ligne(e, "", "hors_perimetre" if hors else "dossier"))
            for row in _sous_dossier(db, e, fond):
                effet, noeud = juger(e, row, row["node_id"])
                if effet in ("retire", "republie_meme_delta", "republie_depuis"):
                    out.append(ligne(e, row["node_id"], effet, noeud))
                    if noeud is not None:
                        retires.add(row["node_id"])
            # Nœuds déjà retirés par cette ligne lors d'une application antérieure.
            for (liste, n, nid), effet in deja.items():
                if (liste, n) == (e.liste, e.ligne) and nid and effet == "retire" and not any(
                        o["node_id"] == nid and o["liste"] == liste and o["ligne"] == n for o in out):
                    out.append(ligne(e, nid, "retire"))
            continue
        if e.nature == "texte_struct":
            # Pas de nœud : des arêtes, sans provenance, que rien ne retire.
            out.append(ligne(e, "", "structure" if _dans_perimetre(e.cle, perimetre)
                             else "hors_perimetre"))
            continue
        if e.nature == "document":
            # ACCO : le texte d'un accord, jamais lu ; le nœud est son XML.
            out.append(ligne(e, "", "document"))
            continue
        nid = e.node_id
        if nid is None:
            out.append(ligne(e, "", "illisible"))
            continue
        row = db.execute("SELECT * FROM nodes WHERE node_id = ?", (nid,)).fetchone()
        effet, noeud = juger(e, row, nid)
        out.append(ligne(e, nid, effet, noeud))
        if noeud is not None:
            retires.add(nid)
    return out


def _sous_dossier(db: sqlite3.Connection, e: Entree, fond: Fond) -> list[sqlite3.Row]:
    """Nœuds lus sous le répertoire `e.cle`. Sur LEGI, le répertoire d'un texte
    porte son identifiant, que `nodes.code` indexe ; ailleurs, un balayage."""
    pref = e.cle + "/"
    if e.identifiant and _ID_RE.fullmatch(e.identifiant) and e.identifiant[4:8] == "TEXT" \
            and fond == Fond.LEGI:
        rows = db.execute("SELECT * FROM nodes WHERE fond = ? AND code = ?",
                          (fond.value, e.identifiant)).fetchall()
    else:
        rows = db.execute("SELECT * FROM nodes WHERE fond = ? AND provenance LIKE ?",
                          (fond.value, f"%{pref}%")).fetchall()
    return [r for r in rows if (_chemin_du_noeud(r, fond) or "").startswith(pref)]


def appliquer(store, arc: Archive, listes: Sequence[tuple[str, bytes]], *,
              perimetre: Optional[Sequence[str]] = None) -> dict[str, Any]:
    """Applique les listes d'une archive à la base, après ses fichiers.

    Retire les nœuds désignés (ligne gardée, événement `deleted` au journal),
    consigne chaque ligne. N'écrit que ce qui change : rejouer une archive déjà
    appliquée n'écrit aucune ligne. Rend les décomptes.
    """
    db = store.db
    entrees = [e for nom, raw in listes for e in lire_liste(nom, raw, arc.fond)]
    out: dict[str, Any] = {"entrees": len(entrees), "par_effet": {}, "noeuds_retires": 0,
                           "lignes_ecrites": 0}
    if not entrees and not table_presente(db):
        return out
    ensure_table(db)
    voulues = evaluer(db, arc, entrees, perimetre=perimetre)
    actuelles = {(r["liste"], r["ligne"], r["node_id"]): r for r in db.execute(
        f"SELECT {', '.join(_COLS)} FROM suppressions WHERE archive = ?", (arc.name,))}
    ecrire = []
    for v in voulues:
        k = (v["liste"], v["ligne"], v["node_id"])
        if v["effet"] == "retire" and v["noeud"] is not None:
            store.retirer_noeud(v["node_id"], archive=arc.name)
            out["noeuds_retires"] += 1
        a = actuelles.get(k)
        noeud = (json.dumps(v["noeud"], ensure_ascii=False, sort_keys=True)
                 if v["noeud"] is not None else (a["noeud"] if a is not None else None))
        row = tuple(v[c] for c in _COLS[:-1]) + (noeud,)
        if a is None or tuple(a) != row:
            ecrire.append(row)
        out["par_effet"][v["effet"]] = out["par_effet"].get(v["effet"], 0) + 1
    db.executemany(f"INSERT OR REPLACE INTO suppressions({', '.join(_COLS)}) "
                   f"VALUES ({','.join('?' * len(_COLS))})", ecrire)
    db.commit()
    out["lignes_ecrites"] = len(ecrire)
    return out


# ---------------------------------------------------------------------------
# Mesure, en lecture seule
# ---------------------------------------------------------------------------


def _vigueur(db: sqlite3.Connection, n: dict, at: date) -> str:
    """Vigueur d'une rédaction à `at`, par la règle de `pit` (`_VALIDITY`)."""
    from ..query.pit import _VALIDITY
    return db.execute(
        f"SELECT {_VALIDITY} FROM (SELECT :vs AS valid_start, :ve AS valid_end, :st AS state)",
        {"vs": n.get("valid_start"), "ve": n.get("valid_end"), "st": n.get("state"),
         "at": at.isoformat()}).fetchone()[0]


def _dependances(db: sqlite3.Connection, nid: str, n: dict) -> dict[str, Any]:
    """Ce qui, en base, dépend d'un nœud : arêtes, renvois, rattachements, chronique, index."""
    q = db.execute
    tables = {r[0] for r in q("SELECT name FROM sqlite_master WHERE type='table'")}
    out: dict[str, Any] = {
        "aretes_sortantes": dict(q("SELECT kind, COUNT(*) FROM edges WHERE src = ? GROUP BY 1",
                                   (nid,)).fetchall()),
        "aretes_entrantes": dict(q("SELECT kind, COUNT(*) FROM edges WHERE dst = ? GROUP BY 1",
                                   (nid,)).fetchall()),
    }
    if "renvois" in tables:
        out["renvois"] = {c: q(f"SELECT COUNT(*) FROM renvois WHERE {c} = ?", (nid,)).fetchone()[0]
                          for c in ("src", "redaction", "a_la_date", "chronique")}
    if "rattachements" in tables:
        out["rattachements"] = q("SELECT COUNT(*) FROM rattachements WHERE node_id = ?",
                                 (nid,)).fetchone()[0]
    chron = n.get("chronicle_id")
    out["chronique"] = chron
    out["chronique_representee_par_lui"] = chron == nid
    out["autres_redactions_de_la_chronique"] = q(
        "SELECT COUNT(*) FROM nodes WHERE chronicle_id = ? AND node_id <> ?",
        (chron, nid)).fetchone()[0] if chron else 0
    out["anomalies_qui_le_citent"] = q(
        "SELECT COUNT(*) FROM nodes WHERE anomalies LIKE ? AND node_id <> ?",
        (f"%{nid}%", nid)).fetchone()[0]
    if "nodes_fts_docs" in tables:
        out["index_plein_texte"] = bool(q("SELECT 1 FROM nodes_fts_docs WHERE node_id = ?",
                                          (nid,)).fetchone())
    return out


def mesurer(db_path: Path | str, fond: Fond, *, mirror: Optional[Mirror] = None,
            perimetre: Optional[Sequence[str]] = None, at: Optional[date] = None,
            archives: Optional[Iterable[Archive]] = None) -> dict[str, Any]:
    """Les listes de suppression d'un fonds, et ce qu'elles font à une base.

    Lecture seule. Sur une base où elles ne sont pas appliquées, une
    application à blanc, archive par archive dans l'ordre du rejeu ; sur une
    base où elles le sont, les lignes `retire` sont lues dans `suppressions`.
    Pour chaque nœud retiré (ou à retirer) : nature, état, vigueur à `at` par
    la règle de `pit`, et ce qui en dépend.
    """
    mirror = mirror or Mirror()
    at = at or date.today()
    db = sqlite3.connect(f"file:{Path(db_path).resolve()}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    try:
        arcs = sorted(archives if archives is not None else mirror.archives(fond),
                      key=Archive.sort_key)
        retires: set[str] = set()
        par_archive: list[dict[str, Any]] = []
        lignes_par_liste: collections.Counter[str] = collections.Counter()
        par_nature: collections.Counter[str] = collections.Counter()
        par_effet: collections.Counter[str] = collections.Counter()
        noeuds: dict[str, dict[str, Any]] = {}
        applique = table_presente(db)
        for arc in arcs:
            listes = listes_d_archive(mirror, arc)
            if not listes:
                continue
            entrees = [e for nom, raw in listes for e in lire_liste(nom, raw, fond)]
            for e in entrees:
                lignes_par_liste[e.liste.rsplit("/", 1)[-1]] += 1
                par_nature[e.nature] += 1
            lignes = evaluer(db, arc, entrees, perimetre=perimetre, retires=retires)
            effets = collections.Counter(x["effet"] for x in lignes if not (
                x["node_id"] and x["nature"] == "dossier"))
            par_effet.update(effets)
            par_archive.append({"archive": arc.name, "entrees": len(entrees), "effets": dict(effets)})
            for x in lignes:
                if x["effet"] != "retire" or not x["node_id"]:
                    continue
                n = x["noeud"]
                if n is None and applique:
                    r = db.execute("SELECT noeud FROM suppressions WHERE archive = ? AND liste = ? "
                                   "AND ligne = ? AND node_id = ?",
                                   (arc.name, x["liste"], x["ligne"], x["node_id"])).fetchone()
                    n = json.loads(r[0]) if r and r[0] else {}
                n = n or {}
                noeuds[x["node_id"]] = {
                    "archive": arc.name, "date": x["archive_date"],
                    "liste": x["liste"], "ligne": x["ligne"], "nature": x["nature"],
                    "kind": n.get("kind"), "code": n.get("code"), "idcc": n.get("idcc"),
                    "num": n.get("num"), "state": n.get("state"),
                    "valid_start": n.get("valid_start"), "valid_end": n.get("valid_end"),
                    f"vigueur_au_{at.isoformat()}": _vigueur(db, n, at) if n else None,
                    "dependances": _dependances(db, x["node_id"], n),
                }
        return {
            "fond": fond.value, "base": str(db_path), "a_la_date": at.isoformat(),
            "deja_appliquees": applique,
            "archives_avec_liste": len(par_archive),
            "entrees": sum(lignes_par_liste.values()),
            "par_liste": dict(lignes_par_liste), "par_nature": dict(par_nature),
            "par_effet": dict(par_effet),
            "noeuds_retires": len(noeuds),
            "noeuds": noeuds,
            "par_archive": par_archive,
        }
    finally:
        db.close()


def releve(mirror: Mirror, fond: Fond, *,
           archives: Optional[Iterable[Archive]] = None) -> dict[str, Any]:
    """Ce que veulent dire les lignes, lu sur toutes les archives, sans base.

    Pour chaque ligne de fichier, le chemin et l'identifiant sont cherchés dans
    l'instantané et dans chaque delta (un passage de chaque archive : 4 min
    pour l'instantané LEGI). Classement, dans cet ordre :

        republie_meme_delta  le delta publie aussi ce chemin (remplacement)
        jamais_publie_avant  chemin absent des archives antérieures
        republie_depuis      chemin republié par un delta postérieur
        deplace              identifiant publié à un autre chemin, par ce delta ou un suivant
        ailleurs_avant       identifiant publié à un autre chemin, avant seulement
        retrait_net          aucun des cas précédents : le fichier disparaît

    Rapporte aussi les fichiers non XML des instantanés (aucun au relevé).
    """
    arcs = sorted(archives if archives is not None else mirror.archives(fond),
                  key=Archive.sort_key)
    entrees: list[tuple[Archive, Entree]] = []
    for arc in arcs:
        for nom, raw in listes_d_archive(mirror, arc):
            entrees += [(arc, e) for e in lire_liste(nom, raw, fond)]
    cles = {e.cle for _, e in entrees if not e.dossier and e.cle}
    ids = {e.identifiant for _, e in entrees if not e.dossier and e.identifiant}
    dossiers = {e.cle for _, e in entrees if e.dossier and e.cle}
    vu_cle: dict[str, set[str]] = collections.defaultdict(set)
    vu_id: dict[str, set[tuple[str, str]]] = collections.defaultdict(set)
    vu_dossier: dict[str, set[str]] = collections.defaultdict(set)
    non_xml: dict[str, int] = {}
    for arc in arcs:
        for nom, raw in mirror.iter_members(arc, suffix=""):
            if not nom.endswith(".xml"):
                if arc.kind == "global":
                    non_xml[arc.name] = non_xml.get(arc.name, 0) + 1
                continue
            c = cle(nom, fond)
            if c is None:
                continue
            if c in cles:
                vu_cle[c].add(arc.name)
            ident = c.rsplit("/", 1)[-1]
            if ident in ids:
                vu_id[ident].add((arc.name, c))
            if dossiers and (m := _REP_TEXTE_RE.match(c)) and m.group(1) in dossiers:
                vu_dossier[m.group(1)].add(arc.name)
    rang = {a.name: _rang(a) for a in arcs}
    cas: collections.Counter[str] = collections.Counter()
    par_nature: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    dos: collections.Counter[str] = collections.Counter()
    exemples: dict[str, list[str]] = collections.defaultdict(list)
    for arc, e in entrees:
        r = rang[arc.name]
        if e.dossier:
            vus = {rang[a] for a in vu_dossier.get(e.cle, ())}
            dos["lignes"] += 1
            dos["publie_avant"] += any(v < r for v in vus)
            dos["publie_meme_delta_ou_apres"] += any(v >= r for v in vus)
            continue
        vus = {rang[a] for a in vu_cle.get(e.cle, ())}
        ailleurs = {rang[a] for a, c in vu_id.get(e.identifiant, ()) if c != e.cle}
        if r in vus:
            k = "republie_meme_delta"
        elif not any(v < r for v in vus):
            k = "jamais_publie_avant"
        elif any(v > r for v in vus):
            k = "republie_depuis"
        elif any(v >= r for v in ailleurs):
            k = "deplace"
        elif ailleurs:
            k = "ailleurs_avant"
        else:
            k = "retrait_net"
        cas[k] += 1
        par_nature[k][e.nature] += 1
        if len(exemples[k]) < 3:
            exemples[k].append(f"{arc.name} {e.identifiant}")
    return {"fond": fond.value, "archives": len(arcs), "lignes": len(entrees),
            "fichiers_non_xml_des_instantanes": non_xml,
            "lignes_de_fichiers": dict(cas.most_common()),
            "par_nature": {k: dict(v) for k, v in par_nature.items()},
            "dossiers": dict(dos), "exemples": dict(exemples)}


def _main(argv: Optional[list[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="python -m juris.cookbook.suppressions")
    sub = p.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("mesurer", help="listes de suppression d'un fonds et leur effet (lecture seule)")
    m.add_argument("--db", required=True)
    m.add_argument("--fond", default="kali")
    m.add_argument("--at", help="date de la vigueur rapportée (défaut : aujourd'hui)")
    r = sub.add_parser("releve", help="sens des lignes, lu sur toutes les archives du miroir, sans base")
    r.add_argument("--fond", default="kali")
    a = p.parse_args(argv)
    fond = Fond(a.fond)
    if a.cmd == "releve":
        print(json.dumps(releve(Mirror(), fond), indent=1, ensure_ascii=False))
        return 0
    from .declaration import declarations
    from .run import _soeurs
    perimetre = _soeurs(declarations(fond))
    at = datetime.strptime(a.at, "%Y-%m-%d").date() if a.at else None
    print(json.dumps(mesurer(a.db, fond, perimetre=perimetre, at=at),
                     indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(_main())
