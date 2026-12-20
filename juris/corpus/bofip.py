"""Archive du BOFiP-Impôts : stocks mensuels et flux hebdomadaires, tels que publiés.

La DGFiP publie la doctrine fiscale en données ouvertes (jeu `bofip-impots`
de data.economie.gouv.fr, Licence Ouverte 2.0) sous deux formes, servies par
``bofip.impots.gouv.fr/opendata/`` :

* un **stock** ``bofip_stock_live_AAAAMMJJ.tgz``, « extrait une fois par
  mois » (≈ 117 Mo), qui contient tout le référentiel dans sa version en
  cours ;
* un **flux** ``bofip_flux_live_AAAAMMJJ_AAAAMMJJ.tgz``, « extrait toutes
  les semaines » (du jeudi au mercredi, de 3 Ko à 0,5 Mo), qui contient ce
  qui a été publié dans la semaine ;

chacun accompagné d'une empreinte MD5 (``/opendata/empreinte/<type>/<n>``).

Ni le stock ni le flux ne gardent le passé : une version remplacée disparaît
du jeu ouvert. Archiver ce qui est publié, à mesure, est donc la seule façon
d'avoir plus tard l'historique daté de la doctrine (art. L. 80 A du LPF :
l'interprétation opposable est celle « non rapportée à la date des
opérations »).

Ce que la mesure du 2026-12-07 a établi, et que ce module suit :

* les fichiers vivent dans des **emplacements tournants** : ``flux/<n>`` est
  la semaine ISO de la date de fin (1 à 53), ``stock/<n>`` le mois (1 à 12).
  Un emplacement est réécrit un an plus tard ; une même URL change donc de
  contenu, et l'URL n'identifie rien ;
* le catalogue Opendatasoft n'annonce que sept fichiers (le stock de
  décembre 2025 et les six derniers flux), alors que le serveur en garde une
  année : on **sonde les emplacements** en plus du catalogue ;
* l'identité d'une version publiée est donc le couple (nom de fichier,
  MD5 publié). Une version déjà archivée n'est jamais réécrite ; si le même
  nom revient avec un autre contenu, les deux sont gardées, datées.

Comme `dila.py`, ce module ne fait que lister et matérialiser : aucune
transformation. Il lit seulement les en-têtes tar d'une archive neuve, pour
compter ses documents et consigner, sans rien corriger, une archive vide,
illisible ou qui sort de l'arborescence documentée.

    python -m juris.corpus.bofip archiver [--dry-run] [--budget-go 2]
    python -m juris.corpus.bofip etat

Planification : ``infra/install-bofip-timer.sh`` (§8 de ``docs/03``).
"""
from __future__ import annotations

import argparse
import email.utils
import gzip
import hashlib
import http.client
import json
import logging
import os
import re
import shutil
import sys
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import BinaryIO, Callable, NamedTuple, Optional, Protocol

from .dila import DEFAULT_DATA_ROOT

SITE = "https://bofip.impots.gouv.fr/opendata"
CATALOGUE = (
    "https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/bofip-impots/records?limit=100"
)
DOCUMENTATION = (
    "https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/bofip-impots/"
    "attachments/bofip_documentation_pdf"
)
#: Nom local de la documentation (servie comme « BOFiP - Documentation.pdf »).
NOM_DOCUMENTATION = "bofip_documentation.pdf"
#: Branches de `BOFiP/documents/` : la documentation (2020) dit `Fichier`,
#: les archives de 2025-2026 portent `Attachment`.
BRANCHES = {"Contenu", "Attachment", "Fichier", "Image", "PlanClassement"}
#: Emplacements sondés : semaine ISO pour les flux, mois pour les stocks.
#: L'emplacement 0 est un alias (le dernier flux ; pour le stock, celui de
#: décembre 2025 au 2026-12-07) : il n'apporte rien de plus.
EMPLACEMENTS: dict[str, range] = {"flux": range(1, 54), "stock": range(1, 13)}

#: Budget par défaut sous `raw/bofip/`, en octets. Il ne coupe que les
#: stocks : les flux passent toujours (9 Mo par an).
BUDGET_DEFAUT = 2 * 10**9
#: Espace libre à garder sur le disque de l'archive, flux compris.
MARGE_DEFAUT = 5 * 10**9
#: Taille présumée d'un stock tant qu'aucun n'est archivé (le serveur ne
#: donne pas `Content-Length`) ; ensuite, le plus gros archivé (234 Mo).
STOCK_PRESUME = 250 * 10**6

#: Erreurs réseau d'une ressource : journalisées, la passe continue.
ERREURS_RESEAU = (OSError, http.client.HTTPException)

USER_AGENT = "juris-archive/1.0"

_NOM_RE = re.compile(r"^bofip_(?P<type>stock|flux)_live_(?P<d1>\d{8})(?:_(?P<d2>\d{8}))?\.tgz$")
_EMPREINTE_RE = re.compile(r"^\s*(?P<md5>[0-9a-f]{32})\s+\*?(?P<nom>[^\s/]+)\s*$")
_DISPOSITION_RE = re.compile(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)"?', re.IGNORECASE)
_ORDRE = {"flux": 0, "stock": 1, "documentation": 2}

log = logging.getLogger("juris.bofip")


# -- noms, empreintes, en-têtes ---------------------------------------------


def lire_nom(nom: str) -> Optional[tuple[str, Optional[date], date]]:
    """``(type, début, fin)`` d'un nom de fichier BOFiP, ou `None`.

    Un stock n'a qu'une date, celle de sa constitution : elle sert de fin,
    le début est `None`.
    """
    m = _NOM_RE.match(nom)
    if not m:
        return None
    d1 = datetime.strptime(m.group("d1"), "%Y%m%d").date()
    if m.group("type") == "stock":
        return "stock", None, d1
    if not m.group("d2"):
        return None
    return "flux", d1, datetime.strptime(m.group("d2"), "%Y%m%d").date()


def lire_empreinte(texte: str) -> Optional[tuple[str, str]]:
    """``(md5, nom)`` d'un fichier d'empreinte au format ``md5sum``.

    Un emplacement vide renvoie une page HTML : `None`.
    """
    m = _EMPREINTE_RE.match(texte)
    return (m.group("md5"), m.group("nom")) if m else None


def nom_disposition(entete: Optional[str]) -> Optional[str]:
    """Nom de fichier d'un en-tête ``Content-Disposition``."""
    if not entete:
        return None
    m = _DISPOSITION_RE.search(entete)
    return os.path.basename(urllib.parse.unquote(m.group(1).strip())) if m else None


def date_http(entete: Optional[str]) -> Optional[str]:
    """Date HTTP (``Last-Modified``) en ISO 8601 UTC, ou `None`."""
    if not entete:
        return None
    try:
        d = email.utils.parsedate_to_datetime(entete)
    except (TypeError, ValueError):
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc).isoformat()


# -- transport ----------------------------------------------------------------


class Reponse(NamedTuple):
    statut: int
    entetes: dict[str, str]  # noms en minuscules
    corps: bytes


class Transport(Protocol):
    """Ce dont l'archive a besoin du réseau ; les tests en donnent un faux."""

    def lire(self, url: str, *, methode: str = "GET") -> Reponse:
        """Petit document entier (catalogue, empreinte, en-têtes)."""

    def copier(self, url: str, sortie: BinaryIO) -> dict[str, str]:
        """Copie le corps en flux dans `sortie` ; lève si le statut n'est pas 200."""


class HttpUrllib:
    """Transport réel, en bibliothèque standard."""

    def __init__(self, *, timeout: int = 60, timeout_fichier: int = 900) -> None:
        self.timeout = timeout
        self.timeout_fichier = timeout_fichier

    @staticmethod
    def _requete(url: str, methode: str = "GET") -> urllib.request.Request:
        return urllib.request.Request(url, method=methode, headers={"User-Agent": USER_AGENT})

    def lire(self, url: str, *, methode: str = "GET") -> Reponse:
        try:
            with urllib.request.urlopen(self._requete(url, methode), timeout=self.timeout) as r:  # noqa: S310
                entetes = {k.lower(): v for k, v in r.headers.items()}
                corps = r.read()
                statut = r.status
        except urllib.error.HTTPError as e:
            return Reponse(e.code, {k.lower(): v for k, v in e.headers.items()}, b"")
        # Opendatasoft compresse ses réponses JSON même sans qu'on le demande.
        if entetes.get("content-encoding") == "gzip" and corps[:2] == b"\x1f\x8b":
            corps = gzip.decompress(corps)
        return Reponse(statut, entetes, corps)

    def copier(self, url: str, sortie: BinaryIO) -> dict[str, str]:
        with urllib.request.urlopen(self._requete(url), timeout=self.timeout_fichier) as r:  # noqa: S310
            entetes = {k.lower(): v for k, v in r.headers.items()}
            shutil.copyfileobj(r, sortie, length=1 << 20)
        return entetes


class _Empreintes:
    """Écrit un fichier en calculant MD5 et SHA-256 au passage."""

    def __init__(self, fh: BinaryIO) -> None:
        self.fh = fh
        self.md5 = hashlib.md5()  # noqa: S324 - contrôle d'intégrité publié par l'amont
        self.sha256 = hashlib.sha256()
        self.octets = 0

    def write(self, b: bytes) -> int:
        self.md5.update(b)
        self.sha256.update(b)
        self.octets += len(b)
        return self.fh.write(b)


# -- ce qui est publié ----------------------------------------------------------


@dataclass
class Publiee:
    """Une ressource telle que l'amont l'annonce, avant téléchargement."""

    type: str                           # "stock" | "flux" | "documentation"
    url: str
    nom: Optional[str] = None           # nom de fichier annoncé
    md5: Optional[str] = None           # empreinte MD5 publiée
    emplacement: Optional[str] = None   # "flux/49", "stock/11"
    contenu: Optional[str] = None       # description du catalogue
    empreinte_url: Optional[str] = None
    validateur: Optional[str] = None    # ETag ou Last-Modified, faute de MD5
    au_catalogue: bool = False

    def cle_tri(self) -> tuple:
        lu = lire_nom(self.nom or "")
        return (_ORDRE.get(self.type, 9), lu[2] if lu else date.max, self.nom or self.url)


@dataclass
class Bilan:
    """Ce qu'une passe a fait ; `code` est le statut de sortie."""

    publiees: int = 0
    deja: int = 0
    nouvelles: list[str] = field(default_factory=list)
    versions: list[str] = field(default_factory=list)   # nom connu, contenu neuf
    restaurees: list[str] = field(default_factory=list)
    inchangees: int = 0
    a_telecharger: list[str] = field(default_factory=list)  # passe à blanc
    hors_budget: list[str] = field(default_factory=list)
    erreurs: list[str] = field(default_factory=list)
    anomalies: list[str] = field(default_factory=list)
    octets: int = 0
    duree: float = 0.0

    @property
    def telechargees(self) -> int:
        return len(self.nouvelles) + len(self.versions) + len(self.restaurees) + self.inchangees

    @property
    def code(self) -> int:
        if self.erreurs:
            return 1
        if self.hors_budget:
            return 3
        return 0


def _sha256(chemin: Path) -> str:
    h = hashlib.sha256()
    with chemin.open("rb") as fh:
        while b := fh.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def _go(n: int) -> str:
    return f"{n / 1e9:.2f} Go" if n >= 10**8 else f"{n / 1e6:.1f} Mo"


# -- l'archive ----------------------------------------------------------------


class ArchiveBofip:
    """Archive locale, avec registre d'intégrité et journal.

    Le registre (`ledger.json`) est la seule source de vérité sur ce qui a
    été archivé ; il est indexé par chemin relatif, une entrée par version.
    Le journal (`journal.log`) dit, en clair, ce que chaque passe a fait.
    """

    def __init__(
        self,
        root: Path | str = DEFAULT_DATA_ROOT,
        *,
        http: Optional[Transport] = None,
        horloge: Optional[Callable[[], datetime]] = None,
        pause: float = 10.0,
    ) -> None:
        self.dir = Path(root) / "raw" / "bofip"
        self.http: Transport = http or HttpUrllib()
        self.maintenant = horloge or (lambda: datetime.now().astimezone())
        self.erreurs_listage: list[str] = []
        self.pause = pause  # avant de refaire une requête courte

    # -- registre et journal ----------------------------------------------

    @property
    def ledger_path(self) -> Path:
        return self.dir / "ledger.json"

    @property
    def journal_path(self) -> Path:
        return self.dir / "journal.log"

    def ledger(self) -> dict[str, dict]:
        if not self.ledger_path.exists():
            return {}
        return json.loads(self.ledger_path.read_text("utf-8"))

    def _ecrire_ledger(self, data: dict[str, dict]) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.ledger_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n", "utf-8")
        tmp.replace(self.ledger_path)

    def journal(self, message: str, *, niveau: int = logging.INFO) -> None:
        log.log(niveau, message)
        self.dir.mkdir(parents=True, exist_ok=True)
        horo = self.maintenant().isoformat(timespec="seconds")
        with self.journal_path.open("a", encoding="utf-8") as fh:
            fh.write(f"{horo}  {message}\n")

    # -- ce que l'amont publie ----------------------------------------------

    def _lire(self, url: str, *, methode: str = "GET") -> Reponse:
        """Requête courte, refaite une fois après une pause si l'amont répond
        autre chose que 200 ou 404 (limitation de débit, panne passagère)."""
        r = None
        for essai in (1, 2):
            try:
                r = self.http.lire(url, methode=methode)
            except ERREURS_RESEAU:
                if essai == 2:
                    raise
            else:
                if r.statut in (200, 404):
                    return r
            if essai == 1:
                time.sleep(self.pause)
        return r

    def lister(self) -> list[Publiee]:
        """Catalogue, puis sondage des emplacements, puis empreintes.

        Ne télécharge que des documents de quelques centaines d'octets.
        """
        self.erreurs_listage: list[str] = []
        vues: dict[str, Publiee] = {}
        try:
            r = self._lire(CATALOGUE)
            if r.statut != 200:
                raise OSError(f"statut {r.statut}")
            for rec in json.loads(r.corps)["results"]:
                url, typ = rec.get("telechargement"), rec.get("type")
                if not url or typ not in EMPLACEMENTS:
                    continue
                m = re.search(r"/opendata/((?:stock|flux)/\d+)$", url)
                vues[url] = Publiee(
                    type=typ,
                    url=url,
                    nom=rec.get("nom_du_fichier"),
                    emplacement=m.group(1) if m else None,
                    contenu=rec.get("contenu"),
                    empreinte_url=rec.get("empreinte"),
                    au_catalogue=True,
                )
        except (*ERREURS_RESEAU, ValueError, KeyError, TypeError) as e:
            self.journal(f"AVERTISSEMENT catalogue illisible ({e}) : sondage seul", niveau=logging.WARNING)

        for typ, plage in EMPLACEMENTS.items():
            for n in plage:
                url = f"{SITE}/{typ}/{n}"
                vues.setdefault(url, Publiee(type=typ, url=url, emplacement=f"{typ}/{n}"))

        sortie: list[Publiee] = []
        de_suite = 0  # échecs consécutifs : au troisième, l'amont est injoignable
        for p in vues.values():
            p.empreinte_url = p.empreinte_url or f"{SITE}/empreinte/{p.emplacement}"
            try:
                r = self._lire(p.empreinte_url)
                emp = lire_empreinte(r.corps.decode("utf-8", "replace")) if r.statut == 200 else None
                if emp:
                    p.md5, p.nom = emp  # le nom de l'empreinte prime sur un catalogue en retard
                else:
                    # Sans empreinte, l'emplacement dit lui-même s'il est occupé.
                    h = self._lire(p.url, methode="HEAD")
                    if h.statut == 404:  # emplacement vide : attendu
                        if p.au_catalogue:
                            self.journal(f"AVERTISSEMENT annoncé au catalogue mais absent : {p.url}",
                                         niveau=logging.WARNING)
                        continue
                    if h.statut != 200:
                        raise OSError(f"statut {r.statut} pour l'empreinte, {h.statut} pour le fichier")
                    p.nom = nom_disposition(h.entetes.get("content-disposition")) or p.nom
                    p.validateur = h.entetes.get("etag") or h.entetes.get("last-modified")
            except ERREURS_RESEAU as e:
                # Ni vide ni lisible : on ne sait pas ; c'est une erreur, pas un silence.
                self.erreurs_listage.append(f"{p.url} : {e}")
                self.journal(f"ERREUR listage {p.url} : {e}", niveau=logging.ERROR)
                de_suite += 1
                if de_suite == 3:
                    self.erreurs_listage.append("listage abandonné : trois échecs de suite")
                    self.journal("ERREUR trois échecs de suite : amont injoignable, passe abandonnée",
                                 niveau=logging.ERROR)
                    return []
                continue
            de_suite = 0
            sortie.append(p)

        try:
            h = self._lire(DOCUMENTATION, methode="HEAD")
            if h.statut != 200:
                raise OSError(f"statut {h.statut}")
        except ERREURS_RESEAU as e:
            self.erreurs_listage.append(f"{DOCUMENTATION} : {e}")
            self.journal(f"ERREUR listage {DOCUMENTATION} : {e}", niveau=logging.ERROR)
        else:
            sortie.append(Publiee(
                type="documentation",
                url=DOCUMENTATION,
                nom=NOM_DOCUMENTATION,
                validateur=h.entetes.get("etag") or h.entetes.get("last-modified"),
            ))

        # Un même fichier peut occuper deux emplacements (alias) : une seule fois.
        uniques: dict[tuple, Publiee] = {}
        for p in sortie:
            uniques.setdefault((p.nom, p.md5 or p.validateur or p.url), p)
        return sorted(uniques.values(), key=Publiee.cle_tri)

    # -- ce qui est déjà là -------------------------------------------------

    def deja(self, p: Publiee, led: Optional[dict[str, dict]] = None) -> Optional[str]:
        """Clé du registre de cette version publiée, si elle est archivée et présente."""
        led = self.ledger() if led is None else led
        for cle, e in led.items():
            if e["nom"] != p.nom:
                continue
            if (p.md5 and p.md5 in (e.get("md5_amont"), e.get("md5"))) or (
                p.validateur and p.validateur == e.get("validateur")
            ):
                return cle if (self.dir / cle).exists() else None
        return None

    # -- acquisition ----------------------------------------------------------

    def _chemin_version(self, typ: str, nom: str, horodatage: str, led: dict[str, dict]) -> str:
        """Chemin relatif d'une nouvelle version : le nom publié pour la première,
        le nom suivi de la date amont pour les suivantes."""
        cle = f"{typ}/{nom}"
        if cle not in led and not (self.dir / cle).exists():
            return cle
        base, ext = (nom[:-4], ".tgz") if nom.endswith(".tgz") else os.path.splitext(nom)
        stamp = re.sub(r"[^0-9T]", "", horodatage[:19]) + "Z"
        cle, k = f"{typ}/{base}.{stamp}{ext}", 2
        while cle in led or (self.dir / cle).exists():
            cle, k = f"{typ}/{base}.{stamp}-{k}{ext}", k + 1
        return cle

    def _inspecter(self, chemin: Path) -> tuple[dict, list[str]]:
        """Compte les membres d'une archive tar, sans rien extraire.

        Consigne, sans rien corriger : une archive vide ou illisible, et les
        fichiers hors de l'arborescence documentée (`BOFiP/documents/<branche>`,
        `BOFiP/infos`).
        """
        membres = documents = 0
        hors: dict[str, int] = {}
        try:
            with tarfile.open(chemin, "r:gz") as tf:
                while (m := tf.next()) is not None:
                    tf.members = []  # cf. dila.iter_members : pas d'accumulation
                    if not m.isfile():
                        continue
                    membres += 1
                    documents += m.name.endswith("/document.xml")
                    parties = m.name.split("/")
                    if m.name.startswith("/"):
                        branche = "/".join(parties[:3])  # chemin absolu, cf. stock de juillet 2026
                    elif parties[0] != "BOFiP" or len(parties) < 3 or parties[1] not in ("documents", "infos"):
                        branche = "/".join(parties[:2])
                    elif parties[1] == "documents" and parties[2] not in BRANCHES:
                        branche = "/".join(parties[:3])
                    else:
                        continue
                    hors[branche] = hors.get(branche, 0) + 1
        except (tarfile.TarError, OSError, EOFError) as e:
            return {"membres": membres, "documents": documents}, [f"archive illisible : {e}"]
        anomalies = [] if membres else ["archive vide : aucun fichier dans le tar"]
        anomalies += [
            f"arborescence hors documentation : {b} ({n} fichiers{', chemins absolus' if b[:1] == '/' else ''})"
            for b, n in sorted(hors.items())
        ]
        return {"membres": membres, "documents": documents}, anomalies

    def _telecharger(self, p: Publiee, bilan: Bilan, led: dict[str, dict]) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / p.type).mkdir(exist_ok=True)
        tmp = self.dir / p.type / f".{p.emplacement or p.type}.part".replace("/", "_")
        debut = time.monotonic()
        try:
            with tmp.open("wb") as fh:
                ecrit = _Empreintes(fh)
                entetes = self.http.copier(p.url, ecrit)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
        md5, sha = ecrit.md5.hexdigest(), ecrit.sha256.hexdigest()
        nom = p.nom if p.type == "documentation" else (
            nom_disposition(entetes.get("content-disposition")) or p.nom or p.url.rsplit("/", 1)[-1])
        modifie = date_http(entetes.get("last-modified"))
        anomalies: list[str] = []

        if p.nom and nom != p.nom:
            anomalies.append(f"nom servi « {nom} » différent du nom annoncé « {p.nom} »")
        md5_amont = p.md5
        if p.md5 and md5 != p.md5 and p.empreinte_url:
            # L'emplacement a pu tourner entre l'empreinte et le fichier : on relit.
            r = self._lire(p.empreinte_url)
            emp = lire_empreinte(r.corps.decode("utf-8", "replace")) if r.statut == 200 else None
            md5_amont = emp[0] if emp and emp[1] == nom else p.md5
        if md5_amont and md5 != md5_amont:
            anomalies.append(f"MD5 {md5} différent de l'empreinte publiée {md5_amont}")

        # Même contenu déjà archivé sous ce nom : rien de neuf, sauf fichier perdu.
        for cle, e in led.items():
            if e["nom"] == nom and e["sha256"] == sha:
                if (self.dir / cle).exists():
                    tmp.unlink()
                    bilan.inchangees += 1
                    return
                os.link(tmp, self.dir / cle)
                tmp.unlink()
                (self.dir / cle).chmod(0o444)
                bilan.restaurees.append(cle)
                self.journal(f"restauré {cle} (fichier local disparu, SHA-256 identique au registre)",
                             niveau=logging.WARNING)
                return

        version = 1 + sum(1 for e in led.values() if e["nom"] == nom)
        cle = f"{p.type}/{nom}"
        if cle not in led and (self.dir / cle).exists() and _sha256(self.dir / cle) == sha:
            # Passe interrompue entre le fichier et le registre : on adopte le
            # fichier, identique, sans le récrire.
            tmp.unlink()
            self.journal(f"adopté {cle} (présent hors registre, SHA-256 identique)", niveau=logging.WARNING)
        else:
            horo = modifie or self.maintenant().astimezone(timezone.utc).isoformat()
            cle = self._chemin_version(p.type, nom, horo, led)
            # `link` échoue si la cible existe : une archive n'est jamais réécrite.
            os.link(tmp, self.dir / cle)
            tmp.unlink()
        (self.dir / cle).chmod(0o444)

        lecture: dict = {}
        if nom.endswith(".tgz"):
            lecture, a = self._inspecter(self.dir / cle)
            anomalies += a
        lu = lire_nom(nom)
        led[cle] = {
            "nom": nom,
            "type": p.type,
            "version": version,
            "url": p.url,
            "emplacement": p.emplacement,
            "debut": lu[1].isoformat() if lu and lu[1] else None,
            "fin": lu[2].isoformat() if lu else None,
            "contenu": p.contenu,
            "au_catalogue": p.au_catalogue,
            "md5_amont": md5_amont,
            "md5": md5,
            "validateur": p.validateur,
            "sha256": sha,
            "bytes": ecrit.octets,
            "last_modified": modifie,
            "fetched_at": self.maintenant().isoformat(timespec="seconds"),
            **lecture,
            "anomalies": anomalies,
        }
        self._ecrire_ledger(led)
        bilan.octets += ecrit.octets
        (bilan.versions if version > 1 else bilan.nouvelles).append(cle)
        docs = f", {lecture['documents']} documents" if lecture else ""
        quoi = "nouvelle version" if version > 1 else "archivé"
        self.journal(
            f"{quoi} {cle} : {ecrit.octets} octets{docs}, sha256 {sha[:16]}…, "
            f"publié {modifie or '?'} ({time.monotonic() - debut:.1f} s)"
        )
        for a in anomalies:
            bilan.anomalies.append(f"{cle} : {a}")
            self.journal(f"ANOMALIE {cle} : {a}", niveau=logging.WARNING)

    def archiver(
        self,
        *,
        dry_run: bool = False,
        budget: Optional[int] = BUDGET_DEFAUT,
        marge: int = MARGE_DEFAUT,
    ) -> Bilan:
        """Une passe : liste ce qui est publié, télécharge ce qui manque. Idempotent.

        `budget` borne le volume de `raw/bofip/` pour les stocks ; les flux
        passent toujours. `marge` est l'espace libre à garder sur le disque,
        pour tout. Ce qui est sauté pour l'un ou l'autre est journalisé, et
        la passe rend 3 : un timer en échec se voit (`systemctl --user --failed`).
        """
        t0 = time.monotonic()
        bilan = Bilan()
        publiees = self.lister()
        bilan.publiees = len(publiees)
        bilan.erreurs += self.erreurs_listage
        led = self.ledger()
        volume = sum(e["bytes"] for e in led.values())
        manquantes = []
        for p in publiees:
            if self.deja(p, led):
                bilan.deja += 1
            else:
                manquantes.append(p)

        for p in manquantes:
            etiquette = f"{p.type} {p.nom or p.url}"
            if dry_run:
                bilan.a_telecharger.append(etiquette)
                continue
            stocks = [e["bytes"] for e in led.values() if e["type"] == "stock"]
            presume = max(stocks, default=STOCK_PRESUME) if p.type == "stock" else 10**6
            existant = self.dir
            while not existant.exists():
                existant = existant.parent
            libre = shutil.disk_usage(existant).free
            if libre - presume < marge:
                bilan.hors_budget.append(etiquette)
                self.journal(f"DISQUE {etiquette} sauté : {_go(libre)} libres, marge {_go(marge)}",
                             niveau=logging.WARNING)
                continue
            if p.type != "flux" and budget is not None and volume + presume > budget:
                bilan.hors_budget.append(etiquette)
                self.journal(f"BUDGET {etiquette} sauté : archive {_go(volume)}, budget {_go(budget)}",
                             niveau=logging.WARNING)
                continue
            try:
                self._telecharger(p, bilan, led)
            except ERREURS_RESEAU as e:
                bilan.erreurs.append(f"{etiquette} : {e}")
                self.journal(f"ERREUR {etiquette} : {e}", niveau=logging.ERROR)
                continue
            volume = sum(e["bytes"] for e in led.values())

        bilan.duree = time.monotonic() - t0
        if dry_run:
            self.journal(f"passe à blanc : {bilan.publiees} publiées, {bilan.deja} déjà archivées, "
                         f"{len(bilan.a_telecharger)} à télécharger ({bilan.duree:.0f} s)")
        else:
            parts = ", ".join(f"{sum(p.type == t for p in publiees)} {t}" + ("s" if t == "stock" else "")
                              for t in _ORDRE)
            self.journal(
                f"passe : {bilan.publiees} publiées ({parts}), {bilan.deja} déjà archivées, "
                f"{bilan.telechargees} téléchargées ({len(bilan.nouvelles)} nouvelles, "
                f"{len(bilan.versions)} nouvelles versions, {len(bilan.restaurees)} restaurées, "
                f"{bilan.inchangees} inchangées), {_go(bilan.octets)} ; "
                f"{len(bilan.anomalies)} anomalies, {len(bilan.hors_budget)} sautées, "
                f"{len(bilan.erreurs)} erreurs ; archive {_go(volume)} ({bilan.duree:.0f} s)"
            )
        return bilan

    # -- lecture du registre ------------------------------------------------

    def couverture(self) -> dict:
        """Ce que l'archive couvre : stocks datés, flux, et semaines sans flux.

        Deux flux se suivent quand le second commence le lendemain de la fin
        du premier ; sinon, la ou les semaines entre les deux manquent.
        """
        led = self.ledger()
        flux = sorted({(e["debut"], e["fin"]) for e in led.values() if e["type"] == "flux" and e["debut"]})
        stocks = sorted({e["fin"] for e in led.values() if e["type"] == "stock" and e["fin"]})
        lacunes = []
        for (_, f1), (d2, _) in zip(flux, flux[1:]):
            attendu = date.fromisoformat(f1) + timedelta(days=1)
            if date.fromisoformat(d2) > attendu:
                lacunes.append((attendu.isoformat(), (date.fromisoformat(d2) - timedelta(days=1)).isoformat()))
        return {
            "ressources": len(led),
            "octets": sum(e["bytes"] for e in led.values()),
            "stocks": stocks,
            "flux": len(flux),
            "premier_flux": flux[0][0] if flux else None,
            "dernier_flux": flux[-1][1] if flux else None,
            "lacunes": lacunes,
            "versions_multiples": sorted({e["nom"] for e in led.values() if e["version"] > 1}),
            "anomalies": {k: e["anomalies"] for k, e in sorted(led.items()) if e.get("anomalies")},
        }


# -- ligne de commande --------------------------------------------------------


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m juris.corpus.bofip", description=__doc__.split("\n")[0])
    ap.add_argument("--root", default=str(DEFAULT_DATA_ROOT), help="JURIS_DATA_ROOT")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("archiver", help="télécharge ce qui est publié et manque (idempotent)")
    a.add_argument("--dry-run", action="store_true", help="liste seulement, n'écrit que le journal")
    a.add_argument("--budget-go", type=float,
                   default=float(os.environ.get("JURIS_BOFIP_BUDGET_GO", BUDGET_DEFAUT / 1e9)),
                   help="volume maximal de raw/bofip pour les stocks (défaut 2 ; 0 : sans borne)")
    a.add_argument("--marge-go", type=float, default=MARGE_DEFAUT / 1e9,
                   help="espace libre à garder sur le disque (défaut 5)")
    sub.add_parser("etat", help="volume, stocks, flux et semaines manquantes, d'après le registre")
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stderr)
    arch = ArchiveBofip(args.root)
    if args.cmd == "archiver":
        bilan = arch.archiver(
            dry_run=args.dry_run,
            budget=int(args.budget_go * 1e9) if args.budget_go > 0 else None,
            marge=int(args.marge_go * 1e9),
        )
        for x in bilan.a_telecharger:
            print(f"à télécharger : {x}")
        return bilan.code
    print(json.dumps(arch.couverture(), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
