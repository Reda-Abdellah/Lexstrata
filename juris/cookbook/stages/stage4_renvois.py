"""Étage 4 — résoudre les renvois des conventions vers les codes en base.

Déterministe, sans LLM, mesuré avant d'en envisager un (CLAUDE.md). Un renvoi
est la citation, par une rédaction d'article KALI, d'un article d'un code
ingéré depuis LEGI : le Code du travail (`LEGITEXT000006072050`, DATA-03),
et depuis DATA-14 le Code de la sécurité sociale (`LEGITEXT000006073189`) et
le Code de l'action sociale et des familles (`LEGITEXT000006074069`). Les
règles sont les mêmes pour chaque code ; la grammaire des références écrites
nomme les trois (`CODES_NOMMES`).
La base les connaît par trois chemins, du plus sûr au moins sûr :

    lien      `LIEN` de la source (`typelien="CITATION"`) : le texte cité
              (`cidtexte`) et, presque toujours, la rédaction citée (`id`,
              un `LEGIARTI`) ; le libellé donne le numéro (« Code du travail
              - art. L212-1 (Ab) »). Gardés un par un par l'étage 1 depuis
              DATA-03 (l'élément lié entre dans l'identité de l'arête) ;
    libelle   lien sans cible dont le libellé cite le code en clair ;
    texte     référence écrite dans le corps de l'article (« articles
              L. 212-1, D. 212-16 et L. 212-7 du code du travail ») qu'aucun
              lien de la même rédaction ne désigne déjà. Lue par une
              grammaire, et seulement quand le code est nommé.

Chaque renvoi est résolu, dans l'ordre :

1. **par identifiant** : la rédaction citée est en base. Mesuré sur le fonds
   (§2.5 de `docs/02`) : c'est **toujours la première rédaction** de
   l'article (Légifrance lie en `categorieLien=cid`) ; l'identifiant désigne
   l'article, pas la rédaction en vigueur quand la convention le cite ;
2. **par numéro et date** : identifiant absent (rédaction que la DILA ne
   publie plus) ou renvoi sans identifiant. Le numéro, à la date de la
   rédaction qui renvoie (son début), désigne les rédactions en vigueur ; une
   seule chronique → résolu (`numero_date`). Aucune en vigueur à cette date
   mais une seule chronique porte ce numéro dans tout le code → article
   identifié sans rédaction datée (`numero`). Plusieurs chroniques → non
   résolu : un renvoi résolu à tort coûte plus qu'un renvoi non résolu motivé.
   Rejouée sur les liens résolus par identifiant, cette méthode retrouve la
   même chronique 64 477 fois sur 64 483, et jamais une autre.

Un lien que le texte de la même rédaction rattache, à chaque occurrence, à un
autre code nommé n'est pas résolu : le texte fait foi, et la contradiction de
la source est consignée dans `anomalies` (`renvoi_contredit:…`).

Puis, pour tout renvoi résolu :

* `chronique` : l'article du code (composante des liens de version, étage 3) ;
* `a_la_date` : la rédaction de cette chronique en vigueur au début de la
  rédaction qui renvoie. Elle peut différer de la rédaction citée : `ecart`
  dit pourquoi (citée postérieure, antérieure, article pas encore ou plus en
  vigueur à cette date) ;
* `ancien_code` et `concordance` : l'ancien Code du travail (avant le
  1er mai 2008) est publié dans le même texte ; les arêtes `concorde`,
  suivies transitivement (renumérotations d'avant 2008, recodification,
  renumérotations du nouveau code), donnent les chroniques qui reprennent
  l'article cité. À une date, celles qui ont une rédaction en vigueur sont
  ce que le renvoi vise alors (`cibles_a_la_date`).

La vigueur se lit comme `PointInTime` et `stage1_legi.redactions` : sur
l'intervalle, l'état ne servant qu'à interpréter une fin absente.

Le résultat va dans une table `renvois`, une ligne par renvoi, et non dans
`edges` : un renvoi résolu porte plusieurs faits (rédaction citée, rédaction à
la date, chronique, concordance, motif d'échec) qu'une arête ne tient pas, et
une arête sans `typelien` partant de KALI serait prise par l'étage 2 pour un
lien non relu (défaut d'intégration de DATA-07 et DATA-08). La provenance
d'un renvoi est celle de ses deux bouts : `src` (le fichier KALI qui porte le
lien ou le texte) et `redaction` (le fichier LEGI), plus `lien`, l'arête de
l'étage 1, et `debut`/`fin`, l'empan dans `nodes.text` pour une référence lue
dans le texte. L'étage est idempotent : il recalcule tout et n'écrit que ce
qui change.
"""
from __future__ import annotations

import bisect
import collections
import json
import re
from typing import Any, Iterable, NamedTuple, Optional

from ...schemas.common import content_hash

# ---------------------------------------------------------------------------
# Schéma
# ---------------------------------------------------------------------------

SCHEMA_RENVOIS = """
CREATE TABLE IF NOT EXISTS renvois (
    renvoi_id   TEXT PRIMARY KEY,
    src         TEXT NOT NULL,      -- rédaction KALI qui renvoie
    origine     TEXT NOT NULL,      -- 'lien' | 'libelle' | 'texte'
    lien        TEXT,               -- arête de l'étage 1 (origines 'lien' et 'libelle')
    code        TEXT NOT NULL,      -- texte LEGI cité (LEGITEXT…)
    cite        TEXT,               -- identifiant cité par la source, tel quel (LEGIARTI…, LEGISCTA…)
    num         TEXT,               -- numéro cité, normalisé (`normaliser_numero`)
    debut       INTEGER,            -- empan dans nodes.text de `src` (origine 'texte')
    fin         INTEGER,
    date_ref    TEXT,               -- début de la rédaction qui renvoie
    methode     TEXT,               -- 'identifiant' | 'numero_date' | 'numero' ; NULL : non résolu
    redaction   TEXT,               -- nœud LEGI désigné : rédaction citée, ou en vigueur à date_ref
    chronique   TEXT,               -- l'article du code : chronique de `redaction`
    a_la_date   TEXT,               -- rédaction de la chronique en vigueur à date_ref
    ecart       TEXT,               -- rédaction citée et rédaction à la date : même, ou pourquoi pas
    ancien_code INTEGER,            -- 1 : article de l'ancien code (avant le 1er mai 2008)
    concordance TEXT,               -- JSON : chroniques qui reprennent l'article (`concorde`,
                                    -- transitif) ; NULL si aucune, '[]' pour l'ancien code sans reprise
    cause       TEXT                -- motif de non-résolution, ou remarque sur la résolution
);
CREATE INDEX IF NOT EXISTS idx_renvois_src       ON renvois(src);
CREATE INDEX IF NOT EXISTS idx_renvois_chronique ON renvois(chronique);
CREATE INDEX IF NOT EXISTS idx_renvois_redaction ON renvois(redaction);
"""

_COLS = ("renvoi_id", "src", "origine", "lien", "code", "cite", "num", "debut", "fin",
         "date_ref", "methode", "redaction", "chronique", "a_la_date", "ecart",
         "ancien_code", "concordance", "cause")

#: Le Code du travail (DATA-08, `legi_code_travail_v1`, devenu `legi_social_v1`).
CODE_DU_TRAVAIL = "LEGITEXT000006072050"
#: Le Code de la sécurité sociale et le Code de l'action sociale et des
#: familles (DATA-14, `legi_social_v1`) : identifiants relevés sur les XML
#: (`texte/version`, `META_COMMUN/ID`).
CODE_SECURITE_SOCIALE = "LEGITEXT000006073189"
CODE_ACTION_SOCIALE = "LEGITEXT000006074069"

#: États dans lesquels une fin absente veut dire « toujours en vigueur ».
_EN_VIGUEUR = frozenset({"VIGUEUR", "VIGUEUR_ETEN", "VIGUEUR_NON_ETEN"})


def en_vigueur(state: Optional[str], debut: Optional[str], fin: Optional[str], at: str) -> bool:
    """Lecture de la vigueur de `PointInTime` (et de `stage1_legi._EN_VIGUEUR_SQL`).

    Dates ISO comparées comme chaînes. Un début absent rend la vigueur non
    déterminable : la rédaction n'est pas comptée en vigueur.
    """
    if debut is None or debut > at:
        return False
    if fin is not None:
        return fin > at
    return state in _EN_VIGUEUR


# ---------------------------------------------------------------------------
# Numéros d'article
# ---------------------------------------------------------------------------

_SUFFIXES = "bis|ter|quater|quinquies|sexies|septies|octies|nonies|decies"


def normaliser_numero(num: Optional[str]) -> Optional[str]:
    """Forme de comparaison d'un numéro d'article de code.

    `L. 1234-5`, `L1234-5` → `L1234-5` ; `R*3231-1` → `R3231-1` (l'astérisque
    de LEGI marque un décret en Conseil d'État, pas un autre article) ;
    `L7112-1 bis` → `L7112-1BIS`. Espaces, points et astérisques retirés,
    capitales.
    """
    if not num:
        return None
    s = re.sub(r"[\s.*]", "", num).upper()
    return s or None


#: Libellé d'un `LIEN` vers un article de code : « Code du travail - art.
#: L212-1 (Ab) ». Le suffixe entre parenthèses est l'état de la rédaction
#: citée selon la source (`Ab`, `V`, `M`, `T`…) ; il n'est pas lu pour
#: résoudre, seulement pour contrôler (`mesure()`).
RE_LIBELLE = re.compile(
    r"^(?P<code>.+?) - art\. (?P<num>.+?)(?: \((?P<etat>[A-Za-z]{1,4})\))?$"
)


def numero_du_libelle(label: Optional[str]) -> Optional[str]:
    """Numéro normalisé lu dans le libellé d'un lien, ou `None`."""
    m = RE_LIBELLE.match((label or "").strip())
    return normaliser_numero(m["num"]) if m else None


# ---------------------------------------------------------------------------
# Grammaire des références écrites
# ---------------------------------------------------------------------------
#
# Une référence au code dans un texte de convention s'écrit « l'article
# L. 1234-5 du code du travail », « articles L. 212-1, 2e alinéa, D. 212-16 et
# L. 212-7 du code du travail », « article L. 933-1 et suivants du même
# code », « code du travail, article L. 122-12 ». La grammaire repère les
# numéros (lettre L, R ou D, chiffres et tirets), les enchaîne quand seuls des
# mots de liaison les séparent, et rattache la chaîne au code nommé juste
# après (ou juste avant). Un numéro sans code nommé n'est pas attribué au Code
# du travail : d'autres codes numérotent aussi en L. 1234-5 (santé publique,
# collectivités territoriales, transports).

RE_NUMERO = re.compile(
    r"(?<![\w'’])(?P<lettre>[LRD])\s?\.?\s?\*?\s?(?P<corps>\d{1,4}(?:\s?-\s?\d+)+)"
    rf"(?:\s?-?\s?(?P<suffixe>{_SUFFIXES})\b)?"
)

# Ce qui peut séparer deux numéros d'une même énumération.
_ENTRE = re.compile(
    r"^(?:[\s,;()/]|et|ou|à|au|aux|ainsi\s+que|articles?|art\.|alinéas?|al\.|premier|1er"
    r"|dernier|\d+\s?(?:e|è|ème|er|°)?|[IVX]+|du|de|des|l['’]|suivants?|-)*$",
    re.IGNORECASE,
)
# Ce qui peut séparer le dernier numéro du nom du code. Le nom du code ne se
# rattache à la chaîne qu'introduit par une préposition (« … du code du
# travail ») ou abrégé (« L. 3121-22 C. trav. ») : dans « code du travail,
# article L. 3121-23 et code rural, article R. 713-14 », le code rural ne
# gouverne pas le numéro qui le précède.
_VERS_CODE = re.compile(
    r"^(?:[\s,;()/]|et\b|ou\b|suivants?|alinéas?|al\.|premier|1er|dernier|paragraphe\b"
    r"|nouveau\b|ancien\b|modifiée?s?\b|précitée?s?\b|susvisée?s?\b"
    r"|\d+(?:\s?(?:er|e|è|ème)\b|°)?|[IVX]+\b|§\s?\d+|-)*"
    r"\s*(?P<prep>du|de\s+l['’]\s*(?:ancien|actuel)|au|dans\s+le|des?|d['’])?\s*"
    r"(?:(?:nouveau|ancien|actuel)\s+)?",
    re.IGNORECASE,
)
# Le Code du travail, mais pas le code du travail maritime ni celui de
# Mayotte ou d'outre-mer, qui sont d'autres codes. « Code du travail
# applicable(s) aux salariés des départements du Bas-Rhin… » est bien le Code
# du travail (droit local, articles L. 1226-23 et suivants).
_PAS_CE_CODE = (r"(?!\s+(?:maritime|applicable\s+(?:à|a)\s+mayotte|de\s+(?:la\s+)?(?:nouvelle"
                r"|polyn|mayotte|saint)|d['’]outre))")
RE_CODE_TRAVAIL = re.compile(
    rf"(?:code\s+du\s+travail|c\.\s?(?:du\s+)?trav(?:ail)?\b\.?){_PAS_CE_CODE}", re.IGNORECASE)
RE_CODE_ABREGE = re.compile(r"c\.\s?(?:du\s+)?trav\b", re.IGNORECASE)
# « du même code », « dudit code » : le dernier code nommé. « du présent
# code » n'en est pas : il apparaît dans les citations d'un code (« l'article
# L. 2253-1 dispose : … du présent code »), dont le texte cité peut nommer un
# autre code entre-temps ; il reste non attribué.
RE_ANAPHORE = re.compile(
    r"(?:(?:du)?dit\s+code|même\s+code|code\s+(?:précité|susvisé|susmentionné|cité)"
    r"|ce\s+code|code\s*(?=[,.;)]))",
    re.IGNORECASE)
# Un autre code nommé : « code de la sécurité sociale », « code civil »,
# « code du travail maritime », abréviations courantes. « code » suivi d'une
# conjonction (« même code et… ») n'en est pas un. Après « code du », seuls
# les noms connus : « code du trayail », « code du du travail » (fautes de
# frappe relevées dans le fonds) ne sont pas un autre code, mais ne sont pas
# non plus attribués au Code du travail.
RE_AUTRE_CODE = re.compile(
    r"(?:code\s+(?:de\s+la\s+|de\s+l['’]\s*|des\s+|d['’]\s*|de\s+(?!travail\b))\w+"
    r"|code\s+du\s+(?:sport|tourisme|patrimoine|domaine|cinéma|service|commerce|travail\s+maritime"
    r"|travail\s+applicable\s+(?:à|a)\s+mayotte|travail\s+de\s+(?:la\s+)?(?:nouvelle|polyn|mayotte"
    r"|saint)|travail\s+d['’]outre)\b"
    r"|code\s+(?:civil|pénal|rural|minier|forestier|électoral|monétaire|général|local)\b"
    r"|\bc\.\s?(?!(?:du\s+)?trav)[a-zéèê]{3,}\b\.?"
    r"|\b(?:CSS|CGI|CSP|CASF|CCH|CPI|CGCT)\b)",
    re.IGNORECASE)
# Code nommé avant la chaîne : « code du travail, art. L. 122-12 », et la
# forme des libellés de liens sans cible, « Code du travail L951-1, L952-1 ».
_APRES_CODE = re.compile(
    r"^\s*[,:(–-]?\s*(?:(?:en\s+son\s+|dans\s+son\s+|à\s+son\s+|aux?\s+)?art(?:icle)?s?\.?\s*)?",
    re.IGNORECASE)

_ECART_MAX = 60

#: Les autres codes que la grammaire sait identifier : ceux que la base porte
#: depuis DATA-14. Un motif s'applique là où `RE_AUTRE_CODE` a reconnu un nom
#: de code (même début), et couvre le nom entier. Formes relevées dans les
#: textes des conventions (§2.5 de `docs/02`) : « code de la sécurité
#: sociale », « code de sécurité sociale », « C. séc. soc. », « CSS » ; « code
#: de l'action sociale et des familles », « code de l'action sociale »,
#: « CASF ». L'ancien « code de la famille et de l'aide sociale », que le
#: CASF a remplacé en 2000, est un autre texte : non identifié.
#: Mesuré sur les 308 197 rédactions KALI : 20 439 noms identifiés pour la
#: sécurité sociale, 696 pour l'action sociale ; restent non identifiés « code
#: de la famille et de l'aide sociale » (et ses variantes, 94), « code de
#: l'aide sociale et des familles » (2). Les fautes relevées (« sécrité
#: sociale », « sécurité soiale », « sécurité social ») sont lues : une
#: seule faisait passer un lien juste vers L. 912-1 pour contredit par le
#: texte. Les sigles ne valent qu'en capitales.
CODES_NOMMES: dict[str, re.Pattern] = {
    CODE_SECURITE_SOCIALE: re.compile(
        r"code\s+(?:de\s+)+(?:la\s+)?s[ée]c\w*rit[ée]\s+so\w*al\w*|c\.\s?s[ée]c\.\s?soc\b\.?"
        r"|(?-i:CSS)\b",
        re.IGNORECASE),
    CODE_ACTION_SOCIALE: re.compile(
        r"code\s+(?:de\s+l['’]\s*|d['’]\s*)action\s+sociale(?:\s+et\s+des\s+familles)?\b"
        r"|(?-i:CASF)\b",
        re.IGNORECASE),
}

#: Sigle d'un code écrit juste après un numéro, sans préposition : « (art.
#: L. 212-4-6 CT) », « (art. L. 241-3-1 CSS) », « l'article L. 242-1CSS ».
#: Relevés dans le fonds : 50 « CT », 28 « CSS », aucun « CASF » (DATA-14).
#: En capitales seulement ; « C. trav. » reste lu par `RE_CODE_ABREGE`.
RE_SIGLE = re.compile(r"(?P<s>CT|CSS|CASF)\b")
SIGLES = {"CT": CODE_DU_TRAVAIL, "CSS": CODE_SECURITE_SOCIALE, "CASF": CODE_ACTION_SOCIALE}


def code_nomme(texte: str, debut: int) -> Optional[tuple[str, int]]:
    """Le code dont le nom commence à `debut`, et la fin de ce nom ; `None` :
    nom de code que la grammaire n'identifie pas (code civil, code rural…)."""
    m = RE_CODE_TRAVAIL.match(texte, debut)
    if m:
        return CODE_DU_TRAVAIL, m.end()
    for code, rx in CODES_NOMMES.items():
        m = rx.match(texte, debut)
        if m:
            return code, m.end()
    return None


class Reference(NamedTuple):
    """Un numéro d'article lu dans un texte, et le code auquel il se rattache."""

    num: str            # normalisé
    debut: int          # empan du numéro dans le texte
    fin: int
    rattachement: str   # code_du_travail | anaphore | autre_code | anaphore_autre_code | non_precise
    plage: bool         # dans une énumération « L. x à L. y »
    #: Le code identifié (LEGITEXT), nommé ou par anaphore : le Code du
    #: travail pour `code_du_travail` et `anaphore`, un code de `CODES_NOMMES`
    #: pour `autre_code` et `anaphore_autre_code` ; `None` : aucun code nommé,
    #: ou un nom que la grammaire n'identifie pas (DATA-14).
    code: Optional[str] = None

    @property
    def nommee(self) -> bool:
        """Le code est nommé juste avant ou juste après la chaîne (pas par anaphore)."""
        return self.rattachement in ("code_du_travail", "autre_code")

    @property
    def anaphore(self) -> bool:
        return self.rattachement in ("anaphore", "anaphore_autre_code")


def references(texte: Optional[str]) -> list[Reference]:
    """Numéros d'articles de code cités dans `texte`, avec leur rattachement.

    `code_du_travail` : le code du travail est nommé juste après la chaîne de
    numéros, introduit par une préposition (« … du code du travail ») ou
    abrégé (« C. trav. »), ou juste avant (« code du travail, art. … »).
    `anaphore` : « du même code », « dudit code », et le dernier code nommé
    avant la chaîne est le code du travail ; `anaphore_autre_code` : c'en est
    un autre. `autre_code` : un autre code est nommé. `non_precise` : aucun
    code nommé, ou « du présent code » ; non attribué.

    Le rattachement se lit par rapport au Code du travail, comme avant
    DATA-14 ; `code` dit lequel (sécurité sociale, action sociale) quand la
    grammaire l'identifie.
    """
    if not texte:
        return []
    toks = list(RE_NUMERO.finditer(texte))
    if not toks:
        return []
    # Positions des codes nommés, pour l'anaphore, et le code identifié.
    codes = sorted(
        [(m.start(), "code_du_travail", CODE_DU_TRAVAIL) for m in RE_CODE_TRAVAIL.finditer(texte)]
        + [(m.start(), "autre_code", (code_nomme(texte, m.start()) or (None,))[0])
           for m in RE_AUTRE_CODE.finditer(texte)]
    )
    pos_codes = [p for p, _, _ in codes]
    # Chaînes de numéros séparés par des mots de liaison.
    chaines: list[list[re.Match]] = [[toks[0]]]
    for prev, cur in zip(toks, toks[1:]):
        gap = texte[prev.end():cur.start()]
        if len(gap) <= _ECART_MAX and _ENTRE.match(gap):
            chaines[-1].append(cur)
        else:
            chaines.append([cur])
    out: list[Reference] = []
    for ch in chaines:
        # Code nommé juste avant : « code du travail, article L. … »,
        # « code rural, article R. … », « code de la sécurité sociale,
        # article L. … » (le nom identifié se lit en entier, DATA-14).
        head = texte[max(0, ch[0].start() - 80):ch[0].start()]
        avant = code_avant = None
        for c in RE_CODE_TRAVAIL.finditer(head):
            if _APRES_CODE.fullmatch(head[c.end():]):
                avant, code_avant = "code_du_travail", CODE_DU_TRAVAIL
                break
        if avant is None:
            for c in RE_AUTRE_CODE.finditer(head):
                ident = code_nomme(head, c.start())
                if (_APRES_CODE.fullmatch(head[c.end():])
                        or (ident and _APRES_CODE.fullmatch(head[ident[1]:]))):
                    avant, code_avant = "autre_code", ident[0] if ident else None
                    break
        tail = texte[ch[-1].end():ch[-1].end() + 120]
        m = _VERS_CODE.match(tail)
        rest = None
        if m and m.end() <= _ECART_MAX:
            rest = tail[m.end():]
            gap = tail[:m.end()]
            if not m["prep"] and not RE_CODE_ABREGE.match(rest) and not RE_SIGLE.match(rest):
                rest = None
            elif avant and gap.count(")") > gap.count("("):
                # « du code du travail (art. L. 1131-1 et suivants) et du code
                # pénal » : la parenthèse ouverte après le code nommé se ferme
                # avant le code qui suit ; c'est le premier qui gouverne.
                rest = None
        sigle = RE_SIGLE.match(rest) if rest is not None else None
        ratt, code = "non_precise", None
        if rest is not None and RE_CODE_TRAVAIL.match(rest):
            ratt, code = "code_du_travail", CODE_DU_TRAVAIL
        elif sigle:
            code = SIGLES[sigle["s"]]
            ratt = "code_du_travail" if code == CODE_DU_TRAVAIL else "autre_code"
        elif rest is not None and RE_AUTRE_CODE.match(rest):
            ratt, code = "autre_code", (code_nomme(rest, 0) or (None,))[0]
        elif rest is not None and RE_ANAPHORE.match(rest):
            # « du même code » : le dernier code nommé avant la chaîne.
            i = bisect.bisect_left(pos_codes, ch[0].start()) - 1
            if i >= 0:
                ratt = "anaphore" if codes[i][1] == "code_du_travail" else "anaphore_autre_code"
                code = codes[i][2]
        elif avant:
            ratt, code = avant, code_avant
        plage = any(re.search(r"\bà\b|\bau\b", texte[a.end():b.start()])
                    for a, b in zip(ch, ch[1:]))
        for t in ch:
            num = normaliser_numero(t["lettre"] + t["corps"] + (t["suffixe"] or ""))
            out.append(Reference(num, t.start(), t.end(), ratt, plage, code))
    return out


# ---------------------------------------------------------------------------
# Index du code
# ---------------------------------------------------------------------------


class _Redaction(NamedTuple):
    node_id: str
    code: str
    num: Optional[str]
    chronique: str
    state: str
    debut: Optional[str]
    fin: Optional[str]
    ancien: bool


def _est_ancien(partie: Optional[str], code: Optional[str] = CODE_DU_TRAVAIL) -> bool:
    """Ancien Code du travail : subdivisions « … ancienne », et les Annexes closes en 2008.

    Lu sur le chemin (`path[1]`), pas sur le numéro : `L243-10-1`, trois
    chiffres, est rangé en 2018 dans la Partie législative nouvelle. Propre
    au Code du travail : les « Annexes » du code de la sécurité sociale (415
    rédactions, tableaux des maladies professionnelles…) sont en vigueur, et
    ce code n'a pas de partie « ancienne » (relevé sur les XML, DATA-14).
    """
    if code != CODE_DU_TRAVAIL:
        return False
    return bool(partie) and ("ancienne" in partie.lower() or partie.strip() == "Annexes")


class IndexCode:
    """Les articles des codes LEGI en base, indexés pour la résolution."""

    def __init__(self, db) -> None:
        self.codes = [r[0].split(":", 1)[1] for r in db.execute(
            "SELECT node_id FROM nodes WHERE fond = 'legi' AND kind = 'texte' ORDER BY node_id")]
        self.par_id: dict[str, _Redaction] = {}
        self.par_num: dict[tuple[str, str], list[_Redaction]] = collections.defaultdict(list)
        self.par_chronique: dict[str, list[_Redaction]] = collections.defaultdict(list)
        for nid, code, num, chron, state, vs, ve, partie in db.execute(
            "SELECT node_id, code, num, COALESCE(chronicle_id, node_id), state, valid_start, "
            "valid_end, json_extract(path, '$[1]') FROM nodes "
            "WHERE fond = 'legi' AND kind = 'article'"
        ):
            r = _Redaction(nid, code, normaliser_numero(num), chron, state, vs, ve,
                           _est_ancien(partie, code))
            self.par_id[nid] = r
            if r.num:
                self.par_num[(code, r.num)].append(r)
            self.par_chronique[chron].append(r)
        for v in self.par_chronique.values():
            v.sort(key=lambda r: (r.debut or "", r.node_id))
        self.sections = {r[0] for r in db.execute(
            "SELECT node_id FROM nodes WHERE fond = 'legi' AND kind = 'section'")}
        # Concordance : chronique → chroniques reprises (arêtes entre rédactions).
        succ: dict[str, set[str]] = collections.defaultdict(set)
        for a, b in db.execute("SELECT src, dst FROM edges WHERE kind = 'concorde'"):
            ra, rb = self.par_id.get(a), self.par_id.get(b)
            if ra and rb and ra.chronique != rb.chronique:
                succ[ra.chronique].add(rb.chronique)
        self._succ = succ
        self._conc: dict[str, list[str]] = {}

    def a_la_date(self, chronique: str, at: Optional[str]) -> list[_Redaction]:
        if at is None:
            return []
        return [r for r in self.par_chronique.get(chronique, ())
                if en_vigueur(r.state, r.debut, r.fin, at)]

    def concordance(self, chronique: str) -> list[str]:
        """Chroniques qui reprennent `chronique`, par les arêtes `concorde`.

        Transitif : renumérotations de l'ancien code avant 2008, recodification
        du 1er mai 2008, renumérotations du nouveau code ensuite (`L2439-1` →
        `L243-10-1`). Toutes les chroniques atteintes sont rendues, anciennes
        comme nouvelles : à une date, celles qui ont une rédaction en vigueur
        sont les articles qui reprennent l'article cité (`cibles_a_la_date`).
        """
        if chronique not in self._conc:
            vues, pile = {chronique}, [chronique]
            while pile:
                for d in self._succ.get(pile.pop(), ()):
                    if d not in vues:
                        vues.add(d)
                        pile.append(d)
            vues.discard(chronique)
            self._conc[chronique] = sorted(vues)
        return self._conc[chronique]

    def est_ancien(self, chronique: str) -> bool:
        return self.par_chronique[chronique][0].ancien


# ---------------------------------------------------------------------------
# Résolution
# ---------------------------------------------------------------------------


def _ecart(ix: IndexCode, cite: _Redaction, at: Optional[str],
           a_date: list[_Redaction]) -> str:
    """Pourquoi la rédaction citée n'est pas celle en vigueur à la date du renvoi."""
    if at is None:
        return "date_inconnue"
    if len(a_date) > 1:
        return "plusieurs_redactions_a_la_date"
    if a_date:
        if a_date[0].node_id == cite.node_id:
            return "meme_redaction"
        return "citee_posterieure" if (cite.debut or "") > at else "citee_anterieure"
    chron = ix.par_chronique[cite.chronique]
    if all((r.debut or "9999") > at for r in chron):
        return "article_pas_encore_en_vigueur"
    if all(r.fin is not None and r.fin <= at for r in chron if r.debut and r.debut <= at):
        return "article_plus_en_vigueur"
    return "aucune_redaction_a_la_date"


def resoudre(ix: IndexCode, code: str, cite: Optional[str], num: Optional[str],
             at: Optional[str]) -> dict[str, Any]:
    """Résout un renvoi : identifiant cité (brut), numéro normalisé, date du renvoi.

    Rend les colonnes `methode` … `cause` de la table `renvois`.
    """
    out: dict[str, Any] = dict(methode=None, redaction=None, chronique=None, a_la_date=None,
                               ecart=None, ancien_code=None, concordance=None, cause=None)
    note = None
    if cite and cite.startswith("LEGISCTA"):
        nid = f"legi_scta:{cite}"
        if nid in ix.sections:
            out.update(methode="identifiant", redaction=nid, ecart="subdivision")
        else:
            out["cause"] = "subdivision_absente"
        return out
    if cite and cite.startswith("LEGIARTI"):
        r = ix.par_id.get(f"legi_arti:{cite}")
        if r is not None and r.code == code:
            a_date = ix.a_la_date(r.chronique, at)
            out.update(methode="identifiant", redaction=r.node_id, chronique=r.chronique,
                       a_la_date=a_date[0].node_id if len(a_date) == 1 else None,
                       ecart=_ecart(ix, r, at, a_date))
            if num and r.num and num != r.num:
                out["cause"] = f"numero_du_libelle_different:{num}"
            return _concordance(ix, r, out)
        note = "identifiant_absent"
    elif cite and cite.startswith("LEGITEXT"):
        out["cause"] = "code_entier"
        return out
    if not num:
        # Lien vers le code entier (`id` = `cidtexte`, libellé « Code du
        # travail ») : il ne désigne aucun article.
        out["cause"] = note or ("code_entier" if cite is None else "sans_numero")
        return out
    candidats = ix.par_num.get((code, num), [])
    if not candidats:
        out["cause"] = "numero_absent_du_code" if not note else f"{note},numero_absent_du_code"
        return out
    if at is None:
        out["cause"] = "date_inconnue"
        return out
    en_v = [r for r in candidats if en_vigueur(r.state, r.debut, r.fin, at)]
    chrons = {r.chronique for r in en_v}
    if len(chrons) > 1:
        out["cause"] = "numero_ambigu_a_la_date"
        return out
    if len(chrons) == 1:
        r = en_v[0] if len(en_v) == 1 else None
        chron = chrons.pop()
        out.update(methode="numero_date", chronique=chron,
                   redaction=r.node_id if r else None,
                   a_la_date=r.node_id if r else None,
                   ecart="meme_redaction" if r else "plusieurs_redactions_a_la_date",
                   cause=note)
        return _concordance(ix, r or ix.par_chronique[chron][0], out)
    toutes = {r.chronique for r in candidats}
    if len(toutes) > 1:
        out["cause"] = "numero_ambigu_hors_vigueur"
        return out
    chron = toutes.pop()
    premiere = ix.par_chronique[chron][0]
    out.update(methode="numero", chronique=chron, cause=note,
               ecart=_ecart(ix, premiere, at, []))
    return _concordance(ix, premiere, out)


def _concordance(ix: IndexCode, r: _Redaction, out: dict[str, Any]) -> dict[str, Any]:
    """`ancien_code`, et `concordance` : vide (`NULL`) si rien ne reprend l'article,
    `[]` pour un article de l'ancien code que rien ne reprend (mesuré à part)."""
    out["ancien_code"] = int(r.ancien)
    suite = ix.concordance(r.chronique)
    if suite or r.ancien:
        out["concordance"] = json.dumps(suite)
    return out


def _renvoi_id(*parts: Any) -> str:
    return content_hash(list(parts))


def renvois_calcules(db, ix: Optional[IndexCode] = None) -> tuple[list[tuple], dict[str, Any]]:
    """Calcule toutes les lignes de `renvois` à partir de la base, sans l'écrire.

    Rend les lignes (dans l'ordre de `_COLS`) et des décomptes de lecture.

    Depuis DATA-14, tout code LEGI en base se résout de la même façon : les
    liens de la source qui le visent, les libellés et les références écrites
    que la grammaire lui rattache (`Reference.code`). Pour le Code du travail,
    les règles sont celles de DATA-03.
    """
    ix = ix or IndexCode(db)
    lus: collections.Counter[str] = collections.Counter()
    rows: list[tuple] = []
    if not ix.codes:
        return rows, {"codes": [], "lus": {}}
    #: Les codes en base. Une référence lue dans un texte ou un libellé n'est
    #: résolue que vers l'un d'eux, et seulement si la grammaire l'identifie.
    en_base = set(ix.codes)
    dates: dict[str, Optional[str]] = {}
    vus: dict[str, set[tuple[str, str]]] = collections.defaultdict(set)   # src → {(code, num)}

    def date_de(src: str) -> Optional[str]:
        if src not in dates:
            r = db.execute("SELECT valid_start FROM nodes WHERE node_id = ?", (src,)).fetchone()
            dates[src] = r[0] if r else None
        return dates[src]

    def ajoute(src, origine, lien, code, cite, num, debut, fin, at, res):
        rid = _renvoi_id(src, origine, lien, code, cite, num, debut)
        rows.append((rid, src, origine, lien, code, cite, num, debut, fin, at,
                     res["methode"], res["redaction"], res["chronique"], res["a_la_date"],
                     res["ecart"], res["ancien_code"], res["concordance"], res["cause"]))

    # 1. Le texte de chaque rédaction : numéros cités et leur rattachement.
    #    Sert aux références que rien d'autre ne désigne (4.) et au contrôle
    #    des liens (2.).
    texte_refs: dict[str, dict[str, list[Reference]]] = {}
    for src, at, texte in db.execute(
        "SELECT node_id, valid_start, text FROM nodes WHERE fond = 'kali' "
        "AND kind = 'article' AND text IS NOT NULL"
    ):
        refs = references(texte)
        if not refs:
            continue
        dates[src] = at
        par_num: dict[str, list[Reference]] = collections.defaultdict(list)
        for r in refs:
            lus[f"texte:{r.rattachement}"] += 1
            par_num[r.num].append(r)
        texte_refs[src] = par_num

    # 2. Liens de la source vers un code en base.
    cibles = {f"kali_unk:{c}": c for c in ix.codes}
    marks = ",".join("?" * len(cibles))
    for eid, src, dst, elem, label, typ in db.execute(
        f"SELECT e.edge_id, e.src, e.dst, e.dst_element, e.label, e.typelien FROM edges AS e "
        f"WHERE e.dst IN ({marks}) AND e.typelien IS NOT NULL AND e.src LIKE 'kali\\_%' ESCAPE '\\'",
        list(cibles),
    ):
        code = cibles[dst]
        cite = elem.split(":", 1)[1] if elem else None
        num = numero_du_libelle(label)
        if num is None and label:
            # Libellé en clair (« articles L. 6223-5 et suivants du code du
            # travail ») : le premier numéro rattaché à ce code par son nom.
            refs = [r for r in references(label) if r.nommee and r.code == code]
            num = refs[0].num if refs else None
        lus[f"lien:{typ or 'sans_type'}"] += 1
        at = date_de(src)
        res = resoudre(ix, code, cite, num, at)
        dans_texte = texte_refs.get(src, {}).get(num, [])
        if dans_texte and all(r.nommee and r.code != code for r in dans_texte):
            # Le texte rattache ce numéro, à chaque occurrence, à un autre code
            # nommé (« articles R. 351-3 … du code de la sécurité sociale ») et
            # le lien de la source à celui-ci : la source se contredit. Le
            # texte fait foi ; le lien n'est pas résolu, et la contradiction
            # est consignée.
            res = dict(res, methode=None, redaction=None, chronique=None, a_la_date=None,
                       ecart=None, ancien_code=None, concordance=None,
                       cause="contredit_par_le_texte")
        ajoute(src, "lien", eid, code, cite, num, None, None, at, res)
        if num:
            vus[src].add((code, num))

    # 3. Liens sans cible dont le libellé nomme un code en base (« Code du
    #    travail L951-1, L952-1 »). Seul le Code du travail était lu avant
    #    DATA-14 (`unresolved LIKE '%trav%'`) ; ses lignes ne changent pas.
    for eid, src, ref in db.execute(
        "SELECT edge_id, src, unresolved FROM edges WHERE kind = 'renvoi' "
        "AND unresolved IS NOT NULL AND src LIKE 'kali\\_%' ESCAPE '\\'"
    ):
        refs = [r for r in references(ref) if r.code in en_base and (r.nommee or r.anaphore)]
        if not refs:
            continue
        lus["libelle_lu"] += 1
        at = date_de(src)
        faits = set()
        for r in refs:
            lus[f"libelle:{r.rattachement}"] += 1
            if (r.code, r.num) in faits:
                continue
            faits.add((r.code, r.num))
            ajoute(src, "libelle", eid, r.code, None, r.num, r.debut, r.fin, at,
                   resoudre(ix, r.code, None, r.num, at))
            vus[src].add((r.code, r.num))

    # Numéros que la source lie, dans la même rédaction, à un code
    # (« Code de la sécurité sociale - art. L311-3 ») : une anaphore
    # (« dudit code ») qui les rattache à un autre code ne l'emporte pas.
    lie: dict[str, set[tuple[str, str]]] = collections.defaultdict(set)
    for src, dst, label in db.execute(
        "SELECT src, dst, label FROM edges WHERE dst LIKE 'kali\\_unk:LEGITEXT%' ESCAPE '\\' "
        "AND typelien IS NOT NULL AND src LIKE 'kali\\_%' ESCAPE '\\'"
    ):
        n = numero_du_libelle(label)
        if n:
            lie[src].add((dst.split(":", 1)[1], n))

    # 4. Références écrites dans le texte, que ni un lien ni un libellé
    #    de la même rédaction ne désigne : une ligne par (code, numéro), à sa
    #    première occurrence rattachée au code.
    for src, par_num in texte_refs.items():
        at = dates.get(src)
        for num, refs in par_num.items():
            for code in ix.codes:
                rattachees = [r for r in refs if r.code == code and (r.nommee or r.anaphore)]
                if not rattachees:
                    continue
                if (code, num) in vus.get(src, ()):
                    lus["texte:numero_deja_lie"] += 1
                    continue
                if (all(r.anaphore for r in rattachees)
                        and any(c != code and n == num for c, n in lie.get(src, ()))):
                    lus["texte:anaphore_contredite_par_un_lien"] += 1
                    continue
                r = rattachees[0]
                res = resoudre(ix, code, None, num, at)
                if res["methode"] and all(x.anaphore for x in rattachees):
                    res["cause"] = "anaphore"
                ajoute(src, "texte", None, code, None, num, r.debut, r.fin, at, res)
    return rows, {"codes": ix.codes, "lus": dict(sorted(lus.items()))}


def _ensure_table(db) -> None:
    db.executescript(SCHEMA_RENVOIS)


#: Anomalie dont l'étage 4 est le seul auteur : un lien de la source désigne
#: un article d'un code en base, et le texte de la même rédaction rattache ce
#: numéro, à chaque occurrence, à un autre code nommé.
#: `renvoi_contredit:<numéro>:<identifiant cité>`.
ANOMALIE_RENVOI = "renvoi_contredit"


def consigner_contradictions(db, rows: list[tuple]) -> dict[str, int]:
    """Inscrit dans `anomalies` les liens que le texte contredit, sans rien corriger.

    Même discipline que l'étage 3 : l'étage recalcule ses anomalies, retire
    celles que la source ne justifie plus, ne touche à aucune autre. Ordre
    stable entre les deux étages : celles de l'étage 1 à leur place, puis
    celles de l'étage 4, puis celles de l'étage 3 à leur place ; ainsi
    chacun des deux étages, rejoué, retrouve la liste qu'il écrirait et
    n'écrit rien.
    """
    from .stage3_chronicle import FORMES_ETAGE3

    def forme(x: str) -> str:
        return x.split(":", 1)[0]

    i_src, i_cite, i_num, i_cause = (_COLS.index(c) for c in ("src", "cite", "num", "cause"))
    attendues: dict[str, set[str]] = collections.defaultdict(set)
    for r in rows:
        if r[i_cause] == "contredit_par_le_texte":
            attendues[r[i_src]].add(f"{ANOMALIE_RENVOI}:{r[i_num]}:{r[i_cite] or ''}")
    actuelles = {
        n: json.loads(a) for n, a in db.execute(
            "SELECT node_id, anomalies FROM nodes WHERE anomalies LIKE ?",
            (f'%"{ANOMALIE_RENVOI}:%',))
    }
    for n in attendues:
        if n not in actuelles:
            a = db.execute("SELECT anomalies FROM nodes WHERE node_id = ?", (n,)).fetchone()
            actuelles[n] = json.loads(a[0]) if a and a[0] else []
    ecritures, ajoutees, retirees = [], 0, 0
    for n in sorted(actuelles):
        avant = actuelles[n]
        autres = [x for x in avant if forme(x) != ANOMALIE_RENVOI]
        apres = ([x for x in autres if forme(x) not in FORMES_ETAGE3]
                 + sorted(attendues.get(n, ()))
                 + [x for x in autres if forme(x) in FORMES_ETAGE3])
        if apres != avant:
            ajoutees += len(set(apres) - set(avant))
            retirees += len(set(avant) - set(apres))
            ecritures.append((json.dumps(apres, ensure_ascii=False) if apres else None, n))
    db.executemany("UPDATE nodes SET anomalies = ? WHERE node_id = ?", ecritures)
    return {"redactions_contredites": len(attendues), "anomalies_ajoutees": ajoutees,
            "anomalies_retirees": retirees, "lignes_anomalies_ecrites": len(ecritures)}


def resoudre_renvois(store) -> dict[str, object]:
    """Étage 4 : calcule les renvois et n'écrit que ce qui change.

    Rend les décomptes d'écriture et la résolution par origine, méthode,
    écart et cause.
    """
    db = store.db
    _ensure_table(db)
    rows, lecture = renvois_calcules(db)
    voulu = {r[0]: r for r in rows}
    actuel = {r[0]: tuple(r) for r in db.execute(f"SELECT {', '.join(_COLS)} FROM renvois")}
    nouveaux = [r for k, r in voulu.items() if k not in actuel]
    changes = [r for k, r in voulu.items() if k in actuel and actuel[k] != r]
    partis = [(k,) for k in actuel if k not in voulu]
    marks = ",".join("?" * len(_COLS))
    db.executemany(f"INSERT OR REPLACE INTO renvois({', '.join(_COLS)}) VALUES ({marks})",
                   nouveaux + changes)
    db.executemany("DELETE FROM renvois WHERE renvoi_id = ?", partis)
    anomalies = consigner_contradictions(db, rows)
    db.commit()
    return {
        "lignes_ajoutees": len(nouveaux),
        "lignes_modifiees": len(changes),
        "lignes_retirees": len(partis),
        "anomalies": anomalies,
        "lecture": lecture,
        "resolution": bilan(db),
        "resolution_par_code": bilan_par_code(db),
    }


# ---------------------------------------------------------------------------
# Mesures
# ---------------------------------------------------------------------------


def bilan(db) -> dict[str, Any]:
    """Résolution par origine : méthodes, écarts, causes. Lit la table `renvois`."""
    q = db.execute
    out: dict[str, Any] = {}
    for (origine,) in q("SELECT DISTINCT origine FROM renvois ORDER BY origine").fetchall():
        p = (origine,)
        n = q("SELECT COUNT(*) FROM renvois WHERE origine = ?", p).fetchone()[0]
        res = q("SELECT COUNT(*) FROM renvois WHERE origine = ? AND methode IS NOT NULL", p).fetchone()[0]
        out[origine] = {
            "renvois": n,
            "resolus": res,
            "resolus_pct": round(100 * res / n, 2) if n else None,
            "par_methode": dict(q("SELECT COALESCE(methode, 'non_resolu'), COUNT(*) FROM renvois "
                                  "WHERE origine = ? GROUP BY 1 ORDER BY 2 DESC", p).fetchall()),
            "ecart": dict(q("SELECT ecart, COUNT(*) FROM renvois WHERE origine = ? "
                            "AND ecart IS NOT NULL GROUP BY 1 ORDER BY 2 DESC", p).fetchall()),
            "causes": dict(q("SELECT cause, COUNT(*) FROM renvois WHERE origine = ? "
                             "AND cause IS NOT NULL GROUP BY 1 ORDER BY 2 DESC", p).fetchall()),
            "ancien_code": dict(zip(("resolus", "avec_concordance"), q(
                "SELECT COUNT(*), COALESCE(SUM(concordance <> '[]'), 0) FROM renvois "
                "WHERE origine = ? AND ancien_code = 1", p).fetchone())),
            "nouveau_code_renumerote": q(
                "SELECT COUNT(*) FROM renvois WHERE origine = ? AND ancien_code = 0 "
                "AND concordance IS NOT NULL", p).fetchone()[0],
            "articles_kali": q("SELECT COUNT(DISTINCT src) FROM renvois WHERE origine = ?",
                               p).fetchone()[0],
        }
    return out


def mesure(db) -> dict[str, Any]:
    """Les mesures du §2.5 de `docs/02`, en lecture seule, sur une base où l'étage 4 a tourné.

    1. `bilan` : résolution par origine, méthode, écart, cause ;
    2. ce que désigne l'identifiant cité : la rang de la rédaction citée dans
       sa chronique (la première, ou une autre) ;
    3. la résolution par numéro et date, rejouée sur les liens résolus par
       identifiant : même chronique, autre chronique, non résolu ;
    4. la grammaire contre les liens de la source, dans la même rédaction :
       comment elle rattache un numéro que la source lie au Code du travail,
       ou à un autre code ;
    5. l'ancien code : part reprise par concordance dans le nouveau, état final
       des articles que rien ne reprend (dont `TRANSFERE`).
    Quelques minutes sur le fonds complet.
    """
    ix = IndexCode(db)
    out: dict[str, Any] = {"bilan": bilan(db)}
    rows = db.execute(
        "SELECT origine, src, num, cite, date_ref, methode, redaction, chronique, ancien_code, "
        "concordance, code FROM renvois").fetchall()
    rang: collections.Counter[str] = collections.Counter()
    rejeu: collections.Counter[str] = collections.Counter()
    ancien: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    for origine, src, num, cite, at, methode, red, chron, anc, conc, code in rows:
        if origine == "lien" and methode == "identifiant" and chron:
            premiere = ix.par_chronique[chron][0].node_id
            rang["premiere_de_sa_chronique" if red == premiere else "autre"] += 1
            if num:
                alt = resoudre(ix, code, None, num, at)
                rejeu[("meme_chronique" if alt["chronique"] == chron else "autre_chronique")
                      if alt["methode"] else f"non_resolu:{alt['cause']}"] += 1
        if methode and chron and anc:
            suite = [c for c in json.loads(conc or "[]") if not ix.est_ancien(c)]
            if suite:
                ancien[origine]["repris_dans_le_nouveau_code"] += 1
            else:
                der = ix.par_chronique[chron][-1]
                quand = "fin_avant_2008" if (der.fin or "9999") < "2008-05-01" else "fin_2008_ou_apres"
                ancien[origine][f"sans_reprise:{der.state}:{quand}"] += 1
    out["identifiant_cite"] = dict(rang)
    out["numero_date_contre_identifiant"] = dict(rejeu.most_common())
    out["ancien_code"] = {o: dict(c.most_common()) for o, c in ancien.items()}
    out["grammaire_contre_liens"] = _grammaire_contre_liens(db)
    out["grammaire_par_code"] = _grammaire_par_code(db, ix.codes)
    out["par_code"] = bilan_par_code(db)
    out["couverture_liens"] = couverture_liens(db)
    return out


def _grammaire_contre_liens(db) -> dict[str, dict[str, int]]:
    """Rattachement, par la grammaire, des numéros que la source lie à un code.

    Pour chaque lien KALI vers un article de code (libellé « <Code> - art.
    <numéro> »), le même numéro dans le texte de la même rédaction : rattaché
    au Code du travail, à un autre code, à rien, ou absent du texte.
    """
    par_src: dict[str, list[tuple[str, str]]] = collections.defaultdict(list)
    for src, dst, label in db.execute(
        "SELECT src, dst, label FROM edges WHERE dst LIKE 'kali\\_unk:LEGITEXT%' ESCAPE '\\' "
        "AND typelien IS NOT NULL AND src LIKE 'kali\\_arti:%' ESCAPE '\\'"
    ):
        m = RE_LIBELLE.match(label or "")
        if m:
            code = "code_du_travail" if dst.endswith(CODE_DU_TRAVAIL) else "autre_code"
            par_src[src].append((code, normaliser_numero(m["num"])))
    out: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    for src, liens in par_src.items():
        t = db.execute("SELECT text FROM nodes WHERE node_id = ?", (src,)).fetchone()
        refs: dict[str, set[str]] = collections.defaultdict(set)
        for r in references(t[0] if t else None):
            refs[r.num].add(r.rattachement)
        for code, num in liens:
            g = refs.get(num, set())
            k = ("absent_du_texte" if not g
                 else "code_du_travail" if g & {"code_du_travail", "anaphore"}
                 else "autre_code" if g & {"autre_code", "anaphore_autre_code"}
                 else "non_precise")
            out[f"source:{code}"][k] += 1
    return {k: dict(v.most_common()) for k, v in out.items()}


def _grammaire_par_code(db, codes: Iterable[str]) -> dict[str, dict[str, int]]:
    """Pour les liens KALI vers chaque code en base, le code que la grammaire
    rattache au même numéro dans le texte de la même rédaction (DATA-14) :
    le même code, un autre code identifié, un code nommé non identifié,
    aucun code nommé, ou numéro absent du texte."""
    codes = list(codes)
    par_src: dict[str, list[tuple[str, str]]] = collections.defaultdict(list)
    for src, dst, label in db.execute(
        "SELECT src, dst, label FROM edges WHERE dst LIKE 'kali\\_unk:LEGITEXT%' ESCAPE '\\' "
        "AND typelien IS NOT NULL AND src LIKE 'kali\\_arti:%' ESCAPE '\\'"
    ):
        code = dst.split(":", 1)[1]
        m = RE_LIBELLE.match(label or "")
        if m and code in codes:
            par_src[src].append((code, normaliser_numero(m["num"])))
    out: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    for src, liens in par_src.items():
        t = db.execute("SELECT text FROM nodes WHERE node_id = ?", (src,)).fetchone()
        refs: dict[str, list[Reference]] = collections.defaultdict(list)
        for r in references(t[0] if t else None):
            refs[r.num].append(r)
        for code, num in liens:
            g = [r for r in refs.get(num, []) if r.nommee or r.anaphore]
            k = ("absent_du_texte" if num not in refs
                 else "meme_code" if any(r.code == code for r in g)
                 else "autre_code_identifie" if any(r.code for r in g)
                 else "code_nomme_non_identifie" if g
                 else "aucun_code_nomme")
            out[code][k] += 1
    return {k: dict(v.most_common()) for k, v in out.items()}


def bilan_par_code(db) -> dict[str, Any]:
    """Résolution par code cité et par origine, avec les causes des échecs (DATA-14).

    Lit la table `renvois`. `ensemble` : les trois origines réunies."""
    q = db.execute
    out: dict[str, Any] = {}
    for (code,) in q("SELECT DISTINCT code FROM renvois ORDER BY code").fetchall():
        par: dict[str, Any] = {}
        for origine in ("lien", "libelle", "texte", None):
            w, p = ("code = ?", (code,)) if origine is None else (
                "code = ? AND origine = ?", (code, origine))
            n, res = q(f"SELECT COUNT(*), COALESCE(SUM(methode IS NOT NULL), 0) FROM renvois "
                       f"WHERE {w}", p).fetchone()
            if not n:
                continue
            par[origine or "ensemble"] = {
                "renvois": n, "resolus": res,
                "resolus_pct": round(100 * res / n, 2),
                "par_methode": dict(q(f"SELECT COALESCE(methode, 'non_resolu'), COUNT(*) FROM "
                                      f"renvois WHERE {w} GROUP BY 1 ORDER BY 2 DESC", p).fetchall()),
                "causes_des_echecs": dict(q(
                    f"SELECT COALESCE(cause, 'sans_cause'), COUNT(*) FROM renvois WHERE {w} "
                    "AND methode IS NULL GROUP BY 1 ORDER BY 2 DESC", p).fetchall()),
                "articles_kali": q(f"SELECT COUNT(DISTINCT src) FROM renvois WHERE {w}",
                                   p).fetchone()[0],
                "articles_du_code_cites": q(
                    f"SELECT COUNT(DISTINCT chronique) FROM renvois WHERE {w} "
                    "AND chronique IS NOT NULL", p).fetchone()[0],
            }
        out[code] = par
    return out


def couverture_liens(db) -> dict[str, Any]:
    """Liens KALI vers un code (LEGITEXT), et ce que la base en porte (DATA-14).

    Compte les arêtes de lien de l'étage 1 KALI (`typelien` renseigné) dont
    la cible est un texte LEGI `…LEGITEXT…`, par code cité ; un code « en
    base » a son nœud `texte`. La part en base est la couverture des liens
    des conventions vers la loi codifiée (84,0 % avec le seul Code du
    travail, §1.5 de `docs/07`, mesuré là sur les XML). Les arêtes LEGI n'ont
    pas de `typelien` et ne sont pas comptées.
    """
    en_base = {r[0] for r in db.execute(
        "SELECT code FROM nodes WHERE fond = 'legi' AND kind = 'texte' AND code IS NOT NULL")}
    # Un texte LEGI cité est un code si un libellé de lien le nomme ainsi
    # (« Code de la sécurité sociale. - art. L912-1 », « Livre des procédures
    # fiscales ») : les autres sont des lois et décrets consolidés.
    par_code = {r[0]: (r[1], r[2], bool(r[3])) for r in db.execute(
        "SELECT substr(dst, 10), COUNT(*), COUNT(DISTINCT src), "
        "MAX(lower(label) LIKE 'code%' OR lower(label) LIKE 'livre des proc%') FROM edges "
        "WHERE dst LIKE 'kali\\_unk:LEGITEXT%' ESCAPE '\\' AND typelien IS NOT NULL "
        "AND src LIKE 'kali\\_%' ESCAPE '\\' GROUP BY 1 ORDER BY 2 DESC")}
    total = sum(n for n, _, _ in par_code.values())
    codes = {c: v for c, v in par_code.items() if v[2]}
    total_codes = sum(n for n, _, _ in codes.values())
    dans = sum(n for c, (n, _, _) in par_code.items() if c in en_base)
    articles = db.execute(
        "SELECT COUNT(DISTINCT src) FROM edges WHERE dst LIKE 'kali\\_unk:LEGITEXT%' ESCAPE '\\' "
        "AND typelien IS NOT NULL AND src LIKE 'kali\\_%' ESCAPE '\\'").fetchone()[0]
    return {
        "liens_vers_un_texte_legi": total, "textes_cites": len(par_code),
        "liens_vers_un_code": total_codes, "codes_cites": len(codes),
        "articles_kali": articles,
        "codes_en_base": sorted(en_base),
        "liens_vers_un_code_en_base": dans,
        "part_des_liens_vers_un_code_pct": round(100 * dans / total_codes, 2) if total_codes else None,
        "part_des_liens_vers_un_texte_legi_pct": round(100 * dans / total, 2) if total else None,
        "par_code": {c: {"liens": n, "articles_kali": a, "en_base": c in en_base,
                         "part_des_liens_vers_un_code_pct": round(100 * n / total_codes, 2)}
                     for c, (n, a, _) in list(codes.items())[:12]},
    }


# ---------------------------------------------------------------------------
# Lecture à une date : ce dont DATA-11 a besoin
# ---------------------------------------------------------------------------


def cibles_a_la_date(db, src: str, at: str) -> list[dict[str, Any]]:
    """Articles du code cités par la rédaction KALI `src`, lus à la date `at`.

    Pour chaque renvoi résolu : la rédaction de l'article cité en vigueur à
    `at` ; si l'article n'est pas en vigueur à `at` (ancien code après le
    1er mai 2008, article renuméroté), les rédactions en vigueur à `at` des
    articles qui le reprennent (`concorde`). Ne dit pas si `src` est
    elle-même en vigueur à `at` : c'est la requête `pit` qui le dit.
    """
    ix_rows = db.execute(
        "SELECT renvoi_id, origine, methode, num, redaction, chronique, ancien_code, concordance "
        "FROM renvois WHERE src = ? AND methode IS NOT NULL AND chronique IS NOT NULL", (src,)
    ).fetchall()
    out = []
    for rid, origine, methode, num, red, chron, ancien, conc in ix_rows:
        ici = _redactions_a(db, [chron], at)
        via = "chronique"
        if not ici and conc:
            ici = _redactions_a(db, json.loads(conc), at)
            via = "concordance"
        out.append({"renvoi": rid, "origine": origine, "methode": methode, "num": num,
                    "redaction_citee": red, "chronique": chron, "via": via,
                    "en_vigueur": ici})
    return out


def citants_a_la_date(db, chronique: str, at: str) -> list[dict[str, Any]]:
    """Rédactions KALI en vigueur à `at` qui citent l'article `chronique` du code.

    Directement, ou par concordance : un article du nouveau code est aussi
    cité par les rédactions qui citent l'ancien article qu'il reprend.
    """
    rows = db.execute(
        "SELECT r.src, r.renvoi_id, r.origine, 'direct' FROM renvois AS r "
        "WHERE r.chronique = ? AND r.methode IS NOT NULL "
        "UNION ALL "
        "SELECT r.src, r.renvoi_id, r.origine, 'concordance' FROM renvois AS r, "
        "json_each(r.concordance) AS c WHERE c.value = ? AND r.methode IS NOT NULL",
        (chronique, chronique),
    ).fetchall()
    out = []
    for src, rid, origine, via in rows:
        n = db.execute("SELECT state, valid_start, valid_end FROM nodes WHERE node_id = ?",
                       (src,)).fetchone()
        if n and en_vigueur(n[0], n[1], n[2], at):
            out.append({"src": src, "renvoi": rid, "origine": origine, "via": via})
    return out


def _redactions_a(db, chroniques: Iterable[str], at: str) -> list[str]:
    out = []
    for c in chroniques:
        for nid, state, vs, ve in db.execute(
            "SELECT node_id, state, valid_start, valid_end FROM nodes WHERE chronicle_id = ? "
            "AND fond = 'legi'", (c,)
        ):
            if en_vigueur(state, vs, ve, at):
                out.append(nid)
    return sorted(out)
