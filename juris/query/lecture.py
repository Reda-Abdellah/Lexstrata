"""Lecture de la base : les réponses typées, construites sur `PointInTime`.

Chaque méthode est une question qu'un client pose (le skill par la ligne de
commande, le serveur MCP d'ACCES-02 par ses outils, mêmes noms) et rend un
modèle de `sorties.py`. Aucune règle de sélection ici : quels articles, à
quelle date, avec quelle opposabilité, tout vient de `PointInTime`. Ce module
assemble, compte et explique ; il ne choisit rien.

La base s'ouvre en lecture seule.
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Optional

from pydantic import ValidationError

from ..cookbook.store import Store
from ..schemas.common import Provenance
from . import fts
from .acco import Accords, ReponseAccords, niveau_entreprise
from .articulation import LIMITES_TOUJOURS, PORTEE, Articulation
from .articulation_sorties import (
    LIMITE_ARTICULATION,
    VERSION_ARTICULATION_ENTREPRISE,
    Chaine,
    ReponseRegime,
)
from .fait_generateur import FaitGenerateur
from .pit import UNDETERMINED, Hit, PointInTime
from .sorties import (
    VERSION_SORTIES_APPLICATION,
    VERSION_SORTIES_FAIT_GENERATEUR,
    AccordLie,
    ALaDate,
    Anomalie,
    Base,
    Chronique,
    Decompte,
    DecompteHistorique,
    Ecart,
    Entonnoir,
    EtatBase,
    Extension,
    Filtres,
    HorsConvention,
    Intervalle,
    Rattachement,
    Redaction,
    ReponseArticle,
    ReponseHistorique,
    ReponseNorme,
    ReponseRecherche,
)

_IN_FORCE = {"VIGUEUR", "VIGUEUR_ETEN", "VIGUEUR_NON_ETEN"}
_ECARTS = ("etendu_apres", "non_etendu")
_OPP_INDET = ("extension_non_datee", "extension_non_renseignee")

_NOTE_HORS = (
    "Articles d'accords sans IDCC (conteneurs TI : accords professionnels ou "
    "interprofessionnels) en vigueur à cette date, que le filtre par IDCC ne voit pas. "
    "Aucun n'est rattaché à cette convention (décision 0005) : un accord n'est pas "
    "présumé applicable. "
)
NOTE_HORS_CONVENTION = _NOTE_HORS + (
    "`accords_lies_par_brochure` : ceux de ces accords qui partagent une brochure du "
    "Journal officiel avec la convention ; la brochure est un regroupement éditorial, "
    "pas un critère d'application : un accord listé est à examiner. "
    "`accords_non_situes` : accords qu'aucune brochure ne rattache à une convention, "
    "dont les accords nationaux interprofessionnels."
)
NOTE_HORS_CONVENTION_NON_CALCULE = _NOTE_HORS + (
    "Accords liés par brochure et accords non situés : non calculés, la base ne porte "
    "pas les brochures des conteneurs (rejouer `juris.py build --fond kali --force`)."
)


_FORME = {"trou_dans_la_chronique": "trou", "chevauchement": "chevauchement",
          "validite_inversee": "validite_inversee"}


def _fenetre(h: Hit, motif: str, at: date) -> Optional[Anomalie]:
    """L'anomalie consignée de `h` qui fonde `motif` à la date `at`."""
    for a in (anomalie(x) for x in h.anomalies):
        if a.forme != _FORME.get(motif) or a.debut is None or a.fin is None:
            continue
        lo, hi = (a.fin, a.debut) if a.forme == "validite_inversee" else (a.debut, a.fin)
        if lo <= at < hi:
            return a
    return None


def _explication(v: str, o: Optional[str], h: Hit, motif: Optional[str] = None,
                 at: Optional[date] = None) -> str:
    a = _fenetre(h, motif, at) if (motif in _FORME and at) else None
    if motif == "trou_dans_la_chronique" and a:
        return (f"hors vigueur selon son intervalle [{h.valid_start or 'début absent'} → "
                f"{h.valid_end or 'fin absente'}[, mais la date tombe dans un trou consigné "
                f"[{a.debut} → {a.fin}[ entre cette rédaction et {a.voisine} : aucune rédaction "
                "de la chronique n'est en vigueur selon la source, qui ne dit pas pourquoi ; "
                "non déterminable")
    if motif == "validite_inversee" and a:
        return (f"la source donne une fin ({a.fin}) antérieure au début ({a.debut}) ; la date "
                "tombe entre les deux : vigueur non déterminable (fin neutralisée en base)")
    if motif == "chevauchement" and a:
        return (f"en vigueur selon son intervalle, mais {a.voisine}, de la même chronique, "
                f"l'est aussi sur [{a.debut} → {a.fin}[ (chevauchement consigné) : laquelle "
                "s'applique n'est pas déterminable")
    if v == "hors_vigueur":
        return (f"hors vigueur à cette date : rédaction valable "
                f"[{h.valid_start or 'début absent'} → {h.valid_end or 'fin absente'}[")
    if v == "indeterminee":
        return UNDETERMINED["validite_indeterminee"]
    ext = h.ext_start
    return "en vigueur ; " + {
        "opposable": f"étendu, extension effective le {ext} (publication de l'arrêté), "
                     "antérieure à la date : opposable à toute la branche",
        "extension_heritee": f"{UNDETERMINED['extension_heritee']} ; extension du texte "
                             f"effective le {ext}",
        "etendu_apres": f"étendu, mais extension effective le {ext}, après cette date : "
                        "à cette date, n'oblige que les adhérents d'une organisation signataire",
        "non_etendu": "non étendu selon la source : n'oblige que les adhérents d'une "
                      "organisation signataire",
    }.get(o or "", UNDETERMINED.get(o or "", "opposabilité inconnue"))


#: Accords listés au plus par défaut, par l'outil `accords_entreprise` : environ
#: 1,8 Ko par accord avec sa provenance, 37 Ko pour 20 (mesuré sur le plus gros
#: SIREN du fonds, 3 295 accords), sous `TAILLE_MAX` du serveur.
LIMITE_ACCORDS_OUTIL = 20


def _pas_un_accord(h: Optional[Hit]) -> None:
    """Un accord d'entreprise (ACCO) ne se lit pas comme une rédaction : `pit` lui
    donnerait une vigueur tirée de sa période d'effet, que la base n'affirme jamais
    (décision 0031). Il se lit par `accords_entreprise`, qui en rend le statut, la
    situation à la date et la provenance."""
    if h is not None and (h.fond or "").lower() == "acco":
        raise ValueError(
            f"{h.node_id} est un accord d'entreprise (ACCO) : la base ne lui attribue jamais "
            "de vigueur et ne le lit pas comme une rédaction ; le lire par accords_entreprise "
            "(siret ou siren de l'employeur, date), qui rend son statut, sa situation à la date "
            "et sa provenance")


#: Sur une base qui porte ACCO, deux phrases du module deviennent fausses :
#: elles sont remplacées à la lecture, et seulement là (ACCES-05, décision
#: 0034) ; sur une base sans ACCO, rien ne change.
LIMITE_SANS_ACCO = next(x for x in LIMITES_TOUJOURS if x.startswith("Le niveau de l'entreprise"))
LIMITE_ACCO = (
    "Le niveau de l'entreprise (ACCO) : la base a les métadonnées des accords d'entreprise "
    "publiés, sans leur texte ; avec siret ou siren, la chaîne liste ceux de l'employeur dont "
    "un thème déclaré se rapporte à la matière, un indice.")
_PORTEE_SANS_ACCO = "d'accords d'entreprise que la base n'a pas"
_PORTEE_ACCO = "d'accords d'entreprise dont la base n'a pas le texte"
assert _PORTEE_SANS_ACCO in PORTEE
PORTEE_ACCO = PORTEE.replace(_PORTEE_SANS_ACCO, _PORTEE_ACCO)


def _regime_acco(regime):
    """Le régime, sa limite sur le niveau entreprise dite pour une base avec ACCO."""
    return regime.model_copy(update={"limites": [
        LIMITE_ACCO if x == LIMITE_SANS_ACCO else x for x in regime.limites]})


AVERTISSEMENT_SANS_EMPLOYEUR = (
    "niveau entreprise : la base porte les métadonnées des accords d'entreprise (ACCO), sans "
    "leur texte ; avec siret ou siren, la chaîne liste ceux de l'employeur dont un thème "
    "déclaré se rapporte à la matière (un indice)")


def _avertissements_entreprise(n) -> list[str]:
    """Ce que le niveau entreprise est, et ce qu'il n'est pas (décision 0034)."""
    d = n.decompte
    av = [f"niveau entreprise : {d.rapportes} accord(s) de l'employeur conclus à la date dont un "
          "thème déclaré par le déposant se rapporte à la matière (table stricte des thèmes "
          "ACCO) : un indice. La base n'a pas leur texte ; elle ne dit ni qu'un accord est en "
          "vigueur, ni qu'il porte sur la matière, ni qu'il s'applique ou l'emporte sur la "
          "branche ; statut actuel non déterminable",
          f"niveau entreprise : sur {d.retenus} accord(s) retenus, {d.sans_theme} sans thème, "
          f"{d.autre_seul} au seul thème « Autre » et {d.autres_themes} à d'autres thèmes ne "
          "sont pas rapportés à la matière (`accords_entreprise` les liste tous) ; l'absence "
          "d'un accord en base ne prouve pas qu'il n'existe pas"]
    if d.rapportes_autre_idcc:
        av.append(f"niveau entreprise : {d.rapportes_autre_idcc} accord(s) rapporté(s) "
                  "déclarent une autre convention que celle de la chaîne, ou aucune (champ "
                  "`idcc`, déclaré au jour de la signature) : l'employeur peut avoir changé de "
                  "convention, ou relever de plusieurs")
    sans = sorted(t for t, codes in n.themes_acco.items() if not codes)
    if not n.themes_acco or sans:
        av.append("niveau entreprise : " + (
            "la matière n'a pas de thème reconnu" if not n.themes_acco else
            f"thème(s) sans correspondant ACCO ({', '.join(sans)})")
            + " : aucun accord ne lui est rapporté par la table")
    return av


class Lecture:
    """Questions posées à la base, réponses typées. Lecture seule.

    `fenetres_consignees=False` : ignorer trous, chevauchements et bornes
    inversées consignés (réponses d'avant ACCES-03). `clore_par_remplacante`
    : appliquer la règle R2 (voir `PointInTime`). Un `PointInTime` passé tel
    quel garde ses propres options."""

    def __init__(self, db: Path | str | Store | PointInTime, *,
                 fenetres_consignees: bool = True, clore_par_remplacante: bool = False) -> None:
        self.pit = db if isinstance(db, PointInTime) else PointInTime(
            db, read_anomalies=fenetres_consignees, close_by_successor=clore_par_remplacante)
        self._art: Optional[Articulation] = None
        self._acco: Optional[Accords] = None

    def close(self) -> None:
        if self._acco is not None:
            self._acco.close()
            self._acco = None
        self.pit.close()

    # -- briques -------------------------------------------------------------

    def _base(self) -> Base:
        last = self.pit.last_archive()
        return Base(
            derniere_archive=last["name"] if last else None,
            date_derniere_archive=last["stamp"] if last else None,
            index_plein_texte=fts.disponible(self.pit.store),
            fenetres_consignees=(self.pit.has_interval_anomalies()
                                 if self.pit.read_anomalies else None),
            rattachements=self.pit.has_rattachements,
        )

    def _avertissement_base(self) -> list[str]:
        if self.pit.read_anomalies and not self.pit.has_interval_anomalies():
            return ["la base ne porte pas les trous et chevauchements de l'étage 3 (DATA-06 "
                    "non rejoué) : ils ne sont pas comptés parmi les non déterminables ; "
                    "rejouer `juris.py build`"]
        return []

    def _avertissement_rattachements(self, idcc: Optional[str], textes_attaches: bool) -> list[str]:
        if idcc and textes_attaches and not self.pit.has_rattachements:
            return [f"la base ne porte pas les rattachements dérivés (étage 6, DATA-10, non "
                    f"rejoué) : les articles dont le texte figure dans le conteneur de l'IDCC "
                    f"{idcc} sans qu'ils le désignent ne sont pas vus ; rejouer `juris.py build`"]
        return []

    def _code(self, idcc: Optional[str], code: Optional[str]) -> Optional[str]:
        """Le filtre `code` (LEGI, DATA-10) : un identifiant `LEGITEXT…`, préfixe
        `legi_text:` toléré, que la base porte. Il n'est pas combinable avec
        `idcc` : la chaîne loi, branche, entreprise est l'objet de DATA-11. Un
        code inconnu est une erreur, pas une réponse vide : une liste vide se
        lirait comme l'absence de loi."""
        if not code:
            return None
        if idcc:
            raise ValueError("`idcc` et `code` : l'un ou l'autre ; restituer ensemble la loi et "
                             "la convention relève de l'articulation des niveaux (DATA-11) : "
                             "outil `articulation_a_date`, `juris.py articulation chaine`")
        code = code.strip().split(":", 1)[-1]
        connus = self.pit.codes()
        if code not in connus:
            raise ValueError(f"code « {code} » absent de la base ; codes en base : "
                             + (", ".join(connus) or "aucun (LEGI non ingéré)"))
        return code

    @staticmethod
    def _rattachement(d: Optional[dict]) -> Optional[Rattachement]:
        if not d:
            return None
        champs = ("idcc", "code", "conteneur", "texte", "rubrique", "brochure", "origine")
        return Rattachement(type=d["type"], **{k: d.get(k) for k in champs},
                            critere_application=d["type"] != "brochure")

    def _redaction(
        self, h: Hit, *, at: Optional[date] = None, motif: Optional[str] = None,
        texte: bool = False, requete: Optional[str] = None,
    ) -> Redaction:
        a_la_date = None
        if at is not None:
            q = self.pit.qualify_reason(h.node_id, at)
            if q is not None:
                v, o, m = q
                a_la_date = ALaDate(date=at, vigueur=v, opposabilite=o if v == "en_vigueur" else None,
                                    explication=_explication(v, o, h, m, at), motif=m,
                                    pas_encore_applicable=self._pas_encore(h, v, at))
        try:
            prov = Provenance.model_validate(h.provenance) if h.provenance else None
        except ValidationError:
            prov = None
        return Redaction(
            node_id=h.node_id, chronique=h.chronicle_id, fond=h.fond, idcc=h.idcc, code=h.code,
            niveau=h.niveau, territoire=h.territoire,
            rattachement=self._rattachement(h.rattachement),
            num=h.num, titre=h.title, etat_actuel=h.state,
            validite=Intervalle(debut=h.valid_start, fin=h.valid_end),
            extension=Extension(etendu=h.extended, debut=h.ext_start, fin=h.ext_end,
                                source=h.ext_source),
            a_la_date=a_la_date, motif=motif,
            chemin=_liste(h.path), parents=list(h.parents),
            provenance=prov, anomalies=[anomalie(a) for a in h.anomalies], citation=h.cite(),
            texte=h.text if texte else None,
            extrait=fts.extrait(h.text, requete) if requete else None,
            score=h.score,
        )

    @staticmethod
    def _decompte(c, *, opposable: bool, inherited: bool, affiches: int) -> Decompte:
        opp = c.by_opposability
        # Fenêtres consignées (ACCES-03), à zéro compris quand la base les lit :
        # trou et bornes inversées hors vigueur, chevauchement en vigueur.
        inter = c.by_interval
        base = {"validite_indeterminee": c.undetermined_validity,
                **{k: inter[k] for k in ("trou_dans_la_chronique", "validite_inversee",
                                         "chevauchement") if k in inter}}
        if opposable:
            retenus = c.opposable + (c.inherited if inherited else 0)
            ecartes = {k: opp.get(k, 0) for k in _ECARTS}
            motifs = _OPP_INDET + (() if inherited else ("extension_heritee",))
            non_det = {**base, **{k: opp.get(k, 0) for k in motifs}}
        else:
            retenus, ecartes = c.in_force - c.overlapping, {}
            non_det = base
        return Decompte(
            date=c.at, opposable_branche=opposable, inclut_extension_heritee=inherited,
            en_vigueur=c.in_force, retenus=retenus, affiches=affiches,
            ecartes_raison_connue=ecartes, non_determinables=non_det,
            total_non_determinables=sum(non_det.values()),
            par_opposabilite=dict(sorted(opp.items())),
            libelles={k: UNDETERMINED[k] for k in non_det},
            par_rattachement=dict(c.by_rattachement),
        )

    @staticmethod
    def _avertissements_liste(d: Decompte, articles: list[Redaction], filtres: Filtres,
                              prov_ko: list[str]) -> list[str]:
        out = []
        if d.affiches < d.retenus:
            out.append(f"{d.retenus - d.affiches} article(s) retenu(s) non affiché(s) : "
                       "préciser les filtres ou relever la limite")
        if d.total_non_determinables:
            out.append(f"{d.total_non_determinables} article(s) sur lesquels la base ne peut "
                       "pas conclure : à restituer avec leur motif (`non_determinables`)")
        chrons = {a.chronique for a in articles}
        # Deux rédactions listées d'une même chronique : un chevauchement que
        # l'étage 3 n'a pas consigné, faute de borne de fin (rédactions en
        # vigueur à fin ouverte, surtout le couple VIGUEUR_ETEN /
        # VIGUEUR_NON_ETEN de même début ; ACCES-03, docs/02 §3.4).
        doubles = [c for c, n in Counter(a.chronique for a in articles if a.chronique).items()
                   if n > 1]
        if doubles:
            out.append(f"{len(doubles)} chronique(s) ont plusieurs rédactions listées en vigueur "
                       "à cette date (" + ", ".join(doubles[:3]) + (" …" if len(doubles) > 3
                                                                   else "")
                       + ") sans chevauchement consigné (fin ouverte) : ne pas en choisir une "
                         "sans le dire ; comparer `etat_actuel` et `texte`")
        if filtres.num and len(chrons) > 1:
            # Liste coupée : on ne compte que les chroniques affichées.
            au_moins = "au moins " if d.affiches < d.retenus else ""
            out.append(f"la clé (IDCC, numéro « {filtres.num} ») désigne à cette date "
                       f"{au_moins}{len(chrons)} articles différents (chroniques distinctes) : les "
                       "départager par le texte ou la section (`chemin`), jamais au hasard")
        if not filtres.idcc and not filtres.code:
            out.append("aucun filtre de convention : la réponse mêle toutes les conventions "
                       "et les accords hors convention")
        if prov_ko:
            out.append(f"provenance absente ou illisible pour {len(prov_ko)} rédaction(s) : "
                       + ", ".join(prov_ko[:5]))
        return out

    # -- questions -----------------------------------------------------------

    def norme_a_date(
        self, at: date, *, idcc: Optional[str] = None, code: Optional[str] = None,
        num: Optional[str] = None, contient: Optional[str] = None,
        opposable_branche: bool = False, inclut_extension_heritee: bool = False,
        limite: int = 20, texte: bool = False,
        requete: Optional[str] = None, champ: Optional[str] = None,
        fond: Optional[str] = "kali", textes_attaches: bool = True,
        fait_generateur: Optional[str | FaitGenerateur] = None,
    ) -> ReponseNorme:
        """Articles en vigueur (ou opposables à toute la branche) à la date `at`.

        `requete` restreint par le plein texte, sans rien changer d'autre ;
        `rechercher()` y ajoute l'entonnoir. `fond` : KALI par défaut, `None`
        pour tous les fonds (LEGI compris depuis DATA-08). `code` : un code
        LEGI (`LEGITEXT…`), qui désigne son fonds (`fond` est alors ignoré).

        `textes_attaches` (DATA-10, décision 0010) : sous `idcc`, lister aussi
        les articles dont le texte figure dans le conteneur de la convention
        sans qu'ils la désignent, chacun avec son `rattachement` ; `False` :
        réponses d'avant.

        `fait_generateur` (DATA-16, décision 0025) : un fait daté, distinct de
        `at` (« exercice_clos:2021-12-31 », « imposition:2020 », ou un
        `FaitGenerateur`). La liste reste celle de `at` ; chaque rédaction listée
        porte en plus `au_fait`, la rédaction de sa chronique qui s'applique à
        ce fait par la règle du §2.9 bis de `docs/02`. Sans lui, la réponse est
        celle d'avant, à l'octet."""
        fait = FaitGenerateur.lire(fait_generateur) if isinstance(fait_generateur, str) \
            else fait_generateur
        code = self._code(idcc, code)
        if code:
            fond = None                       # le code désigne son fonds
        expr = fts.expression(requete, champ=champ) if requete else None
        inherited = opposable_branche and inclut_extension_heritee
        attaches = bool(textes_attaches and idcc and self.pit.has_rattachements)
        kw = dict(idcc=idcc, num=num, contains=contient, requete=expr, fond=fond, code=code,
                  textes_attaches=textes_attaches)
        # `limite=0` : le décompte seul, sans parcourir les listes.
        hits = self.pit.in_force(at, require_extension=opposable_branche,
                                 include_inherited=inherited, limit=limite, **kw) if limite else []
        und = self.pit.undetermined(at, require_extension=opposable_branche,
                                    include_inherited=inherited, limit=limite,
                                    **kw) if limite else []
        c = self.pit.census(at, **kw)
        filtres = Filtres(date=at, idcc=idcc, code=code, num=num, contient=contient,
                          requete=requete, expression_fts=expr,
                          opposable_branche=opposable_branche,
                          inclut_extension_heritee=inherited, fond=fond,
                          fenetres_consignees=self.pit.read_anomalies,
                          clore_par_remplacante=self.pit.close_by_successor,
                          textes_attaches=attaches if idcc else bool(textes_attaches))
        articles = [self._redaction(h, at=at, texte=texte, requete=requete) for h in hits]
        indet = [self._redaction(h, at=at, motif=why, texte=texte, requete=requete)
                 for h, why in und]
        decompte = self._decompte(c, opposable=opposable_branche, inherited=inherited,
                                  affiches=len(articles))
        hors = self._hors_convention(at, idcc, contient, expr) if idcc else None
        prov_ko = [r.node_id for r in articles + indet if r.provenance is None]
        avert_fait: list[str] = []
        extra: dict = {}
        if fait is not None:
            articles, indet, avert_fait = self._au_fait(articles, indet, fait)
            filtres = filtres.model_copy(update={"fait_generateur": fait})
            extra = {"version": VERSION_SORTIES_FAIT_GENERATEUR}
        avert_app = self._avertissements_application(articles + indet)
        if avert_app:
            extra = {"version": VERSION_SORTIES_APPLICATION}
        return ReponseNorme(
            base=self._base(), filtres=filtres, decompte=decompte, articles=articles,
            non_determinables=indet, hors_convention=hors,
            avertissements=self._avertissement_base()
            + self._avertissement_rattachements(idcc, textes_attaches)
            + self._avertissements_liste(decompte, articles, filtres, prov_ko)
            + self._avertissements_attaches(decompte, articles + indet, idcc)
            + self._avertissements_hors(hors, idcc) + avert_fait + avert_app,
            **extra,
        )

    # -- application différée (DATA-22, décision 0032) -------------------------

    def _pas_encore(self, h: Hit, v: str, at: date):
        """`a_la_date.pas_encore_applicable` : pour une rédaction LEGI en vigueur à
        `at`, ce que son NOTA dit de son application (`PointInTime.pas_encore_applicable`)."""
        if v != "en_vigueur" or (h.fond or "").lower() != "legi":
            return None
        return self.pit.pas_encore_applicable(h.node_id, at)

    @staticmethod
    def _avertissements_application(redactions: list[Redaction]) -> list[str]:
        """« En vigueur, pas encore applicable » : un avertissement par phrase de NOTA, avec la
        date, la phrase et la provenance de chaque rédaction concernée ; puis ce que le silence
        ne dit pas. Vide sans rédaction concernée : la réponse est alors celle d'avant, à
        l'octet."""
        groupes: dict[tuple, dict[str, Redaction]] = {}
        for r in redactions:
            x = r.a_la_date.pas_encore_applicable if r.a_la_date else None
            if x is not None:
                groupes.setdefault((r.a_la_date.date, x.date_application, x.extrait, x.objet),
                                   {}).setdefault(r.node_id, r)
        out = []
        for (at, app, extrait, objet), rs in groupes.items():
            qui = " ; ".join(
                f"{r.node_id} ({r.num or '?'}"
                + (f", archive {r.provenance.archive}, fichier {r.provenance.path_in_archive}, "
                   f"SHA-256 {r.provenance.sha256}" if r.provenance else ", provenance absente")
                + ")" for r in rs.values())
            out.append(f"en vigueur au {at}, pas encore applicable d'après son NOTA : application "
                       f"au {app}" + (f" pour les faits « {objet} »" if objet else "")
                       + f" — « {extrait} » (NOTA/CONTENU) — {len(rs)} rédaction(s) : {qui}. "
                       "Un avertissement : la rédaction reste celle en vigueur à cette date "
                       "(liste, décompte et opposabilité inchangés) ; la portée, tout ou partie de "
                       "l'article, se lit dans la phrase ; à restituer avec la rédaction "
                       "(`a_la_date.pas_encore_applicable`)")
        if out:
            out.append("seule une date d'application unique lue dans le NOTA est signalée : un "
                       "NOTA à plusieurs dates de début, ou dont l'application attend un décret, "
                       "une publication ou un événement, ne l'est pas, sans que la rédaction soit "
                       "dite applicable pour autant")
        return out

    def _au_fait(self, articles: list[Redaction], indet: list[Redaction], fait: FaitGenerateur
                 ) -> tuple[list[Redaction], list[Redaction], list[str]]:
        """`au_fait` sur chaque rédaction listée : la rédaction de sa chronique qui s'applique
        au fait (une lecture par chronique), et l'avertissement qui résume."""
        memo: dict[str, object] = {}

        def avec(r: Redaction) -> Redaction:
            cle = r.chronique or r.node_id
            if cle not in memo:
                memo[cle] = self.pit.application_au_fait(r.node_id, fait)
            return r.model_copy(update={"au_fait": memo[cle]})

        articles = [avec(r) for r in articles]
        indet = [avec(r) for r in indet]
        listees = articles + indet
        issues = Counter(r.au_fait.issue for r in listees if r.au_fait)
        autre = sum(1 for r in listees if r.au_fait and r.au_fait.redaction
                    and r.au_fait.redaction != r.node_id)
        avert = [f"fait générateur {fait.ecrit()} : la liste est celle de la date de la question ; "
                 "`au_fait` dit, pour chaque rédaction listée, celle de sa chronique qui s'applique "
                 "au fait (" + ", ".join(f"{k} {v}" for k, v in sorted(issues.items())) + ")"
                 + (f" ; pour {autre}, une autre rédaction que celle listée" if autre else "")]
        if issues.get("non_determinable"):
            avert.append(f"{issues['non_determinable']} rédaction(s) listée(s) dont la règle "
                         "applicable au fait n'est pas déterminable (`au_fait.motif`, "
                         "`au_fait.explication`) : à restituer, ne pas trancher")
        if any(r.au_fait and r.au_fait.reserves for r in listees):
            avert.append("réserves du NOTA sur un autre fait (« à l'exception de… ») dans "
                         "`au_fait.reserves` : non évaluées, à restituer")
        return articles, indet, avert

    @staticmethod
    def _avertissements_attaches(d: Decompte, listees: list[Redaction],
                                 idcc: Optional[str]) -> list[str]:
        """Articles en vigueur qui ne répondent à `idcc` que par un texte attaché."""
        n = d.par_rattachement.get("texte_attache", 0)
        if not idcc or not n:
            return []
        autres = sorted({r.idcc or "sans IDCC" for r in listees if r.rattachement})
        rubriques = sorted({r.rattachement.rubrique for r in listees
                            if r.rattachement and r.rattachement.rubrique})
        ti = sum(1 for r in listees if r.rattachement and not r.idcc)
        return [f"{n} article(s) en vigueur répondent à l'IDCC {idcc} par un texte attaché "
                f"(`rattachement.type` = texte_attache) : leur texte figure dans le conteneur de "
                f"l'IDCC {idcc}" + (f" (« {' », « '.join(rubriques)} »)" if rubriques else "")
                + ", mais la source range ces articles sous une autre convention"
                + (f" ({', '.join(autres)})" if autres else "")
                + " ; lien non daté par la source (liste actuelle du conteneur), territoire "
                  "à vérifier (`territoire`)"
                + (f" ; {ti} de ceux listés relèvent d'un accord hors convention, aussi compté "
                   "dans `hors_convention`" if ti else "")]

    def _hors_convention(self, at: date, idcc: str, contient: Optional[str],
                         expr: Optional[str]) -> HorsConvention:
        """Ce que `idcc` ne voit pas : accords sans IDCC, liés par brochure ou non
        situés (décision 0005, DATA-05). Listés à part, jamais mêlés aux articles."""
        accords = self.pit.outside_agreements(at, idcc, contains=contient, requete=expr)
        return HorsConvention(
            articles_en_vigueur=self.pit.outside_conventions(at, contains=contient,
                                                             requete=expr),
            accords_lies_par_brochure=None if accords is None else [
                AccordLie(node_id=x.node_id, titre=x.title, lien="brochure",
                          brochure=x.brochure, articles_en_vigueur=x.in_force)
                for x in accords.linked],
            accords_non_situes=None if accords is None else accords.unsituated,
            note=NOTE_HORS_CONVENTION if accords is not None
            else NOTE_HORS_CONVENTION_NON_CALCULE)

    @staticmethod
    def _avertissements_hors(hors: Optional[HorsConvention], idcc: Optional[str]) -> list[str]:
        if hors is None or not hors.accords_lies_par_brochure:
            return []
        n = len(hors.accords_lies_par_brochure)
        return [f"{n} accord(s) hors convention en vigueur à cette date partagent une "
                f"brochure du Journal officiel avec l'IDCC {idcc} "
                "(`hors_convention.accords_lies_par_brochure`) : à examiner, ni rattachés à "
                "la convention ni présumés applicables"]

    def non_determinables(self, at: date, **kw) -> ReponseNorme:
        """Même question que `norme_a_date`, réponse centrée sur ce que la base
        ne peut pas trancher : `articles` vide, `non_determinables` rempli."""
        rep = self.norme_a_date(at, **kw)
        return rep.model_copy(update={
            "articles": [],
            "decompte": rep.decompte.model_copy(update={"affiches": 0}),
        })

    def rechercher(
        self, requete: str, at: date, *, idcc: Optional[str] = None,
        code: Optional[str] = None, num: Optional[str] = None, champ: Optional[str] = None,
        opposable_branche: bool = False, inclut_extension_heritee: bool = False,
        limite: int = 20, texte: bool = False, fond: Optional[str] = "kali",
        textes_attaches: bool = True,
    ) -> ReponseRecherche:
        """Recherche plein texte **après** les filtres exacts, classée par BM25.

        `entonnoir` dit combien de rédactions répondent au texte seul, puis
        dans le fonds, sous l'IDCC (ou le code) et le numéro, puis à la date :
        ce qu'une recherche sans filtre aurait rendu en plus."""
        rep = self.norme_a_date(at, idcc=idcc, code=code, num=num,
                                opposable_branche=opposable_branche,
                                inclut_extension_heritee=inclut_extension_heritee,
                                limite=limite, texte=texte, requete=requete, champ=champ,
                                fond=fond, textes_attaches=textes_attaches)
        expr = rep.filtres.expression_fts
        fond, code = rep.filtres.fond, rep.filtres.code
        entonnoir = Entonnoir(
            texte_seul=self.pit.count_matching(requete=expr, fond=None),
            apres_fonds=self.pit.count_matching(requete=expr, fond=fond) if fond else None,
            apres_idcc_et_numero=(self.pit.count_matching(idcc=idcc, num=num, requete=expr,
                                                          fond=fond, code=code,
                                                          textes_attaches=textes_attaches)
                                  if (idcc or num or code) else None),
            en_vigueur_a_la_date=rep.decompte.en_vigueur,
            retenus=rep.decompte.retenus,
        )
        return ReponseRecherche(**rep.model_dump(), entonnoir=entonnoir)

    def _historique(self, groups: dict[str, list[Hit]],
                    shown: list[str]) -> tuple[DecompteHistorique, list[Ecart]]:
        hits = [h for hs in groups.values() for h in hs]
        if self.pit.read_anomalies and self.pit.has_interval_anomalies():
            # Lecture de l'étage 3, sur la chronique entière (ACCES-03).
            ecarts = [Ecart(type=e["type"], chronique=e["chronique"],
                            fin_precedente=e["fin_precedente"],
                            debut_suivante=e["debut_suivante"], redactions=e["redactions"],
                            fenetre=Intervalle(debut=e["fenetre"][0], fin=e["fenetre"][1]))
                      for e in self.pit.consigned_gaps(hits)]
        else:
            ecarts = [Ecart(type=k, chronique=c, fin_precedente=f, debut_suivante=d)
                      for k, c, f, d in PointInTime.gaps_of(groups)]
        debut_absent = sum(1 for h in hits if not h.valid_start)
        fin_absente = sum(1 for h in hits if h.valid_start and not h.valid_end
                          and h.state not in _IN_FORCE)
        return DecompteHistorique(
            redactions=len(hits), chroniques=len(groups), chroniques_affichees=len(shown),
            debut_absent=debut_absent, fin_absente_hors_vigueur=fin_absente,
            trous=sum(1 for e in ecarts if e.type == "trou"),
            chevauchements=sum(1 for e in ecarts if e.type == "chevauchement"),
            avec_anomalie=sum(1 for h in hits if h.anomalies),
            non_determinables=debut_absent + fin_absente,
        ), ecarts

    def historique_article(
        self, *, idcc: Optional[str] = None, num: Optional[str] = None,
        node_id: Optional[str] = None, code: Optional[str] = None,
        max_chroniques: Optional[int] = None, at: Optional[date] = None,
        fond: Optional[str] = "kali", textes_attaches: bool = True,
    ) -> ReponseHistorique:
        """Rédactions successives : d'une chronique (`node_id`), ou de toutes
        celles que la clé (IDCC, numéro) regroupe — ou (code, numéro), ou
        (fonds, numéro) pour un fonds sans IDCC (`fond='legi'`). Sous `idcc`,
        avec `textes_attaches`, les articles d'un texte attaché à la
        convention en sont (DATA-10)."""
        code = self._code(idcc, code)
        if code:
            fond = None
        avert: list[str] = self._avertissement_base()
        cle_idcc = bool(idcc and num and not node_id)
        if cle_idcc:
            avert += self._avertissement_rattachements(idcc, textes_attaches)
        if node_id:
            nid = self.pit.resolve_id(node_id)
            h = self.pit.article(nid) if nid else None
            _pas_un_accord(h)
            if h is None:
                groups: dict[str, list[Hit]] = {}
                avert.append(f"aucun nœud d'identifiant {node_id} dans la base")
                avert += self._supprimees(node_id)
            else:
                groups = {h.chronicle_id or h.node_id:
                          (self.pit.chronicle(h.node_id) if h.chronicle_id else [h])}
        elif num and (idcc or code or (fond and fond != "kali")):
            groups = self.pit.chronicles_under(idcc=idcc, num=num, fond=fond, code=code,
                                               textes_attaches=textes_attaches)
        else:
            raise ValueError("historique : `node_id`, ou `idcc` et `num` "
                             "(ou `num` et un code, ou un fonds sans IDCC)")
        shown = list(groups)[:max_chroniques] if max_chroniques else list(groups)
        decompte, ecarts = self._historique(groups, shown)
        for c in shown:
            avert += self._supprimees(chronique=c)
        if len(groups) > 1:
            avert.append(f"la clé (convention, numéro) regroupe {len(groups)} articles "
                         "différents : une chronologie construite sur cette clé serait fausse ; "
                         "choisir la chronique par son texte ou sa section (`chemin`)")
        if len(shown) < len(groups):
            avert.append(f"{len(groups) - len(shown)} chronique(s) non affichée(s)")
        if decompte.non_determinables:
            avert.append(f"{decompte.non_determinables} rédaction(s) à borne absente : la "
                         "vigueur y est indécidable à certaines dates, ne pas compléter")
        attachees = sum(1 for hs in groups.values() for h in hs if h.rattachement)
        if cle_idcc and attachees:
            avert.append(f"{attachees} rédaction(s) répondent à l'IDCC {idcc} par un texte "
                         "attaché (`rattachement`), sans désigner cette convention : lien non "
                         "daté par la source")
        rep = ReponseHistorique(
            base=self._base(), idcc=idcc, code=code, num=num, node_id=node_id,
            decompte=decompte,
            chroniques=[Chronique(chronique=c, redactions=[self._redaction(h, at=at)
                                                           for h in groups[c]])
                        for c in shown],
            ecarts=ecarts, avertissements=avert,
            textes_attaches=(bool(textes_attaches and self.pit.has_rattachements)
                             if cle_idcc else None),
        )
        return self._avec_application(rep, [r for c in rep.chroniques for r in c.redactions])

    def _avec_application(self, rep, redactions: list[Redaction]):
        """DATA-22 : l'avertissement « en vigueur, pas encore applicable » ajouté à une
        réponse déjà faite, et sa version ; la réponse telle quelle sans rédaction concernée."""
        app = self._avertissements_application(redactions)
        if not app:
            return rep
        return rep.model_copy(update={"avertissements": rep.avertissements + app,
                                      "version": VERSION_SORTIES_APPLICATION})

    def _supprimees(self, node_id: Optional[str] = None, *,
                    chronique: Optional[str] = None) -> list[str]:
        """Avertissements : rédactions que la source a supprimées (DATA-17,
        décision 0027), ce nœud ou des rédactions de sa chronique. La base ne
        les rend plus, à aucune date ; leur ligne est gardée (`suppressions`)."""
        out = []
        for s in self.pit.suppressions_de(node_id, chronique=chronique):
            out.append(
                f"{s['node_id']} supprimée par la source le {s['date']} (liste de suppression "
                f"{s['liste']}, ligne {s['ligne']}, archive {s['archive']}) : la base ne la rend "
                f"plus, à aucune date ; elle portait l'état {s['state']}, "
                f"[{s['valid_start'] or 'début absent'} → {s['valid_end'] or 'fin absente'}[")
        return out

    def lire_article(self, node_id: str, *, at: Optional[date] = None) -> ReponseArticle:
        """Une rédaction par son identifiant : texte, intervalle, champ
        d'application, provenance, anomalies, et sa chronique. Avec `at`, la
        qualification à cette date (vigueur, opposabilité)."""
        h = self.pit.article(node_id)
        _pas_un_accord(h)
        if h is None:
            vide = DecompteHistorique(redactions=0, chroniques=0, chroniques_affichees=0,
                                      debut_absent=0, fin_absente_hors_vigueur=0, trous=0,
                                      chevauchements=0, avec_anomalie=0, non_determinables=0)
            return ReponseArticle(base=self._base(), demande=node_id, trouve=False,
                                  article=None, chronique=[], decompte=vide,
                                  avertissements=[f"aucun nœud d'identifiant {node_id}"]
                                  + self._supprimees(node_id))
        chron = self.pit.chronicle(h.node_id) if h.chronicle_id else [h]
        groups = {h.chronicle_id or h.node_id: chron}
        decompte, _ = self._historique(groups, list(groups))
        article = self._redaction(h, at=at, texte=True).model_copy(update={
            "rattachements": [self._rattachement(d)
                              for d in self.pit.rattachements_de(h.node_id)]})
        avert = self._avertissement_base()
        if h.chronicle_id:
            avert += self._supprimees(chronique=h.chronicle_id)
        if any(not r.critere_application for r in article.rattachements):
            avert.append("rattachement par brochure : un regroupement éditorial du Journal "
                         "officiel, à examiner, jamais un critère d'application (décision 0005)")
        if article.provenance is None:
            avert.append("provenance absente ou illisible en base")
        if article.anomalies:
            avert.append("anomalies de la source consignées : à restituer telles quelles")
        if any(x.forme in _FORME.values() for x in article.anomalies):
            if self.pit.read_anomalies:
                avert.append("trou, chevauchement ou bornes inversées consignés (fenêtre dans "
                             "`anomalies`) : à toute date de la fenêtre, la base rend cette "
                             "rédaction non déterminable (`a_la_date.motif` avec une date)")
            else:
                avert.append("trou, chevauchement ou bornes inversées consignés (fenêtre dans "
                             "`anomalies`), non lus dans ce mode (`fenetres_consignees=False`) : "
                             "ne rien affirmer sur cette fenêtre")
        if article.a_la_date and article.a_la_date.motif:
            avert.append(f"au {article.a_la_date.date} : non déterminable — "
                         f"{article.a_la_date.explication}")
        rep = ReponseArticle(
            base=self._base(), demande=node_id, trouve=True, article=article,
            chronique=[self._redaction(x, at=at) for x in chron], decompte=decompte,
            avertissements=avert,
        )
        return self._avec_application(rep, [rep.article] + rep.chronique)

    # -- articulation des niveaux (DATA-11, ACCES-04) ---------------------------

    def _articulation(self) -> Articulation:
        """Le lecteur d'articulation sur le même `PointInTime`, créé une fois :
        l'index du code (1 à 5 s sur le fonds) et les régimes lus restent en
        mémoire d'une question à l'autre (serveur MCP)."""
        if self._art is None:
            self._art = Articulation(self.pit)
        return self._art

    def regime_articulation(self, at: date) -> ReponseRegime:
        """Les articles d'articulation (L. 2253-1 à 3, et l'ancien L. 132-23 que
        la source y relie) en vigueur à `at`, découpés en blocs de matières,
        chaque règle citée avec sa clause (décision 0015)."""
        regime = self._articulation().regime(at)
        if self.pit.store.has_acco():
            regime = _regime_acco(regime)
        return ReponseRegime(base=self._base(), regime=regime)

    def articulation(
        self, at: date, idcc: str, *, matiere: Optional[str] = None,
        article: Optional[str] = None, code: Optional[str] = None,
        limite: int = LIMITE_ARTICULATION,
        textes_attaches: bool = True,
        siret: Optional[str] = None, siren: Optional[str] = None,
    ) -> Chaine:
        """La chaîne datée loi → branche pour (date, IDCC, matière ou article de
        code) : le régime à la date, le bloc de la matière, les articles de loi
        en vigueur, les articles de la convention rattachés (méthode, niveau,
        territoire, lien à la convention), les clauses d'articulation et de
        primauté, les accords hors convention liés par brochure, le décompte de
        ce qui n'est pas déterminable, la portée. Restitue, ne tranche pas
        (décision 0015). Outil MCP `articulation_a_date`.

        `idcc` et un code se combinent ici, et seulement ici (DATA-11) : `code`
        désigne le code de `article` (Code du travail par défaut).
        `limite` coupe les listes, jamais le décompte. `textes_attaches` :
        comme `norme_a_date` (DATA-10).

        Niveau entreprise (ACCES-05, décision 0034), sur une base qui porte les
        accords d'entreprise (ACCO) : avec `siret` ou `siren`, `entreprise` liste
        les accords de l'employeur conclus à la date dont un thème déclaré se
        rapporte à la matière (`acco.THEMES_ARTICULATION`), un indice ; sans eux,
        le décompte le dit (`employeur_non_designe`). Sur une base sans ACCO, la
        chaîne est celle d'avant, et un employeur demandé est une erreur."""
        employeur = siret is not None or siren is not None
        if employeur:
            if siret is not None and siren is not None:
                raise ValueError("niveau entreprise : un SIRET ou un SIREN, pas les deux")
            acc = self._accords()            # base sans ACCO : ValueError, avant tout calcul
        c = self._articulation().chaine(at, idcc, matiere=matiere, article=article, code=code,
                                        limite=limite, textes_attaches=textes_attaches)
        avert = self._avertissement_base() + self._avertissement_rattachements(
            idcc, textes_attaches)
        maj: dict = {"base": self._base(), "avertissements": avert + c.avertissements}
        if not self.pit.store.has_acco():
            return c.model_copy(update=maj)
        maj["version"] = VERSION_ARTICULATION_ENTREPRISE
        maj["regime"] = _regime_acco(c.regime)
        maj["portee"] = c.portee.replace(_PORTEE_SANS_ACCO, _PORTEE_ACCO)
        if not employeur:
            maj["decompte"] = c.decompte.model_copy(
                update={"niveau_entreprise": "employeur_non_designe"})
            maj["avertissements"] = maj["avertissements"] + [AVERTISSEMENT_SANS_EMPLOYEUR]
            return c.model_copy(update=maj)
        n = niveau_entreprise(acc, at, [m.theme for m in c.matieres], idcc=idcc, siret=siret,
                              siren=siren, limite=limite)
        maj["decompte"] = c.decompte.model_copy(update={"niveau_entreprise": "employeur_designe"})
        maj["entreprise"] = n
        maj["avertissements"] = maj["avertissements"] + _avertissements_entreprise(n)
        return c.model_copy(update=maj)

    def mesure_articulation(self, dates: list[date], *, idcc: Optional[str] = None,
                            sans_idcc: bool = False) -> dict:
        """Les mesures du §2.8 de `docs/02` (couverture du rattachement), en
        lecture seule : environ une minute par date sur le fonds, `idcc` pour
        une convention d'abord. Pas d'outil MCP : trop lent pour une question."""
        return self._articulation().mesure(dates, idcc=idcc, sans_idcc=sans_idcc)

    # -- accords d'entreprise (ACCO, DATA-12, ACCES-05) ---------------------------

    def _accords(self) -> Accords:
        """Le lecteur des accords, sur le fichier de la base, créé une fois. Une
        base sans ACCO lève `ValueError` (erreur d'outil), retentée à chaque appel."""
        if self._acco is None:
            self._acco = Accords(self.pit.store.path)
        return self._acco

    def accords_entreprise(self, at: date, *, siret: Optional[str] = None,
                           siren: Optional[str] = None, theme: Optional[str] = None,
                           limite: int = LIMITE_ACCORDS_OUTIL) -> ReponseAccords:
        """Les accords d'entreprise d'un employeur (SIRET, ou SIREN pour tous ses
        établissements) conclus à `at` ou avant, sur leurs seules métadonnées :
        statut « conclu le…, effet le…, fin annoncée le… ; statut actuel non
        déterminable », situation dans la période annoncée, décompte,
        avertissements (décision 0031). Jamais « en vigueur ». Outil MCP
        `accords_entreprise` ; `juris.py accords --json`."""
        return self._accords().accords_employeur(at, siret=siret, siren=siren, theme=theme,
                                                 limite=limite)

    def etat_de_la_base(self) -> EtatBase:
        """Statistiques, index, et le décompte d'une question sans filtre en
        mode opposable à la date de la dernière archive (ce que la base sait
        trancher, et ce qu'elle ne sait pas, « aujourd'hui » pour la source)."""
        last = self.pit.last_archive()
        at = _date((last["stamp"] or "")[:10]) if last else None
        rep = self.norme_a_date(at, opposable_branche=True, limite=0) if at else None
        return EtatBase(base=self._base(), statistiques=self.pit.store.stats(),
                        index_plein_texte=fts.etat(self.pit.store),
                        decompte=rep.decompte if rep else None,
                        avertissements=rep.avertissements if rep else
                        ["aucune archive rejouée : pas de décompte à une date"])


def _date(s: str):
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def anomalie(raw: str) -> Anomalie:
    """Lit une anomalie consignée ; une forme inconnue reste brute."""
    forme, _, reste = raw.partition(":")
    if forme == "validite_inversee":
        d, _, f = reste.partition(">")
        return Anomalie(brut=raw, forme=forme, debut=_date(d), fin=_date(f))
    if forme in ("trou", "chevauchement"):
        fenetre, _, voisine = reste.partition(":")
        d, _, f = fenetre.partition("/")
        return Anomalie(brut=raw, forme=forme, debut=_date(d), fin=_date(f),
                        voisine=voisine or None)
    return Anomalie(brut=raw, forme=forme if reste else raw)


def _liste(raw) -> list[str]:
    """Colonne `path` (JSON) en liste ; illisible, telle quelle."""
    if isinstance(raw, list):
        return raw
    try:
        v = json.loads(raw) if raw else []
    except ValueError:
        return [raw]
    return v if isinstance(v, list) else [str(v)]
