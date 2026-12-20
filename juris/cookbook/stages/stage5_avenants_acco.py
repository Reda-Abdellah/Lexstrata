"""Étage 5 — ACCO : l'accord de base de chaque avenant, par son titre.

DATA-12, décision 0031. La source ne lie pas un avenant à l'accord qu'il
modifie : ni lien de version, ni `ANCIEN_ID` (§7.7 de `docs/03`). Le titre
seul le dit, quand il cite une date (« Avenant n° 2 à l'accord du 30 mai
2019 »). La règle est celle du relevé DATA-09, `acco_releve.rattacher`,
déterministe : les dates du titre antérieures à la signature de l'avenant,
confrontées aux accords du même SIRET, puis du même SIREN, signés ce
jour-là ; plusieurs candidats sont départagés par les mots du titre, ou ne
le sont pas. Rien n'est deviné : un avenant sans date dans son titre, ou dont
la base précède le fonds (avant le 2017-09-01, nulle part en open data),
reste sans base, avec son motif.

Chaque avenant a sa ligne dans `acco_avenants` : la base trouvée (ou `NULL`),
l'issue de la règle, qui dit la **méthode** du lien ou le **motif** de son
absence, et la règle appliquée (`REGLE`). Le lien se vérifie sur les titres
et les dates des deux accords, chacun avec sa provenance.

L'étage recalcule tout, sur toute la base : un accord publié par un delta
suivant peut devenir la base d'un avenant déjà en base, ou rendre ambigu un
candidat jusque-là seul. Il n'écrit que l'écart ; rejouer sans changement
amont n'écrit rien.
"""
from __future__ import annotations

from collections import Counter
from datetime import date
from typing import Any, Optional

from ...corpus import acco_releve as R

#: La règle appliquée, versionnée : changer la règle change cette valeur, et
#: le rejeu suivant récrit les lignes qu'elle touche.
REGLE = "titre:v1"

#: Issues qui rattachent : la méthode du lien.
ISSUES_RATTACHEES = frozenset({"date_citee_trouvee_meme_siret", "date_citee_trouvee_meme_siren",
                               "date_citee_departagee_par_titre"})


def _date(s: Optional[str]) -> Optional[date]:
    return date.fromisoformat(s) if s else None


def _accord(nid: str, nature: str, siret: Optional[str], signature: Optional[str],
            titre: Optional[str]) -> R.Accord:
    """Un `Accord` réduit à ce que la règle lit : identité, nature, SIRET,
    signature, titre."""
    return R.Accord(
        id=nid, nature=nature, titre=titre or "", numero="", siret=siret, unite=None,
        signataires=(), idcc_brut=None, ape=None, secteur=None, raison_sociale=None,
        date_texte=_date(signature), date_depot=None, date_effet=None, date_fin=None,
        fin_sentinelle=False, date_diffusion=None, date_maj=None, themes=(), syndicats=(),
        conforme=None, document=None, ancien_id=None, n_adresses=0)


def rattacher_avenants(store) -> dict[str, Any]:
    """Rattache chaque avenant ACCO en base à son accord de base ; n'écrit que l'écart."""
    if not store.has_acco():
        return {"avenants": 0, "rattaches": 0, "par_issue": {}, "lignes_ecrites": 0,
                "lignes_retirees": 0, "regle": REGLE}
    db = store.db
    accords = {nid: _accord(nid, nature, siret, sig, titre) for nid, nature, siret, sig, titre in
               db.execute("SELECT a.node_id, a.nature, a.siret, a.signature, n.title "
                          "FROM accords_entreprise a JOIN nodes n USING (node_id)")}
    index = R.Index(accords)
    voulues: dict[str, tuple[Optional[str], str, str]] = {}
    for nid, a in accords.items():
        if a.nature == "AVENANT":
            issue, base = R.rattacher(a, index)
            voulues[nid] = (base, issue, REGLE)
    actuelles = {r[0]: tuple(r[1:]) for r in db.execute(
        "SELECT avenant, base, issue, regle FROM acco_avenants")}
    ecrire = [(nid, *v) for nid, v in sorted(voulues.items()) if actuelles.get(nid) != v]
    retirer = sorted((nid,) for nid in set(actuelles) - set(voulues))
    db.executemany("INSERT OR REPLACE INTO acco_avenants(avenant, base, issue, regle) "
                   "VALUES (?,?,?,?)", ecrire)
    db.executemany("DELETE FROM acco_avenants WHERE avenant = ?", retirer)
    db.commit()
    par_issue = Counter(issue for _, issue, _ in voulues.values())
    return {
        "avenants": len(voulues),
        "rattaches": sum(1 for b, _, _ in voulues.values() if b is not None),
        "par_issue": {k: par_issue.get(k, 0) for k in R.ISSUES},
        "lignes_ecrites": len(ecrire),
        "lignes_retirees": len(retirer),
        "regle": REGLE,
    }
