"""Étage 2 — dater l'extension, c'est-à-dire dater l'opposabilité.

Constat mesuré sur le corpus (11 deltas KALI, 3 311 articles `VIGUEUR_ETEN`) :
**aucun article ne porte de date d'extension exploitable**. `DATE_DEB_EXT` et
`DATE_FIN_EXT` valent systématiquement la sentinelle `2999-01-01`. Autrement
dit, le fonds dit *qu'un* texte est étendu, jamais *depuis quand*.

Or c'est la date qui décide. Un accord de branche n'oblige, avant extension,
que les employeurs adhérents d'une organisation signataire ; l'arrêté
d'extension le rend opposable à toute la branche. Pour un litige portant sur
des faits de 2023 dans une entreprise non adhérente, « étendu » sans date ne
permet de répondre ni oui ni non.

L'information existe — mais en langue naturelle, dans `LIBELLE_EXTENSION` du
texte parent :

    « Etendu par arrêté du 4 février 2026 JORF 7 février 2026 »

C'est le partage de travail que le projet défend : le déterministe d'abord,
le modèle seulement sur le reste. Avant d'envisager un LLM ici, on mesure ce
qu'une grammaire explicite couvre (`coverage()`). Sur ce corpus elle couvre
la quasi-totalité des libellés, et appeler un modèle serait donc payer pour
dégrader un résultat exact.

Choix de modélisation à faire valider par un juriste, et signalé comme tel
dans les données (`extension_source`) : on retient la **date de publication
au JORF** comme début d'opposabilité. L'arrêté lui-même porte une date
antérieure, mais c'est la publication qui déclenche l'effet erga omnes.
"""
from __future__ import annotations

import re
import tarfile
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path
from typing import Iterator, Optional

from ...schemas.common import Validity
from ...schemas.norm import identite_arete

MOIS = {
    "janvier": 1, "janv": 1,
    "fevrier": 2, "février": 2, "fev": 2, "fév": 2,
    "mars": 3,
    "avril": 4, "avr": 4,
    "mai": 5,
    "juin": 6,
    "juillet": 7, "juil": 7,
    "aout": 8, "août": 8,
    "septembre": 9, "sept": 9,
    "octobre": 10, "oct": 10,
    "novembre": 11, "nov": 11,
    "decembre": 12, "décembre": 12, "dec": 12, "déc": 12,
}

_JOUR = r"(\d{1,2})\s*(?:er)?"
_MOIS = r"([A-Za-zéèûôàç]+)\.?"
_ANNEE = r"(\d{4})"
_DATE_LETTRES = rf"{_JOUR}\s+{_MOIS}\s+{_ANNEE}"
# Notation numérique, rare et ancienne : « 12/07/1993 », « 24/10/74 ».
_DATE_CHIFFRES = r"(\d{1,2})/(\d{1,2})/(\d{4}|\d{2})\b"
# Six groupes par date : trois en lettres, puis trois en chiffres.
_DATE = rf"(?:{_DATE_LETTRES}|{_DATE_CHIFFRES})"

# « arrêtés » : un libellé peut viser plusieurs arrêtés.
_ARRETE = r"arr[êe]t[ée]s?"
_ETENDU = rf"[ÉE]tendu(?:e|s|es)?\s+par\s+{_ARRETE}"
# Libellé réduit à l'arrêté, sans « Etendu par » : « Arrêté du… »,
# « arrêté d'extension du… ». Ancré en tête : ailleurs dans le libellé,
# « arrêté du » peut viser autre chose (« Extension abrogée par arrêté du… »).
_ARRETE_SEUL = rf"^{_ARRETE}(?:\s+d['’]extension)?"
# La publication s'écrit « JORF 7 février 2026 », mais aussi « JORF du… »,
# « JO du… » et, pour les arrêtés anciens, « JONC… » (numéro complémentaire
# du Journal officiel). La manquer ferait retomber l'opposabilité sur la date
# de l'arrêté, antérieure à la publication de 5 à 60 jours.
_JORF = rf"(?:.*?\bJO(?:RF|NC)?\s+(?:du\s+)?{_DATE})?"

RE_EXTENSION = re.compile(
    rf"(?:{_ETENDU}|{_ARRETE_SEUL})\s+du\s+{_DATE}{_JORF}",
    re.IGNORECASE | re.DOTALL,
)

RE_ELARGISSEMENT = re.compile(
    rf"[ÉE]largie?\s+par\s+{_ARRETE}\s+du\s+{_DATE}{_JORF}",
    re.IGNORECASE | re.DOTALL,
)

# Année sur deux chiffres : le régime de l'extension date de la loi du
# 24 juin 1936. « 74 » se lit 1974 ; « 24 » se lit 2024, non 1924, année
# où aucun arrêté d'extension ne pouvait exister.
_PIVOT_SIECLE = 36


def _annee(annee: str) -> int:
    y = int(annee)
    if len(annee) == 2:
        y += 1900 if y >= _PIVOT_SIECLE else 2000
    return y


def _mk_date(groupes: tuple) -> Optional[date]:
    """Date à partir des six groupes de `_DATE` (lettres, puis chiffres)."""
    jour, mois, annee, njour, nmois, nannee = groupes
    try:
        if jour:
            m = MOIS.get(mois.strip(".").lower())
            return date(int(annee), m, int(jour)) if m else None
        if njour:
            return date(_annee(nannee), int(nmois), int(njour))
    except ValueError:
        return None
    return None


class ExtensionFact:
    """Fait d'extension daté, avec sa provenance textuelle."""

    __slots__ = ("arrete_date", "jorf_date", "kind", "raw", "char_start", "char_end")

    def __init__(self, *, arrete_date, jorf_date, kind, raw, char_start, char_end):
        self.arrete_date = arrete_date
        self.jorf_date = jorf_date
        self.kind = kind                 # "extension" | "elargissement"
        self.raw = raw
        self.char_start = char_start
        self.char_end = char_end

    @property
    def opposable_from(self) -> Optional[date]:
        """Début d'opposabilité erga omnes retenu (publication au JORF)."""
        return self.jorf_date or self.arrete_date

    def __repr__(self) -> str:
        return (
            f"ExtensionFact({self.kind}, arrêté={self.arrete_date}, "
            f"JORF={self.jorf_date})"
        )


def parse_libelle(libelle: Optional[str]) -> list[ExtensionFact]:
    """Extrait les faits d'extension d'un `LIBELLE_EXTENSION`.

    Un libellé peut en contenir plusieurs (extension puis élargissement, ou
    extension partielle suivie d'une seconde). On les rend tous : écraser
    pour n'en garder qu'un reviendrait à choisir à la place du juriste.
    """
    if not libelle:
        return []
    text = " ".join(libelle.split())
    out: list[ExtensionFact] = []
    for rx, kind in ((RE_EXTENSION, "extension"), (RE_ELARGISSEMENT, "elargissement")):
        for m in rx.finditer(text):
            g = m.groups()
            arrete = _mk_date(g[0:6])
            jorf = _mk_date(g[6:12])
            if arrete is None:
                continue
            out.append(
                ExtensionFact(
                    arrete_date=arrete, jorf_date=jorf, kind=kind,
                    raw=m.group(0), char_start=m.start(), char_end=m.end(),
                )
            )
    return out


def coverage(libelles: list[str]) -> dict[str, object]:
    """Mesure ce que la grammaire couvre — avant d'envisager un modèle.

    Rend aussi les libellés non couverts : ce sont eux, et eux seuls, qui
    justifieraient une extraction par LLM. Sans cette mesure, on ne sait pas
    si on résout un problème ou si on en invente un.
    """
    total = len(libelles)
    with_arrete = with_jorf = 0
    misses: list[str] = []
    for lib in libelles:
        facts = parse_libelle(lib)
        if not facts:
            misses.append(lib)
            continue
        with_arrete += 1
        if any(f.jorf_date for f in facts):
            with_jorf += 1
    return {
        "libelles": total,
        "date_arrete_extraite": with_arrete,
        "date_jorf_extraite": with_jorf,
        "taux_arrete": round(100 * with_arrete / total, 1) if total else 0.0,
        "taux_jorf": round(100 * with_jorf / total, 1) if total else 0.0,
        "non_couverts": misses[:20],
    }


def libelles_archive(archive: Path | str, *, etat: str = "VIGUEUR_ETEN") -> list[str]:
    """Collecte les `LIBELLE_EXTENSION` d'une archive DILA, pour `coverage()`.

    Un élément par fichier `texte/version` dans l'état `etat`, chaîne vide
    quand le texte ne porte aucun libellé : le nombre de textes étendus sans
    libellé reste ainsi mesurable. Lecture en flux, sans extraction sur disque.

    Reproduit le §2.2 de `docs/02` sur l'instantané global :

        libs = libelles_archive(".../Freemium_kali_global_20261108-140000.tar.gz")
        coverage([l for l in libs if l])
    """
    out: list[str] = []
    with tarfile.open(archive, "r:gz") as tf:
        for member in tf:
            if not (member.isfile() and "/texte/version/" in member.name
                    and member.name.endswith(".xml")):
                continue
            fh = tf.extractfile(member)
            if fh is None:
                continue
            ver = ET.parse(fh).getroot().find("./META/META_SPEC/META_TEXTE_VERSION")
            if ver is None or (ver.findtext("ETAT") or "").strip() != etat:
                continue
            out.append((ver.findtext("LIBELLE_EXTENSION") or "").strip())
    return out


# ---------------------------------------------------------------------------
# Propagation texte → articles
# ---------------------------------------------------------------------------

#
# La date d'extension d'un article vient de son texte parent. Ce qui en
# garantit l'*existence* diffère, et la colonne `ext_source` le dit
# (décision 0004) :
#
#   'article'  l'état de l'article (`VIGUEUR_ETEN`) affirme l'extension ; la
#              date est celle du texte parent ;
#   'texte'    l'article n'en dit rien : rédaction historique, dont la source
#              ne garde que l'état final (ABROGE, REMPLACE…). L'extension et
#              sa date sont héritées du texte parent.
#
# Une extension héritée n'est pas une extension confirmée. Calibration là où
# la source tranche, sur les articles actuels : sous un texte à extension
# datée, 99,4 % sont `VIGUEUR_ETEN`, le reste non étendu (rendu par chaque
# build, clé `calibration`). La requête la présente comme une issue distincte.
#
# Un article que la source dit non étendu (`VIGUEUR_NON_ETEN`) n'hérite
# jamais. Un article d'état `VIGUEUR` (texte sans régime d'extension) hérite
# comme une rédaction historique ; aucun ne relève d'un texte daté sur KALI.
#
# Une rédaction créée par un avenant n'est opposable qu'à l'extension de
# l'avenant, souvent postérieure à celle du texte de base : la date retenue
# est alors la plus tardive des deux (DATA-07, plus bas). La colonne
# `ext_texte` nomme le texte dont l'extension la fournit.
#
# Un arrêté peut aussi exclure de l'extension une partie du texte qu'il
# étend. Le libellé du texte ne le dit jamais (`reserves()`, 0 libellé sur le
# fonds) : les exclusions sont des notes dans le corps des articles, et la
# source ne les reporte pas dans l'état de l'article. Elles touchent autant
# les extensions confirmées que les héritées (docs/02 §2.6).

RE_RESERVE = re.compile(
    r"[àa]\s+l['’]\s*exclusion|\bexclu|\bexcept|\bsauf\b|r[ée]serve",
    re.IGNORECASE,
)


def reserves(libelles: list[str]) -> dict[str, object]:
    """Combien de libellés d'extension mentionnent une exclusion ou une réserve.

    Mesure faite avant d'étendre la propagation aux rédactions historiques
    (DATA-01) : si le libellé du texte disait quels articles l'arrêté exclut,
    l'héritage devrait en tenir compte. Rend aussi les libellés concernés.
    """
    hits = [lib for lib in libelles if lib and RE_RESERVE.search(lib)]
    return {
        "libelles": sum(1 for lib in libelles if lib),
        "mentionnent_exclusion_ou_reserve": len(hits),
        "exemples": hits[:20],
    }

# Date du texte parent, pour chaque article : la plus ancienne extension datée
# de ses textes parents, et le texte qui la porte (colonne nue d'un `MIN`,
# prise par SQLite sur la ligne du minimum). `CROSS JOIN` impose l'ordre
# article → parents → texte, lu par clé primaire : laissé libre, SQLite met
# les 45 000 textes en boucle externe (index `kind`) et relit pour chacun les
# 308 000 articles — plus de dix minutes au lieu de trois secondes sur le
# fonds complet.
_PARENT_EXT_SQL = """
DROP TABLE IF EXISTS temp._ext_parent;
CREATE TEMP TABLE _ext_parent AS
SELECT a.node_id AS node_id, MIN(t.ext_start) AS ext_start, t.node_id AS texte
FROM nodes AS a CROSS JOIN json_each(a.parents) AS p CROSS JOIN nodes AS t
WHERE a.kind = 'article' AND t.node_id = p.value
  AND t.kind = 'texte' AND t.ext_start IS NOT NULL
GROUP BY a.node_id;
CREATE UNIQUE INDEX temp._ext_parent_id ON _ext_parent(node_id);
"""

# ---------------------------------------------------------------------------
# Texte créateur d'une rédaction (DATA-07)
# ---------------------------------------------------------------------------
#
# Quand un avenant modifie un article d'une convention, KALI range la
# nouvelle rédaction sous la convention, pas sous l'avenant. Elle n'est
# pourtant opposable à toute la branche qu'une fois l'avenant étendu : la
# date du texte parent, souvent bien antérieure, est trop précoce.
#
# Le créateur se lit dans les liens de la rédaction, conservés par l'étage 1
# avec leur type, leur sens, leur date et l'article lié : liens `MODIFIE` ou
# `CREE` de sens `cible`, vers un texte autre que le parent — les types que
# retient la règle R4 de la vérité ; `MODIFICATION`, que l'étage 1 range aussi
# en `modifie`, n'en est pas. Parmi eux, sont créateurs :
#
#   1. ceux dont l'article lié (`dst_element`, l'article de l'avenant) entre
#      en vigueur le même jour que la rédaction : l'avenant l'a produite,
#      même signé après elle (avenant rétroactif, 1 679 liens sur le fonds) ;
#   2. à défaut, ceux signés au plus tard au début de la rédaction, à la
#      signature la plus récente — la règle R4 de la vérité du banc.
#
# Plusieurs créateurs (avenants du même jour qui modifient la même
# rédaction) : chacun doit être étendu, la date retenue est la plus tardive.
#
# Une rédaction dont tous les liens `cible` sont signés après son début, sans
# article lié entré en vigueur avec elle, a été modifiée par un texte que la
# source ne fait pas commencer une nouvelle rédaction : le créateur n'est
# pas identifié (`lien_posterieur`).
#
# Décision de DATA-07, prise en autonomie, à valider par Reda : un créateur
# identifié mais **sans extension datée** (non étendu, étendu sans libellé,
# absent de la base) rend la date d'opposabilité inconnue — la rédaction est
# indéterminée, pas « non opposable ». Un article que la source dit étendu ne
# peut pas être déclaré non étendu sans contredire son état ; une rédaction
# historique ne dit plus si elle l'était.

_CANDIDATS_SQL = """
DROP TABLE IF EXISTS temp._cand;
CREATE TEMP TABLE _cand AS
SELECT a.node_id AS node_id, e.dst AS texte, e.signature AS signature,
       COALESCE(el.valid_start = a.valid_start, 0) AS meme_debut,
       COALESCE(e.signature <= a.valid_start, 0) AS signe_avant
FROM edges AS e CROSS JOIN nodes AS a LEFT JOIN nodes AS el ON el.node_id = e.dst_element
WHERE e.kind IN ('modifie', 'cree') AND e.typelien IN ('MODIFIE', 'CREE') AND e.sens = 'cible'
  AND e.dst LIKE 'kali\\_text:%' ESCAPE '\\'
  AND a.node_id = e.src AND a.kind = 'article'
  AND e.dst NOT IN (SELECT p.value FROM json_each(a.parents) AS p);
CREATE INDEX temp._cand_id ON _cand(node_id);

DROP TABLE IF EXISTS temp._createur;
CREATE TEMP TABLE _createur AS
SELECT node_id, texte, MAX(meme_debut) AS meme_debut FROM (
    SELECT c.*, MAX(meme_debut) OVER w AS un_meme_debut,
           MAX(CASE WHEN signe_avant THEN signature END) OVER w AS derniere_signature
    FROM _cand AS c WINDOW w AS (PARTITION BY node_id))
WHERE (un_meme_debut = 1 AND meme_debut = 1)
   OR (un_meme_debut = 0 AND signe_avant = 1 AND signature = derniere_signature)
GROUP BY node_id, texte;
CREATE INDEX temp._createur_id ON _createur(node_id);

-- Par rédaction : date des créateurs (inconnue si l'un n'est pas daté) et
-- texte qui la gouverne (le non daté d'abord, sinon le plus tardif).
DROP TABLE IF EXISTS temp._ext_createur;
CREATE TEMP TABLE _ext_createur AS
SELECT g.node_id AS node_id, COUNT(*) AS n, MAX(g.meme_debut) AS meme_debut,
       CASE WHEN SUM(g.ext_start IS NULL) = 0 THEN MAX(g.ext_start) END AS ext_start,
       (SELECT x.texte FROM _createur AS x LEFT JOIN nodes AS u ON u.node_id = x.texte
         WHERE x.node_id = g.node_id
         ORDER BY u.ext_start IS NOT NULL, u.ext_start DESC, x.texte LIMIT 1) AS texte
FROM (SELECT c.node_id, c.texte, c.meme_debut, t.ext_start
        FROM _createur AS c LEFT JOIN nodes AS t ON t.node_id = c.texte) AS g
GROUP BY g.node_id;
CREATE UNIQUE INDEX temp._ext_createur_id ON _ext_createur(node_id);

-- Rédactions dont aucun lien ne désigne le créateur : liens `cible`
-- seulement postérieurs, ou rédaction suivante d'une chronique sans lien.
-- « Suivante » : une rédaction de la base la précède strictement dans la
-- chronique ; deux rédactions du même jour (chevauchement de la source) ne
-- se suivent pas. Une rédaction qui entre en vigueur avec son texte parent en
-- vient : une convention qui en remplace une autre reprend les chroniques de
-- ses articles, et c'est elle qui les crée.
DROP TABLE IF EXISTS temp._sans_createur;
CREATE TEMP TABLE _sans_createur AS
SELECT DISTINCT node_id, 'lien_posterieur' AS cas FROM _cand
 WHERE node_id NOT IN (SELECT node_id FROM _createur)
UNION ALL
SELECT DISTINCT v.dst, 'redaction_suivante_sans_lien'
  FROM edges AS v CROSS JOIN nodes AS a CROSS JOIN nodes AS b
 WHERE v.kind = 'remplace_version' AND a.node_id = v.dst AND b.node_id = v.src
   AND b.valid_start < a.valid_start
   AND v.dst NOT IN (SELECT node_id FROM _cand)
   AND NOT EXISTS (SELECT 1 FROM json_each(a.parents) AS p CROSS JOIN nodes AS t
                    WHERE t.node_id = p.value AND t.kind = 'texte'
                      AND t.valid_start = a.valid_start);
CREATE INDEX temp._sans_createur_id ON _sans_createur(node_id);
"""

#: Rédaction dont le créateur n'est pas identifié (`_sans_createur`) :
#: `'parent'` garde la date du texte parent (état d'avant DATA-07) ;
#: `'indetermine'` la retire, et la requête la rend non déterminable.
#: Décision de DATA-07 prise en autonomie, à valider par Reda (docs/02 §2.6) ;
#: la changer ne demande qu'un `build` sans `--force` (l'étage 2 recalcule).
SANS_CREATEUR = "indetermine"

# Date d'opposabilité de chaque article et texte qui la fournit.
_EXT_SQL = """
CREATE TEMP TABLE _ext AS
SELECT a.node_id AS node_id,
  CASE WHEN a.extended = 0 THEN NULL
       WHEN c.node_id IS NOT NULL THEN MAX(c.ext_start, p.ext_start)
       WHEN s.node_id IS NOT NULL AND :indetermine THEN NULL
       ELSE p.ext_start END AS ext_start,
  CASE WHEN a.extended = 0 THEN NULL
       WHEN c.node_id IS NOT NULL THEN
            CASE WHEN c.ext_start IS NULL THEN c.texte
                 WHEN p.ext_start IS NULL THEN NULL
                 WHEN c.ext_start > p.ext_start THEN c.texte
                 ELSE p.texte END
       WHEN s.node_id IS NOT NULL AND :indetermine THEN NULL
       ELSE p.texte END AS ext_texte
FROM nodes AS a
LEFT JOIN _ext_parent AS p ON p.node_id = a.node_id
LEFT JOIN _ext_createur AS c ON c.node_id = a.node_id
LEFT JOIN (SELECT DISTINCT node_id FROM _sans_createur) AS s ON s.node_id = a.node_id
WHERE a.kind = 'article'
"""

# Recalcule les valeurs dérivées et n'écrit que ce qui change : rejouer sans
# changement amont ne modifie aucune ligne. Sont recalculés les articles déjà
# datés par cet étage (`ext_source` renseigné) et ceux sans date ; une date
# que l'article porterait lui-même (`DATE_DEB_EXT`, toujours la sentinelle sur
# KALI) n'est jamais écrasée. Un article réingéré par l'étage 1 perd sa date
# mais garde son `ext_source` : il est donc recalculé, ce qui rattrape aussi
# un changement d'état ou de date du texte parent ou du créateur.
_PROPAGATE_SQL = """
UPDATE nodes SET ext_start = c.ext_start, ext_source = c.ext_source, ext_texte = c.ext_texte
FROM (
    SELECT a.node_id AS node_id, x.ext_start AS ext_start,
           CASE WHEN x.ext_start IS NULL THEN NULL
                WHEN a.extended = 1 THEN 'article'
                ELSE 'texte' END AS ext_source,
           x.ext_texte AS ext_texte
    FROM nodes AS a JOIN _ext AS x ON x.node_id = a.node_id
    WHERE a.kind = 'article'
      AND (a.ext_source IS NOT NULL OR a.ext_start IS NULL)
) AS c
WHERE nodes.node_id = c.node_id
  AND (nodes.ext_start IS NOT c.ext_start OR nodes.ext_source IS NOT c.ext_source
       OR nodes.ext_texte IS NOT c.ext_texte)
"""

# Arêtes de lien d'une base construite avant DATA-07. Le type et le sens du
# lien entrent désormais dans l'identité de l'arête, et `CREE` n'est plus une
# citation : rejoué, l'étage 1 réécrit chaque lien sous un nouvel
# identifiant, et l'ancienne arête resterait à côté. Elle se reconnaît
# exactement : sans `typelien` (l'étage 1 actuel en écrit toujours un, vide si
# la source n'en donne pas), et doublée d'une arête nouvelle de même source,
# même cible et même validité. Sur une base non rejouée, rien n'est doublé et
# rien n'est retiré ; un lien disparu de la source garde son arête, comme
# avant.
_LINK_KINDS = "('cite', 'modifie', 'cree', 'abroge', 'etend', 'renvoi')"
#
# `+n.dst` écarte l'index sur `dst` : laissé libre, SQLite le préfère, et un
# texte de base est la cible de milliers d'arêtes — la requête ne finissait pas
# en dix minutes sur le fonds ; par l'index sur `src`, quelques secondes.
_PURGE_ANCIENNES_SQL = f"""
DELETE FROM edges WHERE typelien IS NULL AND kind IN {_LINK_KINDS} AND EXISTS (
    SELECT 1 FROM edges AS n
     WHERE n.src = edges.src AND +n.dst = edges.dst AND n.typelien IS NOT NULL
       AND n.valid_start IS edges.valid_start AND n.valid_end IS edges.valid_end)
"""


def purger_liens_reidentifies(db) -> int:
    """Retire les arêtes de lien écrites sous l'identité de DATA-07, une fois réécrites.

    DATA-03 fait entrer dans l'identité d'une arête de lien l'élément lié
    (l'article cité), ou à défaut de cible le libellé (`NormEdge.edge_id`) :
    un lien de la source, une arête. Rejoué, l'étage 1 réécrit ces liens sous
    un nouvel identifiant ; l'ancienne arête, qui portait le contenu du
    dernier lien lu, resterait à côté de sa réécriture.

    Elle se reconnaît exactement, sans heuristique : son identifiant n'est
    pas celui que l'identité actuelle calcule sur son propre contenu, et une
    arête de cet identifiant existe (sa réécriture, de contenu identique).
    Sur une base non rejouée, aucune réécriture n'existe et rien n'est
    retiré ; sur une base rejouée, le second passage ne trouve plus rien. Un
    lien vers un texte entier, sans élément, garde son identifiant : il n'est
    jamais lu ici. Les arêtes de LEGI n'ont pas de `typelien` : jamais lues
    non plus. Rend le nombre d'arêtes retirées.
    """
    filtre = ("FROM edges WHERE typelien IS NOT NULL "
              "AND (dst_element IS NOT NULL OR unresolved IS NOT NULL)")
    # Deux passages en flux plutôt qu'un `fetchall` : sur le fonds, un demi-
    # million d'arêtes ; seuls les identifiants restent en mémoire.
    ids = {r[0] for r in db.execute(f"SELECT edge_id {filtre}")}
    perimees = []
    for eid, src, dst, kind, vs, ve, typ, sens, elem, ref in db.execute(
        "SELECT edge_id, src, dst, kind, valid_start, valid_end, typelien, sens, dst_element, "
        f"unresolved {filtre}"
    ):
        actuel = identite_arete(src, dst, kind, Validity.libelle(vs, ve), typ, sens, elem, ref)
        if actuel != eid and actuel in ids:
            perimees.append((eid,))
    db.executemany("DELETE FROM edges WHERE edge_id = ?", perimees)
    return len(perimees)


def _createur_report(db, a_relire: int) -> dict[str, object]:
    """Couverture de l'identification du créateur, et ce qu'elle change.

    Lu sur les tables temporaires de la propagation en cours : la mesure est
    rendue par chaque `build`, comme la calibration de l'héritage.
    """
    q = db.execute
    one = lambda sql: q(sql).fetchone()[0]  # noqa: E731
    sans = dict(q("SELECT cas, COUNT(DISTINCT node_id) FROM _sans_createur GROUP BY cas").fetchall())
    # Effet sur les articles que la source ne dit pas non étendus et dont le
    # texte parent a une extension datée : date inchangée, reculée, retirée.
    effet = dict(q(
        "SELECT CASE WHEN x.ext_start IS p.ext_start THEN 'inchangee' "
        "            WHEN x.ext_start IS NULL THEN 'retiree' ELSE 'reculee' END, COUNT(*) "
        "FROM _ext AS x JOIN _ext_parent AS p ON p.node_id = x.node_id "
        "JOIN nodes AS a ON a.node_id = x.node_id "
        "WHERE a.extended IS NOT 0 AND a.ext_start IS x.ext_start GROUP BY 1"
    ).fetchall())
    return {
        "articles_aux_liens_a_relire": a_relire,
        "identification_active": not a_relire,
        "redactions_avec_lien_cible": one("SELECT COUNT(DISTINCT node_id) FROM _cand"),
        "createur_identifie": one("SELECT COUNT(*) FROM _ext_createur"),
        "dont_article_lie_meme_debut": one("SELECT COALESCE(SUM(meme_debut), 0) FROM _ext_createur"),
        "dont_plusieurs_createurs": one("SELECT COALESCE(SUM(n > 1), 0) FROM _ext_createur"),
        "createur_sans_extension_datee": one(
            "SELECT COUNT(*) FROM _ext_createur WHERE ext_start IS NULL"),
        "createur_etendu_apres_le_parent": one(
            "SELECT COUNT(*) FROM _ext_createur AS c JOIN _ext_parent AS p "
            "ON p.node_id = c.node_id WHERE c.ext_start > p.ext_start"),
        "sans_createur": {
            "lien_posterieur": sans.get("lien_posterieur", 0),
            "redaction_suivante_sans_lien": sans.get("redaction_suivante_sans_lien", 0),
            "regle": SANS_CREATEUR,
        },
        "date_du_parent": {k: effet.get(k, 0) for k in ("inchangee", "reculee", "retiree")},
    }


def _ensure_data07_cols(db) -> None:
    """Colonnes de DATA-07 sur une base antérieure : `nodes.ext_texte`, et les
    attributs de lien des arêtes (que l'étage 1 écrit d'ordinaire lui-même)."""
    for table, cols in (("nodes", ("ext_texte",)),
                        ("edges", ("typelien", "sens", "signature", "dst_element"))):
        have = {r[1] for r in db.execute(f"PRAGMA table_info({table})")}
        for col in cols:
            if col not in have:
                db.execute(f"ALTER TABLE {table} ADD COLUMN {col} TEXT")


def _ensure_ext_source(db) -> bool:
    """Ajoute `ext_source` à une base antérieure à la décision 0004.

    Jusque-là, seule cette propagation datait l'extension d'un article, et
    seulement sur les `VIGUEUR_ETEN` : ces dates sont donc dérivées, et
    confirmées par l'état de l'article. Rend vrai si la base a été migrée.
    """
    cols = {r[1] for r in db.execute("PRAGMA table_info(nodes)")}
    if "ext_source" in cols:
        return False
    db.execute("ALTER TABLE nodes ADD COLUMN ext_source TEXT")
    db.execute(
        "UPDATE nodes SET ext_source = 'article' WHERE kind = 'article' "
        "AND extended = 1 AND ext_start IS NOT NULL"
    )
    return True


def propagate_extension(store) -> dict[str, object]:
    """Redescend la date d'extension du texte vers ses articles.

    Un arrêté d'extension porte sur un texte entier (accord, avenant), pas
    article par article. La date est donc héritée — mais on l'inscrit
    explicitement sur chaque article plutôt que de la recalculer à la
    volée : une requête « point-in-time » doit rester une comparaison de
    colonnes indexées, sinon elle cesse d'être utilisable à l'échelle du
    fonds complet.

    Une rédaction créée par un avenant prend la plus tardive des extensions du
    texte parent et de l'avenant (DATA-07) ; `ext_texte` nomme le texte qui
    la fournit.

    Rend le décompte avant/après sur les articles étendus, la part des
    extensions héritées, la calibration de l'héritage sur les articles dont
    la source donne l'état, et la couverture de l'identification du créateur.
    """
    db = store.db
    q = db.execute
    migrated = _ensure_ext_source(db)
    _ensure_data07_cols(db)
    purged = q(_PURGE_ANCIENNES_SQL).rowcount
    reidentifiees = purger_liens_reidentifies(db)
    before = q(
        "SELECT COUNT(*) c FROM nodes WHERE kind='article' AND state='VIGUEUR_ETEN' "
        "AND ext_start IS NOT NULL"
    ).fetchone()[0]
    total = q(
        "SELECT COUNT(*) c FROM nodes WHERE kind='article' AND state='VIGUEUR_ETEN'"
    ).fetchone()[0]
    # Base dont l'étage 1 n'a pas été rejoué depuis DATA-07 : ses liens n'ont
    # ni type ni sens, le créateur ne peut pas être lu. On garde alors la date
    # du texte parent partout, comme avant, plutôt que de déclarer
    # indéterminée chaque rédaction faute d'avoir pu lire ses liens.
    # Seules les arêtes dont la source est un nœud KALI comptent : celles de
    # LEGI (DATA-08) n'ont pas de `typelien` par construction, et leur source
    # est souvent hors de la base (article d'un autre code, texte du JORF) ;
    # les compter coupait l'identification dès que LEGI entrait dans la base.
    a_relire = q(
        f"SELECT COUNT(DISTINCT o.src) FROM edges AS o WHERE o.typelien IS NULL "
        f"AND o.kind IN {_LINK_KINDS} AND NOT EXISTS (SELECT 1 FROM edges AS n "
        f"WHERE n.src = o.src AND n.typelien IS NOT NULL) "
        f"AND EXISTS (SELECT 1 FROM nodes AS s WHERE s.node_id = o.src "
        f"AND lower(s.fond) = 'kali')"
    ).fetchone()[0]
    db.commit()
    db.executescript(_PARENT_EXT_SQL)
    db.executescript(_CANDIDATS_SQL)
    if a_relire:
        q("DELETE FROM _cand")
        q("DELETE FROM _createur")
        q("DELETE FROM _ext_createur")
        q("DELETE FROM _sans_createur")
    q("DROP TABLE IF EXISTS temp._ext")
    q(_EXT_SQL, {"indetermine": int(SANS_CREATEUR == "indetermine")})
    q("CREATE UNIQUE INDEX temp._ext_id ON _ext(node_id)")
    changed = q(_PROPAGATE_SQL).rowcount
    db.commit()
    createur = _createur_report(db, a_relire)
    after = q(
        "SELECT COUNT(*) c FROM nodes WHERE kind='article' AND state='VIGUEUR_ETEN' "
        "AND ext_start IS NOT NULL"
    ).fetchone()[0]
    by_source = dict(q(
        "SELECT ext_source, COUNT(*) FROM nodes WHERE kind='article' "
        "AND ext_source IS NOT NULL GROUP BY ext_source"
    ).fetchall())
    # Ce que vaut l'héritage là où l'état de l'article permet de le vérifier.
    cal = dict(q(
        "SELECT a.state, COUNT(*) FROM nodes a JOIN _ext_parent e ON e.node_id = a.node_id "
        "WHERE a.state IN ('VIGUEUR_ETEN','VIGUEUR_NON_ETEN','VIGUEUR') GROUP BY a.state"
    ).fetchall())
    n_cal = sum(cal.values())
    for t in ("_ext", "_sans_createur", "_ext_createur", "_createur", "_cand", "_ext_parent"):
        q(f"DROP TABLE IF EXISTS temp.{t}")
    return {
        "articles_etendus": total,
        "dates_avant": before,
        "dates_apres": after,
        "sans_date_restants": total - after,
        "extension_confirmee_par_l_article": by_source.get("article", 0),
        "extension_heritee_du_texte": by_source.get("texte", 0),
        "lignes_modifiees": changed,
        "colonne_ext_source_ajoutee": migrated,
        "aretes_de_lien_anterieures_supprimees": purged,
        "aretes_de_lien_reidentifiees_supprimees": reidentifiees,
        "createur": createur,
        "calibration": {
            "articles_actuels_sous_texte_date": n_cal,
            "dont_vigueur_eten": cal.get("VIGUEUR_ETEN", 0),
            "accord_pct": round(100 * cal.get("VIGUEUR_ETEN", 0) / n_cal, 1) if n_cal else None,
        },
    }


def opposabilite_comparee(base_avant: Path | str, base_apres: Path | str,
                          at: str) -> dict[str, object]:
    """Recensement `pit` de deux bases à une date, et ce qu'en dit le créateur.

    Mesure de DATA-07 (docs/02 §2.6), en lecture seule. Les créateurs sont
    identifiés sur `base_apres`, qui doit porter le type et le sens des liens
    (étage 1 rejoué) ; la même identification juge les deux bases. Pour
    chaque issue de `pit` sous `--require-extension`, rend le nombre
    d'articles en vigueur à `at`, ceux dont un créateur est identifié, et
    ceux dont un créateur n'était pas encore étendu à la date (étendu après,
    ou sans extension datée) : listés `opposable` ou `extension_heritee`, ce
    sont des affirmations fausses.
    """
    import sqlite3

    from ...query.pit import _OPPOSABILITY, _VALIDITY   # mesure seulement

    db = sqlite3.connect(f"file:{base_apres}?mode=ro", uri=True)
    db.execute("ATTACH DATABASE ? AS avant", (f"file:{base_avant}?mode=ro",))
    # Noms non qualifiés : SQLite les résout dans `main`, la base « après ».
    db.executescript(_PARENT_EXT_SQL)
    db.executescript(_CANDIDATS_SQL)
    out: dict[str, object] = {"date": at}
    for nom, schema in (("avant", "avant"), ("apres", "main")):
        cols = {r[1] for r in db.execute(f"PRAGMA {schema}.table_info(nodes)")}
        opp = _OPPOSABILITY.format(src="ext_source" if "ext_source" in cols else "NULL")
        rows = db.execute(
            f"SELECT o, COUNT(*), COUNT(c.node_id), "
            f"       SUM(c.node_id IS NOT NULL AND (c.ext_start IS NULL OR c.ext_start > :at)) "
            f"FROM (SELECT node_id, ({opp}) AS o FROM {schema}.nodes "
            f"      WHERE kind = 'article' AND ({_VALIDITY}) = 'en_vigueur') AS n "
            f"LEFT JOIN _ext_createur AS c ON c.node_id = n.node_id GROUP BY o ORDER BY o",
            {"at": at}).fetchall()
        out[nom] = {o: {"articles": n, "createur_identifie": ci,
                        "createur_pas_encore_etendu": t or 0} for o, n, ci, t in rows}
    db.close()
    return out
