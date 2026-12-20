"""Miroir incrémental des fonds open data de la DILA.

La DILA publie chaque fonds (LEGI, KALI, JORF, CASS, …) sous deux formes sur
``echanges.dila.gouv.fr/OPENDATA/`` :

* un **instantané global** ``Freemium_<fond>_global_<horodatage>.tar.gz``
  (LEGI ≈ 1,2 Go, KALI ≈ 184 Mo au 2026-11-08) ;
* un **flux de deltas quotidiens** ``<FOND>_<horodatage>.tar.gz``
  (de quelques kilo-octets à une quinzaine de méga-octets par jour).

C'est exactement la forme d'une base de connaissance évolutive : un état
initial, puis un journal d'événements. On ne reconstruit donc jamais la base
à partir de zéro — on rejoue les deltas dans l'ordre, et chaque rejeu produit
de nouvelles versions datées plutôt qu'un écrasement. L'historique *est* le
produit, pas un sous-produit.

Conséquence pratique : ce module ne fait que deux choses, et les fait de
façon idempotente — lister ce qui existe en amont, et matérialiser localement
ce qui manque. Aucun parsing ici.
"""
from __future__ import annotations

import json
import re
import shutil
import tarfile
import urllib.parse
import urllib.request
from dataclasses import dataclass, asdict
from datetime import date, datetime
from pathlib import Path
from typing import Iterable, Iterator, Optional

from ..config import racine_donnees
from ..schemas.common import Fond, sha256_file

BASE_URL = "https://echanges.dila.gouv.fr/OPENDATA"

#: Racine des données brutes, **hors** du dépôt : les fonds pèsent plusieurs
#: gigaoctets. Règle et surcharge (JURIS_DATA_ROOT) : `juris/config.py`.
DEFAULT_DATA_ROOT = racine_donnees()

_GLOBAL_RE = re.compile(r"^Freemium_(?P<fond>[a-z]+)_global_(?P<stamp>\d{8}-\d{6})\.tar\.gz$")
_DELTA_RE = re.compile(r"^(?P<fond>[A-Z]+)_(?P<stamp>\d{8}-\d{6})\.tar\.gz$")
_HREF_RE = re.compile(r'href="([^"?/][^"]*)"')


@dataclass(frozen=True)
class Archive:
    """Une archive publiée par la DILA."""

    fond: Fond
    name: str
    kind: str          # "global" | "delta"
    stamp: datetime
    url: str

    @property
    def archive_date(self) -> date:
        return self.stamp.date()

    def sort_key(self) -> tuple[int, datetime]:
        # un global précède toujours les deltas du même horodatage
        return (0 if self.kind == "global" else 1, self.stamp)


def _parse_stamp(raw: str) -> datetime:
    return datetime.strptime(raw, "%Y%m%d-%H%M%S")


def list_remote(fond: Fond, *, timeout: int = 60) -> list[Archive]:
    """Liste les archives disponibles en amont pour un fonds.

    Le serveur expose un index Apache ; on ne dépend que des noms de fichiers,
    pas de la mise en forme HTML.
    """
    url = f"{BASE_URL}/{fond.value.upper()}/"
    with urllib.request.urlopen(url, timeout=timeout) as resp:  # noqa: S310 - hôte public fixe
        html = resp.read().decode("utf-8", errors="replace")

    out: list[Archive] = []
    for href in _HREF_RE.findall(html):
        name = urllib.parse.unquote(href)
        if m := _GLOBAL_RE.match(name):
            if m.group("fond").lower() != fond.value:
                continue
            kind = "global"
        elif m := _DELTA_RE.match(name):
            if m.group("fond").lower() != fond.value:
                continue
            kind = "delta"
        else:
            continue
        out.append(
            Archive(
                fond=fond,
                name=name,
                kind=kind,
                stamp=_parse_stamp(m.group("stamp")),
                url=f"{url}{href}",
            )
        )
    return sorted(out, key=Archive.sort_key)


def remote_size(arc: Archive, *, timeout: int = 60) -> Optional[int]:
    """Taille annoncée par le serveur (`Content-Length`), sans rien télécharger.

    De quoi mesurer l'espace d'un fonds avant `sync` : l'index HTML ne donne
    qu'une taille arrondie (« 1.2G »). `None` si le serveur ne la dit pas.
    """
    req = urllib.request.Request(arc.url, method="HEAD")
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - hôte public fixe
        n = resp.headers.get("Content-Length")
    return int(n) if n and n.isdigit() else None


class Mirror:
    """Miroir local, avec registre d'intégrité.

    Le registre (`ledger.json`) est l'unique source de vérité sur « ce qui a
    déjà été récupéré ». Il porte le SHA-256 de chaque archive : une archive
    DILA est immuable, donc un SHA-256 qui change signale un incident amont,
    pas une mise à jour.
    """

    def __init__(self, root: Path | str = DEFAULT_DATA_ROOT) -> None:
        self.root = Path(root)
        self.raw = self.root / "raw"
        self.raw.mkdir(parents=True, exist_ok=True)

    # -- registre ---------------------------------------------------------

    def ledger_path(self, fond: Fond) -> Path:
        return self.raw / fond.value / "ledger.json"

    def ledger(self, fond: Fond) -> dict[str, dict]:
        p = self.ledger_path(fond)
        if not p.exists():
            return {}
        return json.loads(p.read_text("utf-8"))

    def _write_ledger(self, fond: Fond, data: dict[str, dict]) -> None:
        p = self.ledger_path(fond)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False), "utf-8")
        tmp.replace(p)

    # -- acquisition ------------------------------------------------------

    def local_path(self, arc: Archive) -> Path:
        return self.raw / arc.fond.value / arc.name

    def have(self, arc: Archive) -> bool:
        return arc.name in self.ledger(arc.fond) and self.local_path(arc).exists()

    def fetch(self, arc: Archive, *, timeout: int = 900, dry_run: bool = False) -> Optional[Path]:
        """Télécharge une archive si elle manque. Idempotent."""
        dest = self.local_path(arc)
        if self.have(arc):
            return dest
        if dry_run:
            return None
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(".part")
        with urllib.request.urlopen(arc.url, timeout=timeout) as resp, tmp.open("wb") as fh:  # noqa: S310
            shutil.copyfileobj(resp, fh, length=1 << 20)
        tmp.replace(dest)

        led = self.ledger(arc.fond)
        led[arc.name] = {
            **asdict(arc),
            "fond": arc.fond.value,
            "stamp": arc.stamp.isoformat(),
            "sha256": sha256_file(str(dest)),
            "bytes": dest.stat().st_size,
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
        }
        self._write_ledger(arc.fond, led)
        return dest

    def sync(
        self,
        fond: Fond,
        *,
        since: Optional[date] = None,
        include_global: bool = False,
        limit: Optional[int] = None,
        max_bytes: Optional[int] = None,
        dry_run: bool = True,
    ) -> list[Archive]:
        """Récupère les archives manquantes.

        `dry_run=True` par défaut, et `include_global=False` : un instantané
        global se compte en gigaoctets, il ne doit jamais partir par accident.
        """
        wanted = [
            a
            for a in list_remote(fond)
            if (include_global or a.kind == "delta")
            and (since is None or a.archive_date >= since)
            and not self.have(a)
        ]
        if limit is not None:
            wanted = wanted[:limit]

        done: list[Archive] = []
        total = 0
        for arc in wanted:
            if max_bytes is not None and total >= max_bytes:
                break
            path = self.fetch(arc, dry_run=dry_run)
            if path is not None:
                total += path.stat().st_size
            done.append(arc)
        return done

    # -- lecture ----------------------------------------------------------

    def iter_members(
        self, arc: Archive, *, suffix: str | tuple[str, ...] = ".xml",
        contains: Optional[str] = None,
    ) -> Iterator[tuple[str, bytes]]:
        """Itère les fichiers d'une archive **sans l'extraire sur disque**.

        Les fonds DILA comptent des millions de petits XML ; les extraire
        multiplie les inodes et sature le disque pour rien. On lit en flux.
        `suffix` : une terminaison ou plusieurs ; `build` lit aussi les
        listes de suppression des deltas (`.dat`, DATA-17).
        """
        path = self.local_path(arc)
        if not path.exists():
            raise FileNotFoundError(f"archive absente du miroir : {path}")
        with tarfile.open(path, "r:gz") as tf:
            while (member := tf.next()) is not None:
                # `TarFile` garde chaque en-tête lu dans `members` : sur
                # l'instantané LEGI (2,8 millions de fichiers), le build
                # montait à 4,49 Go de mémoire ; sans, 159 Mo (DATA-08).
                # `next()` lit l'en-tête suivant sans cette liste.
                tf.members = []
                if not member.isfile() or not member.name.endswith(suffix):
                    continue
                if contains and contains not in member.name:
                    continue
                fh = tf.extractfile(member)
                if fh is None:
                    continue
                yield member.name, fh.read()

    def archives(self, fond: Fond) -> list[Archive]:
        """Archives présentes localement, dans l'ordre de rejeu."""
        out = []
        for name, rec in self.ledger(fond).items():
            out.append(
                Archive(
                    fond=fond,
                    name=name,
                    kind=rec["kind"],
                    stamp=datetime.fromisoformat(rec["stamp"]),
                    url=rec["url"],
                )
            )
        return sorted(out, key=Archive.sort_key)
