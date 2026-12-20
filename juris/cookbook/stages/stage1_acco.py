"""Étage 1 — ACCO (accords d'entreprise) : XML de métadonnées → nœuds, sans texte.

DATA-12, option B du relevé DATA-09 (§7 de `docs/03`), décision 0031. Un
accord publié par la DILA, c'est un XML de métadonnées de 1,5 Ko
(`acco/global/ACCO/TEXT/…/ACCOTEXT….xml`) et un document bureautique (docx ou
odt) qui porte le texte. Cet étage ne lit **que le XML** : jamais le texte,
jamais les propriétés du fichier bureautique, qui nomment leurs auteurs
(91,6 % des fichiers de 2026). Les archives se lisent jusqu'au premier
fichier bureautique, ou par leur préfixe XML
(`acco_releve.membres_metadonnees`) : l'instantané de 63,3 Go n'est jamais
téléchargé.

Un accord devient un nœud `acco_text:ACCOTEXT…` (fonds `acco`, nature
`texte`, niveau `entreprise`) :

* **aucun état** : la source n'en publie pas, ni dénonciation, ni révision,
  ni lien de version. `state` vaut `INCONNU` ; « en vigueur » ne s'affirme
  jamais (`juris/query/acco.py` restitue « conclu le…, effet le…, fin
  annoncée le… ou durée indéterminée ; statut actuel non déterminable ») ;
* **validité** : `[DATE_EFFET, DATE_FIN[` telle que publiée, sentinelle
  normalisée en `None` ; un intervalle inversé est consigné
  (`validite_inversee`), sa fin neutralisée comme partout dans la base, les
  dates publiées restant entières dans `accords_entreprise` ;
* **champ d'application** : un rattachement `entreprise` (SIRET de dépôt, et
  l'IDCC que l'accord déclare au jour de sa signature), jamais `nodes.idcc` :
  un accord d'entreprise n'est pas un texte de la convention, et aucune
  requête de branche ne doit le voir ;
* **métadonnées** (`NormNode.accord`, table `accords_entreprise`) : nature,
  numéro, SIRET et sa clé, raison sociale, APE, IDCC, unité et signataires
  (codes bruts), syndicats, thèmes, six dates, conformité de la publication,
  nom du fichier bureautique (un pointeur, jamais lu) ;
* **anomalies** : chaque incohérence de la source, consignée sans correction
  (`ANOMALIES`).

Le rattachement des avenants à leur accord de base est l'étage 5
(`stage5_avenants_acco`), sur toute la base : il dépend des autres accords.

Mesures et vérifications, en lecture seule ::

    python -m juris.cookbook.stages.stage1_acco mesurer    --db base.sqlite
    python -m juris.cookbook.stages.stage1_acco empreintes --db base.sqlite > avant.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
import time
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any, Optional
from xml.etree import ElementTree as ET

from ...corpus import acco_releve as R
from ...schemas.common import Fond, LegalState, NodeKind, Provenance, Validity
from ...schemas.norm import (
    AccordEntreprise,
    Niveau,
    NormEdge,
    NormNode,
    Rattachement,
    Scope,
    ThemeAccord,
    TypeRattachement,
)
from ..suppressions import node_id_de

#: Champs datés du XML, sous le nom qu'ils prennent en base et dans les anomalies.
CHAMPS_DATES = {"DATE_TEXTE": "signature", "DATE_DEPOT": "depot", "DATE_EFFET": "effet",
                "DATE_FIN": "fin", "DATE_DIFFUSION": "diffusion", "DATE_MAJ": "maj"}

#: Années hors de cet intervalle : aberrantes (une année tronquée, `0020` pour
#: 2020), consignées, jamais corrigées. Même borne que le relevé DATA-09.
ANNEES_PLAUSIBLES = (1990, 2100)

#: Formes d'anomalie qu'écrit cet étage, et ce qu'elles disent. Aucune n'est
#: corrigée ; aucune ne fait rejeter le nœud.
ANOMALIES = {
    "validite_inversee": "fin annoncée avant l'effet (DATE_FIN < DATE_EFFET) ; fin neutralisée "
                         "dans la validité, publiée dans accords_entreprise",
    "fin_egale_effet": "fin annoncée le jour de l'effet",
    "annee_aberrante": "date dont l'année sort de 1990-2100, hors sentinelle",
    "depot_avant_signature": "DATE_DEPOT antérieure à DATE_TEXTE",
    "diffusion_avant_signature": "DATE_DIFFUSION antérieure à DATE_TEXTE",
    "signature_avant_fonds": "signature antérieure au 2017-09-01, début annoncé du fonds",
    "effet_sentinelle": "DATE_EFFET vaut 2999-01-01 : date d'effet non publiée",
    "sentinelle": "une autre date que la fin ou l'effet vaut 2999-01-01",
    "date_illisible": "date que la source écrit hors du format ISO",
    "siret_cle_invalide": "SIRET dont la clé de Luhn est fausse",
    "siret_absent": "pas de SIRET : l'accord n'est rattaché à aucune entreprise",
}


def anomalies_accord(a: R.Accord) -> list[str]:
    """Les incohérences d'un accord, dans un ordre stable. Rien n'est corrigé."""
    out: list[str] = []
    for brut in a.anomalies:                    # lues par `acco_releve._date`
        champ = brut.split(" ", 1)[0]
        nom = CHAMPS_DATES.get(champ, champ.lower())
        if brut.endswith(" sentinelle"):
            out.append("effet_sentinelle" if nom == "effet" else f"sentinelle:{nom}")
        elif " illisible : " in brut:
            out.append(f"date_illisible:{nom}:{brut.split(' illisible : ', 1)[1].strip(chr(39))}")
        else:
            out.append(brut)
    if a.date_effet and a.date_fin and a.date_fin < a.date_effet:
        # Même forme que `Validity.coerce`, que lit `juris/query/sorties.py`.
        out.append(f"validite_inversee:{a.date_effet}>{a.date_fin}")
    if a.date_effet and a.date_fin and a.date_fin == a.date_effet:
        out.append(f"fin_egale_effet:{a.date_fin}")
    lo, hi = ANNEES_PLAUSIBLES
    for nom in CHAMPS_DATES.values():
        d = getattr(a, "date_texte" if nom == "signature" else f"date_{nom}")
        if d is not None and not lo <= d.year <= hi:
            out.append(f"annee_aberrante:{nom}:{d.isoformat()}")
    if a.date_texte and a.date_depot and a.date_depot < a.date_texte:
        out.append(f"depot_avant_signature:{a.date_depot}<{a.date_texte}")
    if a.date_texte and a.date_diffusion and a.date_diffusion < a.date_texte:
        out.append(f"diffusion_avant_signature:{a.date_diffusion}<{a.date_texte}")
    if a.date_texte and a.date_texte < R.DEBUT_FONDS:
        out.append(f"signature_avant_fonds:{a.date_texte}")
    if not a.siret:
        out.append("siret_absent")
    elif not R.siret_valide(a.siret):
        out.append(f"siret_cle_invalide:{a.siret}")
    return out


def metadonnees(a: R.Accord) -> AccordEntreprise:
    return AccordEntreprise(
        nature=a.nature, numero=a.numero or None, siret=a.siret,
        siret_valide=R.siret_valide(a.siret), raison_sociale=a.raison_sociale, ape=a.ape,
        secteur=a.secteur, idcc=a.idcc, idcc_brut=a.idcc_brut, unite=a.unite,
        signataires=list(a.signataires), syndicats=list(a.syndicats),
        themes=[ThemeAccord(code=t.code, libelle=t.libelle, groupe=t.groupe) for t in a.themes],
        signature=a.date_texte, depot=a.date_depot, effet=a.date_effet, fin=a.date_fin,
        fin_sentinelle=a.fin_sentinelle, diffusion=a.date_diffusion, maj=a.date_maj,
        conforme=a.conforme, document=a.document,
    )


def noeud_accord(a: R.Accord, prov: Provenance) -> NormNode:
    """Le nœud d'un accord : métadonnées, validité, rattachement, anomalies ; pas de texte."""
    nid = node_id_de(a.id)
    if nid is None or not nid.startswith("acco_"):
        raise ValueError(f"identifiant d'accord illisible : {a.id!r}")
    validite, _ = Validity.coerce(a.date_effet, a.date_fin)   # l'anomalie est dans anomalies_accord
    ratt = []
    if a.siret:
        ratt.append(Rattachement(
            type=TypeRattachement.ENTREPRISE, siret=a.siret, idcc=a.idcc,
            origine="META_ACCO/SIRET" + (", META_ACCO/CODE_IDCC" if a.idcc else "")))
    return NormNode(
        node_id=nid, fond=Fond.ACCO, kind=NodeKind.TEXTE,
        num=a.numero or None, title=a.titre or None,
        text=None, text_hash=None,
        state=LegalState.INCONNU,
        validity=validite,
        scope=Scope(niveau=Niveau.ENTREPRISE, rattachements=ratt),
        path=[a.raison_sociale] if a.raison_sociale else [],
        anomalies=anomalies_accord(a),
        accord=metadonnees(a),
        provenance=prov,
    )


class AccoParser:
    """Étage 1 d'ACCO : un XML de métadonnées (`TEXTE_ACCO`) → un nœud, aucune arête.

    Sans périmètre (`perimetre` absent) : le fonds se lit en entier, comme
    KALI. Un XML qui n'est pas un `TEXTE_ACCO`, ou illisible, est compté
    (`compteurs`), pas deviné ; `archives.files` et `archives.nodes` le
    laissent voir archive par archive.
    """

    def __init__(self, provenance_factory) -> None:
        self.prov = provenance_factory
        self.compteurs: Counter = Counter()

    def parse(self, path: str, raw: bytes) -> tuple[list[NormNode], list[NormEdge]]:
        if "/bureautique/" in path:           # garde-fou : jamais un document
            self.compteurs["bureautique_ignore"] += 1
            return [], []
        try:
            a = R.lire_accord(raw)
            n = noeud_accord(a, self.prov(path, raw))
        except (ET.ParseError, ValueError) as e:
            self.compteurs["illisibles"] += 1
            self.compteurs[f"illisible:{type(e).__name__}"] += 1
            return [], []
        self.compteurs["accords"] += 1
        return [n], []


# ---------------------------------------------------------------------------
# Mesures, en lecture seule
# ---------------------------------------------------------------------------


def _ro(db_path: Path | str) -> sqlite3.Connection:
    con = sqlite3.connect(Path(db_path).resolve().as_uri() + "?mode=ro", uri=True)
    con.execute("PRAGMA query_only = ON")
    return con


def mesurer(db_path: Path | str) -> dict[str, Any]:
    """Ce que la base porte d'ACCO : accords, natures, rattachement à la
    branche, dates, anomalies par motif, avenants par issue. Lecture seule."""
    con = _ro(db_path)
    try:
        q = lambda sql, *p: con.execute(sql, p).fetchall()  # noqa: E731
        if not q("SELECT 1 FROM sqlite_master WHERE name = 'accords_entreprise'"):
            return {"accords": 0, "table": False}
        n = q("SELECT COUNT(*) FROM nodes WHERE fond = 'acco'")[0][0]
        out: dict[str, Any] = {"accords": n}
        out["sans_texte"] = q("SELECT COUNT(*) FROM nodes WHERE fond = 'acco' AND text IS NULL")[0][0]
        out["etats"] = dict(q("SELECT state, COUNT(*) FROM nodes WHERE fond = 'acco' GROUP BY 1"))
        out["natures"] = dict(q("SELECT a.nature, COUNT(*) FROM accords_entreprise a "
                                "JOIN nodes USING (node_id) GROUP BY 1 ORDER BY 2 DESC"))
        # Toujours joint à `nodes` : un accord que la source a retiré (liste de
        # suppression, DATA-17) quitte `nodes`, sa ligne de métadonnées reste.
        a = "accords_entreprise JOIN nodes USING (node_id)"
        out["siret_distincts"] = q(f"SELECT COUNT(DISTINCT siret) FROM {a}")[0][0]
        out["siren_distincts"] = q(f"SELECT COUNT(DISTINCT siren) FROM {a}")[0][0]
        out["siret_cle_invalide"] = q(f"SELECT COUNT(*) FROM {a} WHERE siret_valide = 0")[0][0]
        kali = {r[0] for r in q("SELECT DISTINCT idcc FROM nodes WHERE kind = 'conteneur' "
                                "AND fond = 'kali' AND idcc IS NOT NULL")}
        idcc = Counter()
        for (i,) in q(f"SELECT accords_entreprise.idcc FROM {a}"):
            idcc["absent" if i is None else "connu_de_kali" if i in kali else "inconnu_de_kali"] += 1
        out["idcc"] = dict(idcc)
        out["fin"] = dict(q("SELECT CASE WHEN fin_sentinelle THEN 'duree_indeterminee' "
                            "WHEN fin IS NULL THEN 'absente' ELSE 'datee' END, COUNT(*) "
                            f"FROM {a} GROUP BY 1"))
        out["effet_non_date"] = q(f"SELECT COUNT(*) FROM {a} WHERE effet IS NULL")[0][0]
        out["publication_partielle"] = q(f"SELECT COUNT(*) FROM {a} WHERE conforme = 0")[0][0]
        out["retires_par_la_source"] = q(
            "SELECT COUNT(*) FROM accords_entreprise WHERE node_id NOT IN "
            "(SELECT node_id FROM nodes WHERE fond = 'acco')")[0][0]
        motifs: Counter = Counter()
        accords_avec: Counter = Counter()
        avec_anomalie = 0
        for (an,) in q("SELECT anomalies FROM nodes WHERE fond = 'acco' AND anomalies IS NOT NULL"):
            formes = [x.split(":", 1)[0] for x in json.loads(an)]
            avec_anomalie += 1
            motifs.update(formes)
            accords_avec.update(set(formes))
        out["accords_avec_anomalie"] = avec_anomalie
        out["anomalies_par_motif"] = {"lignes": dict(motifs.most_common()),
                                      "accords": dict(accords_avec.most_common())}
        if q("SELECT 1 FROM sqlite_master WHERE name = 'acco_avenants'"):
            out["avenants"] = dict(q("SELECT issue, COUNT(*) FROM acco_avenants "
                                     "GROUP BY 1 ORDER BY 2 DESC"))
            out["avenants_rattaches"] = q("SELECT COUNT(*) FROM acco_avenants "
                                          "WHERE base IS NOT NULL")[0][0]
        out["archives"] = [dict(zip(("archive", "fichiers", "noeuds"), r)) for r in q(
            "SELECT name, files, nodes FROM archives WHERE fond = 'acco' ORDER BY stamp")]
        return out
    finally:
        con.close()


#: Tables écrites par ACCO seulement, et lignes ACCO des tables communes :
#: hors de l'empreinte des autres fonds.
TABLES_ACCO = ("accords_entreprise", "acco_avenants")
_FILTRE_HORS_ACCO = {
    "nodes": "WHERE fond <> 'acco'",
    "archives": "WHERE fond <> 'acco'",
    "changelog": "WHERE substr(node_id, 1, 5) <> 'acco_'",
    "suppressions": "WHERE fond <> 'acco'",
}


def empreintes(db_path: Path | str, *, hors_acco: bool = True) -> dict[str, Any]:
    """SHA-256 de chaque table, lignes ACCO exclues, dans l'ordre de la clé.

    `hors_acco=False` : toutes les tables et toutes les lignes, ACCO compris,
    pour vérifier qu'un second rejeu ne change rien (idempotence).

    Sert à vérifier qu'une ingestion d'ACCO ne touche ni KALI ni LEGI :
    empreintes avant et après doivent être égales, table par table. La
    table virtuelle de l'index plein texte se compare par ses tables
    internes (`nodes_fts_data`, `_idx`, `_docsize`, `_config`) ; ce qui
    change par construction est rendu à part (`attendu`) : `sqlite_sequence`
    (le compteur du journal avance) et le schéma (tables ACCO créées).
    """
    con = _ro(db_path)
    try:
        tables = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
        virtuelles = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND sql LIKE 'CREATE VIRTUAL%'")}
        out: dict[str, Any] = {"tables": {}, "attendu": {}}
        for t in tables:
            if (hors_acco and t in TABLES_ACCO) or t in virtuelles:
                continue
            # Ordre de la clé primaire déclarée, sinon du rowid : le même
            # contenu rend la même empreinte, quel que soit l'ordre d'écriture.
            pk = [r[1] for r in sorted(con.execute(f'PRAGMA table_info("{t}")'), key=lambda r: r[5])
                  if r[5] > 0]
            ordre = ", ".join(f'"{c}"' for c in pk) if pk else "rowid"
            h = hashlib.sha256()
            n = 0
            filtre = _FILTRE_HORS_ACCO.get(t, "") if hors_acco else ""
            for row in con.execute(f'SELECT * FROM "{t}" {filtre} ORDER BY {ordre}'):
                h.update(repr(tuple(row)).encode("utf-8"))
                n += 1
            # Le compteur du journal avance avec ACCO : attendu, sauf en relevé complet.
            cible = out["attendu"] if hors_acco and t == "sqlite_sequence" else out["tables"]
            cible[t] = {"lignes": n, "sha256": h.hexdigest()}
        schema = [tuple(r) for r in con.execute(
            "SELECT type, name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_autoindex%' "
            "ORDER BY name")]
        garde = [r for r in schema if not hors_acco
                 or (r[1] not in TABLES_ACCO and not r[1].startswith("idx_acco"))]
        out["tables"]["schema_hors_acco" if hors_acco else "schema"] = {
            "lignes": len(garde),
            "sha256": hashlib.sha256(repr(garde).encode("utf-8")).hexdigest()}
        out["attendu"]["schema"] = {"lignes": len(schema)}
        return out
    finally:
        con.close()


def comparer(avant: dict[str, Any], apres: dict[str, Any]) -> dict[str, Any]:
    """Tables dont l'empreinte (hors ACCO) diffère entre deux relevés."""
    ta, tb = avant["tables"], apres["tables"]
    diff = sorted(t for t in set(ta) | set(tb) if ta.get(t) != tb.get(t))
    return {"identiques": not diff, "tables_comparees": len(set(ta) | set(tb)),
            "differentes": {t: {"avant": ta.get(t), "apres": tb.get(t)} for t in diff}}


def main(argv: Optional[list[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="python -m juris.cookbook.stages.stage1_acco",
                                description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("mesurer", help="ce que la base porte d'ACCO (lecture seule)")
    s.add_argument("--db", required=True)
    s = sub.add_parser("empreintes", help="SHA-256 de chaque table, hors ACCO (lecture seule)")
    s.add_argument("--db", required=True)
    s.add_argument("--tout", action="store_true", help="ACCO compris (idempotence)")
    s = sub.add_parser("comparer", help="deux relevés d'empreintes, JSON")
    s.add_argument("avant")
    s.add_argument("apres")
    a = p.parse_args(argv)
    t0 = time.time()
    if a.cmd == "mesurer":
        out = mesurer(a.db)
    elif a.cmd == "empreintes":
        out = empreintes(a.db, hors_acco=not a.tout)
    else:
        out = comparer(json.loads(Path(a.avant).read_text("utf-8")),
                       json.loads(Path(a.apres).read_text("utf-8")))
    out["secondes"] = round(time.time() - t0, 1)
    print(json.dumps(out, indent=2, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
