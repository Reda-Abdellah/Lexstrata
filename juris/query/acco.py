"""Accords d'un employeur à une date (ACCO, DATA-12, décision 0031).

La question : « quels accords d'entreprise cet employeur avait-il conclus à
telle date, et que disent leurs métadonnées de leur période d'effet ? ». La
base n'a pas le texte des accords (option B : métadonnées seules) ; elle ne
dit donc jamais ce qu'un accord prévoit, ni lequel s'applique à un salarié.

**« En vigueur » ne s'affirme jamais.** La source ne publie ni état, ni
dénonciation, ni révision, ni lien de version (§7.9 de `docs/03`). Pour
chaque accord, la réponse donne :

* son **statut** en une phrase : « conclu le…, effet le…, fin annoncée le…
  (ou durée indéterminée) ; statut actuel non déterminable » ;
* sa **situation à la date**, lue sur les seules dates publiées :
  `effet_a_venir`, `dans_la_periode_annoncee` (effet atteint, fin annoncée
  non atteinte), `fin_annoncee_passee`, ou `non_determinable` avec un motif
  (`MOTIFS`). Être dans la période annoncée n'est pas être en vigueur : une
  dénonciation, une révision, un accord de substitution ne sont pas publiés,
  et une fin datée peut avoir été prorogée par avenant.

Ce qui manque à la base est dit dans chaque réponse (`avertissements`) : le
fonds commence au 2017-09-01, la diffusion traîne (la moitié des accords
paraît dans les 30 jours du dépôt, 6,6 % plus d'un an après), un accord
d'entreprise peut être déposé sous le SIRET d'un autre établissement. En
droit, l'absence d'un texte se lit comme son inexistence ; ici, l'absence
d'un accord en base ne prouve pas qu'il n'existe pas.

Lecture seule : la base est ouverte en `mode=ro`, rien n'y est jamais écrit.

    juris.py accords --siret 77568907800019 --at 2024-06-30 [--json]
    juris.py accords --siren 775689078 --at 2024-06-30 --theme 041
"""
from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Iterable, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..schemas.common import Provenance

#: Version du contrat de sortie de cette requête, distinct de `sorties.py`.
VERSION_SORTIES_ACCO = "1.0"

#: Début annoncé du fonds (notice DILA du 2017-12-12, décret n° 2017-752).
DEBUT_FONDS = date(2017, 9, 1)

#: Années plausibles, comme l'étage 1 : hors d'elles, la date est consignée aberrante.
ANNEES_PLAUSIBLES = (1990, 2100)

LIMITE_ACCORDS = 50

Situation = Literal["effet_a_venir", "dans_la_periode_annoncee", "fin_annoncee_passee",
                    "non_determinable"]
SITUATIONS: tuple[str, ...] = ("effet_a_venir", "dans_la_periode_annoncee",
                               "fin_annoncee_passee", "non_determinable")

Motif = Literal["signature_non_datee", "date_aberrante", "periode_inversee",
                "fin_annoncee_ce_jour", "effet_non_date"]
#: Pourquoi la base ne situe pas un accord à la date, dans l'ordre où la règle les essaie.
MOTIFS: dict[str, str] = {
    "signature_non_datee": "la source ne date pas la signature : conclu avant la date ou non, "
                           "on ne sait pas",
    "date_aberrante": "la date d'effet ou de fin publiée a une année aberrante (consignée en "
                      "anomalie, jamais corrigée)",
    "periode_inversee": "la fin annoncée précède l'effet (consigné en anomalie)",
    "fin_annoncee_ce_jour": "la fin annoncée tombe le jour demandé, et la source ne dit pas si "
                            "ce jour est compris",
    "effet_non_date": "la date d'effet n'est pas publiée (sentinelle 2999-01-01), et aucune fin "
                      "passée ne permet de conclure",
}

AVERTISSEMENT_STATUT = (
    "Statut : la source ne publie ni état, ni dénonciation, ni révision, ni lien de version. "
    "La base ne dit jamais qu'un accord est en vigueur : elle restitue « conclu le…, effet le…, "
    "fin annoncée le… ou durée indéterminée ; statut actuel non déterminable ». Être dans la "
    "période annoncée n'est pas être en vigueur, ni applicable à un salarié.")
AVERTISSEMENT_TEXTE = (
    "Métadonnées seules : la base n'a pas le texte des accords (option B, DATA-12). Elle ne dit "
    "ni ce qu'un accord prévoit, ni s'il l'emporte sur la branche ou la loi ; pas de conseil "
    "juridique.")


class _Modele(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Theme(_Modele):
    code: str
    libelle: str
    groupe: str


class ALaDateAccord(_Modele):
    """La place de la date demandée dans la période que les métadonnées annoncent."""

    date: date
    situation: Situation
    motif: Optional[Motif] = Field(default=None, description="si non_determinable : pourquoi")
    explication: str


class Lien(_Modele):
    """Un avenant et son accord de base, rattachés par le titre (étage 5) : un
    indice lu dans la source, pas un lien qu'elle publie."""

    node_id: Optional[str] = Field(description="l'autre accord ; None : non rattaché")
    titre: Optional[str] = None
    signature: Optional[date] = None
    issue: str = Field(description="méthode du lien (date_citee_trouvee_meme_siret…) ou motif "
                                   "de son absence (date_citee_anterieure_au_fonds…)")
    regle: str = Field(description="règle appliquée, versionnée (étage 5)")


class Accord(_Modele):
    """Un accord d'entreprise tel que la base le connaît : métadonnées, sans texte."""

    node_id: str
    numero: Optional[str]
    nature: str
    titre: Optional[str]
    siret: Optional[str]
    raison_sociale: Optional[str]
    etablissement: Literal["meme_siret", "autre_siret_meme_siren"] = Field(
        description="déposé sous le SIRET demandé, ou sous un autre établissement du même SIREN "
                    "(question par SIREN)")
    unite: Optional[str] = Field(description="CODE_UNITE_SIGNATAIRE brut, non documenté : 05 "
                                             "entreprise, 01 établissement, 02 UES, 07 groupe "
                                             "(indicateurs, §7.6 de docs/03)")
    idcc: Optional[str] = Field(description="convention que l'accord déclare au jour de sa "
                                            "signature ; peut avoir changé depuis")
    idcc_connu_de_la_base: Optional[bool] = Field(
        description="la convention est-elle en base (KALI) ; None : pas d'IDCC")
    convention: Optional[str] = Field(default=None, description="titre du conteneur KALI")
    signature: Optional[date]
    depot: Optional[date]
    effet: Optional[date]
    fin: Optional[date] = Field(description="fin annoncée, telle que publiée")
    duree_indeterminee: bool
    themes: list[Theme]
    publication_partielle: Optional[bool] = Field(
        description="CONFORME_VERSION_INTEGRALE à false : le texte publié est partiel")
    statut: str = Field(description="« conclu le…, effet le…, fin annoncée le… ; statut actuel "
                                    "non déterminable »")
    statut_actuel: Literal["non_determinable"] = "non_determinable"
    a_la_date: ALaDateAccord
    base: Optional[Lien] = Field(default=None, description="avenant : son accord de base, ou le "
                                                           "motif pour lequel il n'est pas trouvé")
    avenants: list[Lien] = Field(default_factory=list,
                                 description="avenants rattachés à cet accord, signés à la date "
                                             "ou avant")
    avenants_apres_fin_annoncee: int = Field(
        default=0, description="avenants rattachés signés après la fin annoncée de cet accord : "
                               "la fin a pu être prorogée")
    anomalies: list[str]
    provenance: Optional[Provenance]


class DecompteAccords(_Modele):
    """Ce que la liste ne montre pas, toujours présent ; chaque clé, à zéro compris."""

    date: date
    accords_employeur: int = Field(description="accords en base pour le SIRET ou le SIREN "
                                               "demandé, toutes dates, sous le filtre de thème")
    hors_theme: int = Field(description="accords de l'employeur écartés par le filtre de thème")
    signes_apres_la_date: int
    signes_apres_effet_anterieur: int = Field(
        description="parmi eux, à effet antérieur ou égal à la date : rétroactifs, mais conclus "
                    "après elle")
    retenus: int = Field(description="signés à la date ou avant, ou sans date de signature")
    affiches: int
    par_situation: dict[str, int] = Field(description="somme = retenus")
    non_determinables: dict[str, int] = Field(description="par motif ; somme = "
                                                          "par_situation.non_determinable")
    statut_actuel_non_determinable: int = Field(description="toujours retenus : la source ne "
                                                            "publie aucun état")
    autres_etablissements_meme_siren: Optional[int] = Field(
        description="question par SIRET : accords déposés sous un autre SIRET du même SIREN, "
                    "non listés (`--siren` pour les lister) ; None sous `siren`")
    avenants_retenus: int
    avenants_rattaches: int
    avenants_par_issue: dict[str, int]
    publication_partielle: int
    idcc: dict[str, int] = Field(description="connu_de_la_base, inconnu_de_la_base, absent")
    libelles: dict[str, str]

    @model_validator(mode="after")
    def _juste(self) -> "DecompteAccords":
        if sum(self.par_situation.values()) != self.retenus:
            raise ValueError("décompte : les situations ne font pas les retenus")
        if sum(self.non_determinables.values()) != self.par_situation.get("non_determinable", 0):
            raise ValueError("décompte : les motifs ne font pas les non déterminables")
        if self.retenus + self.signes_apres_la_date != self.accords_employeur:
            raise ValueError("décompte : retenus et signés après ne font pas les accords")
        if self.affiches > self.retenus:
            raise ValueError("décompte : plus d'accords affichés que retenus")
        if self.statut_actuel_non_determinable != self.retenus:
            raise ValueError("décompte : un statut actuel aurait été déterminé")
        return self


class BaseAcco(_Modele):
    derniere_archive: Optional[str]
    date_derniere_archive: Optional[str]
    accords_en_base: int


class FiltresAccords(_Modele):
    date: date
    siret: Optional[str] = None
    siren: Optional[str] = None
    theme: Optional[str] = Field(default=None, description="code de thème (THEMES/THEME/CODE)")
    limite: int


class ReponseAccords(_Modele):
    version: str = VERSION_SORTIES_ACCO
    base: BaseAcco
    filtres: FiltresAccords
    avertissements: list[str]
    decompte: DecompteAccords
    accords: list[Accord]


# ---------------------------------------------------------------------------
# Règles
# ---------------------------------------------------------------------------


def _date(s: Optional[str]) -> Optional[date]:
    return date.fromisoformat(s) if s else None


def _aberrante(d: Optional[date]) -> bool:
    return d is not None and not ANNEES_PLAUSIBLES[0] <= d.year <= ANNEES_PLAUSIBLES[1]


def statut(signature: Optional[date], effet: Optional[date], fin: Optional[date],
           duree_indeterminee: bool) -> str:
    """« conclu le…, effet le…, fin annoncée le… ; statut actuel non déterminable »."""
    morceaux = [f"conclu le {signature}" if signature else "date de conclusion non publiée",
                f"effet le {effet}" if effet else "effet non daté par la source",
                f"fin annoncée le {fin}" if fin else
                ("durée indéterminée" if duree_indeterminee else "fin non publiée")]
    return ", ".join(morceaux) + " ; statut actuel non déterminable"


def situer(at: date, signature: Optional[date], effet: Optional[date], fin: Optional[date],
           duree_indeterminee: bool) -> ALaDateAccord:
    """La date demandée dans la période annoncée, sur les seules dates publiées.

    Appelée pour un accord signé à la date ou avant (ou sans signature datée).
    La fin est lue telle que publiée : le jour même de la fin annoncée n'est
    pas tranché, la source ne disant pas si elle est comprise."""
    def nd(motif: str) -> ALaDateAccord:
        return ALaDateAccord(date=at, situation="non_determinable", motif=motif,
                             explication=MOTIFS[motif])
    if signature is None:
        return nd("signature_non_datee")
    if _aberrante(effet) or _aberrante(fin):
        return nd("date_aberrante")
    if effet and fin and fin < effet:
        return nd("periode_inversee")
    if fin and fin < at:
        return ALaDateAccord(date=at, situation="fin_annoncee_passee",
                             explication=f"fin annoncée le {fin}, avant le {at} ; une prorogation "
                                         "par avenant n'est pas exclue")
    if fin and fin == at:
        return nd("fin_annoncee_ce_jour")
    if effet is None:
        return nd("effet_non_date")
    if effet > at:
        return ALaDateAccord(date=at, situation="effet_a_venir",
                             explication=f"conclu le {signature}, effet annoncé le {effet}, après "
                                         f"le {at}")
    borne = f"fin annoncée le {fin}" if fin else (
        "durée indéterminée" if duree_indeterminee else "fin non publiée")
    return ALaDateAccord(
        date=at, situation="dans_la_periode_annoncee",
        explication=f"effet le {effet}, {borne} : le {at} est dans la période que les métadonnées "
                    "annoncent ; ce n'est pas dire l'accord en vigueur (ni dénonciation ni "
                    "révision ne sont publiées)")


_SIRET = re.compile(r"^\d{14}$")
_SIREN = re.compile(r"^\d{9}$")


# ---------------------------------------------------------------------------
# Lecture
# ---------------------------------------------------------------------------


class Accords:
    """Lecture seule des accords d'entreprise d'une base."""

    def __init__(self, db_path: Path | str) -> None:
        p = Path(db_path)
        if not p.is_file():
            raise FileNotFoundError(f"base absente : {p}")
        self.db = sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA query_only = ON")
        if not self.db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' "
                               "AND name = 'accords_entreprise'").fetchone():
            raise ValueError(f"la base ne porte pas les accords d'entreprise (ACCO) : {p} ; "
                             "`juris.py --db <copie> build --fond acco` les ingère")

    def close(self) -> None:
        self.db.close()

    def _base(self) -> BaseAcco:
        r = self.db.execute("SELECT name, stamp FROM archives WHERE fond = 'acco' "
                            "ORDER BY stamp DESC LIMIT 1").fetchone()
        n = self.db.execute("SELECT COUNT(*) FROM nodes WHERE fond = 'acco'").fetchone()[0]
        return BaseAcco(derniere_archive=r["name"] if r else None,
                        date_derniere_archive=r["stamp"] if r else None, accords_en_base=n)

    def _conventions(self, idccs: set[str]) -> dict[str, str]:
        if not idccs:
            return {}
        q = ",".join("?" * len(idccs))
        return {r["idcc"]: r["title"] or "" for r in self.db.execute(
            f"SELECT idcc, title FROM nodes WHERE kind = 'conteneur' AND fond = 'kali' "
            f"AND idcc IN ({q})", sorted(idccs))}

    def _liens(self, ids: list[str]) -> tuple[dict[str, sqlite3.Row], dict[str, list[sqlite3.Row]]]:
        """Pour ces accords : la ligne d'avenant de chacun (sa base), et les avenants rattachés
        à chacun, avec titre et signature de l'autre accord."""
        if not ids:
            return {}, {}
        bases: dict[str, sqlite3.Row] = {}
        enfants: dict[str, list[sqlite3.Row]] = {}
        for i in range(0, len(ids), 500):
            part = ids[i:i + 500]
            q = ",".join("?" * len(part))
            for r in self.db.execute(
                    "SELECT v.avenant, v.base, v.issue, v.regle, n.title, a.signature "
                    "FROM acco_avenants v LEFT JOIN nodes n ON n.node_id = v.base "
                    "LEFT JOIN accords_entreprise a ON a.node_id = v.base "
                    f"WHERE v.avenant IN ({q})", part):
                bases[r["avenant"]] = r
            for r in self.db.execute(
                    "SELECT v.avenant, v.base, v.issue, v.regle, n.title, a.signature "
                    "FROM acco_avenants v JOIN nodes n ON n.node_id = v.avenant "
                    "JOIN accords_entreprise a ON a.node_id = v.avenant "
                    f"WHERE v.base IN ({q}) ORDER BY a.signature, v.avenant", part):
                enfants.setdefault(r["base"], []).append(r)
        return bases, enfants

    def accords_employeur(self, at: date, *, siret: Optional[str] = None,
                          siren: Optional[str] = None, theme: Optional[str] = None,
                          limite: int = LIMITE_ACCORDS) -> ReponseAccords:
        """Les accords d'un employeur (SIRET, ou SIREN pour tous ses établissements)
        conclus à la date `at` ou avant, situés dans leur période annoncée."""
        if (siret is None) == (siren is None):
            raise ValueError("un SIRET ou un SIREN, pas les deux ni aucun")
        if siret is not None and not _SIRET.match(siret):
            raise ValueError(f"SIRET illisible : {siret!r} (14 chiffres)")
        if siren is not None and not _SIREN.match(siren):
            raise ValueError(f"SIREN illisible : {siren!r} (9 chiffres)")
        if limite < 0:
            raise ValueError("limite négative")
        cle, val = ("siret", siret) if siret else ("siren", siren)
        lignes = self.db.execute(
            "SELECT a.*, n.title, n.anomalies, n.provenance FROM accords_entreprise a "
            f"JOIN nodes n USING (node_id) WHERE a.{cle} = ? "
            "ORDER BY a.signature DESC, a.node_id", (val,)).fetchall()
        autres = None
        if siret is not None:
            autres = self.db.execute(
                "SELECT COUNT(*) FROM accords_entreprise a JOIN nodes n USING (node_id) "
                "WHERE a.siren = ? AND a.siret <> ?", (siret[:9], siret)).fetchone()[0]

        def a_le_theme(r: sqlite3.Row) -> bool:
            return theme is None or any(t.get("code") == theme for t in json.loads(r["themes"] or "[]"))

        hors_theme = sum(1 for r in lignes if not a_le_theme(r))
        lignes = [r for r in lignes if a_le_theme(r)]
        apres = [r for r in lignes if r["signature"] and _date(r["signature"]) > at]
        retenues = [r for r in lignes if not (r["signature"] and _date(r["signature"]) > at)]
        bases, enfants = self._liens([r["node_id"] for r in retenues])
        conventions = self._conventions({r["idcc"] for r in retenues if r["idcc"]})

        sit: Counter = Counter({k: 0 for k in SITUATIONS})
        motifs: Counter = Counter({k: 0 for k in MOTIFS})
        issues: Counter = Counter()
        idcc: Counter = Counter({"connu_de_la_base": 0, "inconnu_de_la_base": 0, "absent": 0})
        accords: list[Accord] = []
        n_av = n_av_ratt = n_partiel = n_prorogeables = 0
        for r in retenues:
            sig, effet, fin = _date(r["signature"]), _date(r["effet"]), _date(r["fin"])
            ad = situer(at, sig, effet, fin, bool(r["fin_sentinelle"]))
            sit[ad.situation] += 1
            if ad.motif:
                motifs[ad.motif] += 1
            connu = None if r["idcc"] is None else r["idcc"] in conventions
            idcc["absent" if connu is None else "connu_de_la_base" if connu else
                 "inconnu_de_la_base"] += 1
            n_partiel += r["conforme"] == 0
            base = None
            if r["nature"] == "AVENANT":
                n_av += 1
                b = bases.get(r["node_id"])
                if b is not None:
                    issues[b["issue"]] += 1
                    n_av_ratt += b["base"] is not None
                    base = Lien(node_id=b["base"], titre=b["title"], signature=_date(b["signature"]),
                                issue=b["issue"], regle=b["regle"])
            fils = enfants.get(r["node_id"], [])
            avenants = [Lien(node_id=e["avenant"], titre=e["title"],
                             signature=_date(e["signature"]), issue=e["issue"], regle=e["regle"])
                        for e in fils if e["signature"] and _date(e["signature"]) <= at]
            apres_fin = sum(1 for e in fils if fin and e["signature"] and _date(e["signature"]) > fin)
            n_prorogeables += apres_fin > 0
            if len(accords) >= limite:
                continue
            try:
                prov = Provenance.model_validate_json(r["provenance"]) if r["provenance"] else None
            except ValueError:
                prov = None
            accords.append(Accord(
                node_id=r["node_id"], numero=r["numero"], nature=r["nature"], titre=r["title"],
                siret=r["siret"], raison_sociale=r["raison_sociale"],
                etablissement="meme_siret" if siret is None or r["siret"] == siret
                else "autre_siret_meme_siren",
                unite=r["unite"], idcc=r["idcc"], idcc_connu_de_la_base=connu,
                convention=conventions.get(r["idcc"]) if r["idcc"] else None,
                signature=sig, depot=_date(r["depot"]), effet=effet, fin=fin,
                duree_indeterminee=bool(r["fin_sentinelle"]),
                themes=[Theme(**t) for t in json.loads(r["themes"] or "[]")],
                publication_partielle=None if r["conforme"] is None else r["conforme"] == 0,
                statut=statut(sig, effet, fin, bool(r["fin_sentinelle"])),
                a_la_date=ad, base=base, avenants=avenants,
                avenants_apres_fin_annoncee=apres_fin,
                anomalies=json.loads(r["anomalies"]) if r["anomalies"] else [],
                provenance=prov,
            ))
        dec = DecompteAccords(
            date=at, accords_employeur=len(lignes), hors_theme=hors_theme,
            signes_apres_la_date=len(apres),
            signes_apres_effet_anterieur=sum(1 for r in apres if r["effet"]
                                             and _date(r["effet"]) <= at),
            retenus=len(retenues), affiches=len(accords), par_situation=dict(sit),
            non_determinables=dict(motifs), statut_actuel_non_determinable=len(retenues),
            autres_etablissements_meme_siren=autres, avenants_retenus=n_av,
            avenants_rattaches=n_av_ratt, avenants_par_issue=dict(issues.most_common()),
            publication_partielle=n_partiel, idcc=dict(idcc), libelles=dict(MOTIFS),
        )
        base_info = self._base()
        return ReponseAccords(
            base=base_info,
            filtres=FiltresAccords(date=at, siret=siret, siren=siren, theme=theme, limite=limite),
            avertissements=self._avertissements(at, dec, base_info, siret, n_prorogeables),
            decompte=dec, accords=accords)

    def _avertissements(self, at: date, d: DecompteAccords, b: BaseAcco, siret: Optional[str],
                        prorogeables: int) -> list[str]:
        av = [AVERTISSEMENT_STATUT, AVERTISSEMENT_TEXTE]
        quand = (b.date_derniere_archive or "?")[:10]
        av.append(
            f"Couverture : accords conclus depuis le {DEBUT_FONDS} et diffusés au plus tard par "
            f"{b.derniere_archive or 'aucune archive'} ({quand}). La diffusion traîne (la moitié "
            "des accords paraît dans les 30 jours du dépôt, 6,6 % plus d'un an après) : l'absence "
            "d'un accord en base ne prouve pas qu'il n'existe pas.")
        if at < DEBUT_FONDS:
            av.append(f"La date demandée précède le début du fonds ({DEBUT_FONDS}) : aucun accord "
                      "antérieur n'est publié en open data.")
        if d.accords_employeur == 0:
            av.append("Aucun accord en base pour cet employeur" + (" sous ce thème" if d.hors_theme
                                                                   else "")
                      + " : ce n'est pas la preuve qu'il n'en a conclu aucun (fonds depuis 2017, "
                      "diffusion différée, dépôt possible sous un autre SIRET ou par le groupe).")
        if siret is not None:
            av.append(f"Établissement : un accord d'entreprise peut être déposé sous le SIRET d'un "
                      f"autre établissement (le siège) ; {d.autres_etablissements_meme_siren} "
                      f"accord(s) du même SIREN sous un autre SIRET, non listés (`--siren` pour "
                      "les lister). Un accord de groupe ou d'UES déposé sous un autre SIREN "
                      "n'est pas vu.")
        if d.signes_apres_effet_anterieur:
            av.append(f"{d.signes_apres_effet_anterieur} accord(s) signé(s) après la date prennent "
                      "effet à la date ou avant (rétroactivité) : non retenus, ils n'étaient pas "
                      "conclus à la date (`signes_apres_effet_anterieur`).")
        if prorogeables:
            av.append(f"{prorogeables} accord(s) retenu(s) ont un avenant rattaché signé après "
                      "leur fin annoncée : cette fin a pu être prorogée.")
        if d.avenants_retenus:
            av.append(f"Avenants : {d.avenants_rattaches} sur {d.avenants_retenus} rattachés à "
                      "leur accord de base par les dates de leur titre (étage 5) ; c'est un "
                      "indice, pas un lien publié par la source. Sans date dans le titre, ou base "
                      "antérieure au fonds, l'avenant reste sans base, motif donné.")
        if d.publication_partielle:
            av.append(f"{d.publication_partielle} accord(s) publiés en version partielle "
                      "(CONFORME_VERSION_INTEGRALE à false).")
        if d.idcc["inconnu_de_la_base"] or d.idcc["absent"]:
            av.append("IDCC : celui que l'accord déclare au jour de sa signature ; "
                      f"{d.idcc['inconnu_de_la_base']} inconnu(s) de la base (9999, codes de "
                      f"statut, conventions absentes), {d.idcc['absent']} absent(s).")
        if d.par_situation.get("non_determinable"):
            av.append(f"{d.par_situation['non_determinable']} accord(s) que la base ne situe pas à "
                      "la date : à restituer avec leur motif (`decompte.non_determinables`).")
        if d.affiches < d.retenus:
            av.append(f"{d.retenus - d.affiches} accord(s) retenu(s) non affiché(s) (limite "
                      f"{d.affiches}) ; le décompte les compte tous.")
        return av


# ---------------------------------------------------------------------------
# Niveau entreprise de l'articulation (ACCES-05, décision 0034)
# ---------------------------------------------------------------------------
#
# Avec un employeur désigné, la chaîne loi → branche → entreprise liste ses
# accords conclus à la date dont un thème ACCO se rapporte à la matière. C'est
# un indice : le thème est déclaré par le déposant, la base n'a pas le texte,
# et rien ne dit qu'un accord porte sur la matière, s'applique, ou l'emporte.

#: Thèmes ACCO (`THEMES/THEME/CODE`) qui se rapportent à une matière de
#: l'articulation, par thème de matière (`articulation.THEMES`) : table stricte,
#: décidée par Reda le 2026-12-20. Les thèmes larges (salaires 041/042, primes
#: 044, formation 101) n'y sont pas : « évolution des salaires » n'est pas
#: « salaires minima hiérarchiques ». Une matière absente n'a pas de
#: correspondant : aucun accord ne lui est rapporté.
THEMES_ARTICULATION: dict[str, tuple[str, ...]] = {
    "classifications": ("091",),
    "garanties_collectives": ("111", "112", "113"),
    "duree_du_travail": ("051", "055", "056", "059"),
    "egalite_professionnelle": ("081", "083"),
    "penibilite": ("061", "064"),
    "travailleurs_handicapes": ("073",),
    "delegues_syndicaux": ("121",),
}
#: « Autre, précisez » : un thème qui ne dit pas la matière.
THEME_AUTRE = "131"


class AccordRapporte(_Modele):
    """Un accord de l'employeur dont un thème se rapporte à la matière : un indice."""

    node_id: str
    nature: str
    titre: Optional[str]
    siret: Optional[str]
    idcc: Optional[str] = Field(description="convention que l'accord déclare au jour de sa "
                                            "signature, qui peut n'être pas celle de la chaîne")
    themes_rapportes: list[Theme] = Field(description="ses thèmes qui se rapportent à la matière")
    statut: str = Field(description="« conclu le…, effet le…, fin annoncée le… ; statut actuel "
                                    "non déterminable »")
    a_la_date: ALaDateAccord
    provenance: Optional[Provenance]


class DecompteEntreprise(_Modele):
    """Ce que le niveau entreprise ne montre pas, toujours présent."""

    accords_employeur: int = Field(description="accords en base pour le SIRET ou le SIREN, "
                                               "toutes dates")
    signes_apres_la_date: int
    retenus: int = Field(description="conclus à la date ou avant (ou sans date de signature)")
    rapportes: int = Field(description="retenus dont un thème se rapporte à la matière")
    affiches: int
    sans_theme: int = Field(description="retenus sans aucun thème publié")
    autre_seul: int = Field(description="retenus dont le seul thème est « Autre, précisez »")
    autres_themes: int = Field(description="retenus à thèmes publiés, aucun ne se rapportant "
                                           "à la matière")
    rapportes_par_situation: dict[str, int] = Field(description="somme = rapportes")
    rapportes_autre_idcc: int = Field(description="rapportés qui déclarent une autre convention "
                                                  "que celle de la chaîne, ou aucune")

    @model_validator(mode="after")
    def _juste(self) -> "DecompteEntreprise":
        if self.rapportes + self.sans_theme + self.autre_seul + self.autres_themes != self.retenus:
            raise ValueError("niveau entreprise : les issues ne font pas les retenus")
        if self.retenus + self.signes_apres_la_date != self.accords_employeur:
            raise ValueError("niveau entreprise : retenus et signés après ne font pas les accords")
        if sum(self.rapportes_par_situation.values()) != self.rapportes:
            raise ValueError("niveau entreprise : les situations ne font pas les rapportés")
        if self.affiches > self.rapportes or self.rapportes_autre_idcc > self.rapportes:
            raise ValueError("niveau entreprise : plus d'accords affichés, ou d'une autre "
                             "convention, que rapportés")
        return self


class NiveauEntreprise(_Modele):
    """Les accords de l'employeur rapportés à la matière de la chaîne, à la date."""

    siret: Optional[str] = None
    siren: Optional[str] = None
    themes_acco: dict[str, list[str]] = Field(
        description="thème de chaque matière de la chaîne → thèmes ACCO qui s'y rapportent "
                    "(table stricte, décision 0034) ; liste vide : pas de correspondant")
    accords: list[AccordRapporte] = Field(description="les plus récemment signés d'abord ; "
                                                      "coupe `limite`, total : `decompte.rapportes`")
    decompte: DecompteEntreprise


def niveau_entreprise(acc: Accords, at: date, themes_matieres: Iterable[Optional[str]], *,
                      idcc: Optional[str] = None, siret: Optional[str] = None,
                      siren: Optional[str] = None,
                      limite: int = LIMITE_ACCORDS) -> NiveauEntreprise:
    """Les accords de l'employeur conclus à `at` ou avant dont un thème ACCO se
    rapporte à l'un des thèmes de matière (`THEMES_ARTICULATION`). Les règles de
    statut et de situation sont celles de `accords_employeur`, dont la réponse
    entière est relue ici. L'IDCC que déclare l'accord ne filtre pas : il est
    rapporté, et compté quand il n'est pas `idcc`, celui de la chaîne."""
    rep = acc.accords_employeur(at, siret=siret, siren=siren, limite=10 ** 9)
    themes_acco = {t: list(THEMES_ARTICULATION.get(t, ())) for t in themes_matieres if t}
    vises = {c for codes in themes_acco.values() for c in codes}
    sit: Counter = Counter({k: 0 for k in SITUATIONS})
    sans = autre = autres = 0
    rapportes: list[AccordRapporte] = []
    for a in rep.accords:
        codes = {t.code for t in a.themes}
        if not codes:
            sans += 1
        elif codes == {THEME_AUTRE}:
            autre += 1
        elif not codes & vises:
            autres += 1
        else:
            sit[a.a_la_date.situation] += 1
            rapportes.append(AccordRapporte(
                node_id=a.node_id, nature=a.nature, titre=a.titre, siret=a.siret, idcc=a.idcc,
                themes_rapportes=[t for t in a.themes if t.code in vises], statut=a.statut,
                a_la_date=a.a_la_date, provenance=a.provenance))
    d = rep.decompte
    return NiveauEntreprise(
        siret=siret, siren=siren, themes_acco=themes_acco, accords=rapportes[:limite],
        decompte=DecompteEntreprise(
            accords_employeur=d.accords_employeur, signes_apres_la_date=d.signes_apres_la_date,
            retenus=d.retenus, rapportes=len(rapportes), affiches=min(len(rapportes), limite),
            sans_theme=sans, autre_seul=autre, autres_themes=autres,
            rapportes_par_situation=dict(sit),
            rapportes_autre_idcc=sum(a.idcc != idcc for a in rapportes)))


# ---------------------------------------------------------------------------
# Rendu texte (CLI)
# ---------------------------------------------------------------------------


def _abrege(titre: str, n: int = 90) -> str:
    """Première ligne du titre, coupée à un mot près au-delà de `n` caractères."""
    ligne = titre.splitlines()[0]
    if len(ligne) <= n:
        return ligne
    return ligne[:n].rsplit(" ", 1)[0] + " …"


def texte(rep: ReponseAccords) -> str:
    """Rendu lisible d'une réponse, décompte et avertissements compris."""
    f, d = rep.filtres, rep.decompte
    qui = f"SIRET {f.siret}" if f.siret else f"SIREN {f.siren}"
    out = [f"Accords d'entreprise — {qui} — au {f.date}"
           + (f" — thème {f.theme}" if f.theme else ""),
           f"  base : {rep.base.accords_en_base} accords, dernière archive "
           f"{rep.base.derniere_archive}"]
    out.append(f"  décompte : {d.accords_employeur} accord(s) de l'employeur ; "
               f"{d.signes_apres_la_date} signé(s) après la date ; {d.retenus} retenu(s) : "
               + ", ".join(f"{k} {v}" for k, v in d.par_situation.items()))
    if d.par_situation.get("non_determinable"):
        out.append("  non déterminables : " + ", ".join(
            f"{k} {v}" for k, v in d.non_determinables.items() if v))
    for a in rep.accords:
        out.append(f"\n  {a.node_id}  {a.nature}  {a.numero or ''}  [{a.a_la_date.situation}"
                   + (f" : {a.a_la_date.motif}" if a.a_la_date.motif else "") + "]")
        out.append(f"    {a.titre or '(sans titre)'}")
        out.append(f"    {a.statut}")
        out.append(f"    {a.raison_sociale or ''} · SIRET {a.siret} · IDCC {a.idcc or '—'}"
                   + (f" ({_abrege(a.convention)})" if a.convention else
                      " (inconnu de la base)" if a.idcc_connu_de_la_base is False else ""))
        if a.themes:
            out.append("    thèmes : " + " ; ".join(f"{t.code} {t.libelle}" for t in a.themes))
        if a.base is not None:
            out.append(f"    base : {a.base.node_id or '—'} ({a.base.issue})")
        for e in a.avenants:
            out.append(f"    avenant : {e.node_id} signé le {e.signature} ({e.issue})")
        if a.avenants_apres_fin_annoncee:
            out.append(f"    {a.avenants_apres_fin_annoncee} avenant(s) rattaché(s) signé(s) après "
                       "la fin annoncée : fin peut-être prorogée")
        if a.anomalies:
            out.append("    anomalies : " + ", ".join(a.anomalies))
        if a.provenance is not None:
            p = a.provenance
            out.append(f"    source : {p.archive} · {p.path_in_archive} · sha256 {p.sha256[:12]}…")
    out.append("")
    out += ["  ! " + x for x in rep.avertissements]
    return "\n".join(out)
