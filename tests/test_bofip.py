"""Archive BOFiP (INFRA-03) : listage, idempotence, versions datées, budget.

Aucun accès réseau : un faux serveur rejoue ce que la mesure du 2026-12-07 a
établi (emplacements tournants, empreintes MD5, catalogue en retard,
emplacement vide, stock publié vide).
"""
import hashlib
import io
import json
import os
import stat
import tarfile
import urllib.error
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from juris.corpus import bofip as B

HORLOGE = lambda: datetime(2026, 12, 7, 11, 0, tzinfo=timezone.utc)  # noqa: E731


def tgz(fichiers: dict[str, bytes]) -> bytes:
    """Archive tar.gz en mémoire, à la manière de la DGFiP."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for nom, donnees in fichiers.items():
            info = tarfile.TarInfo(nom)
            info.size, info.mtime = len(donnees), 1_700_000_000
            tf.addfile(info, io.BytesIO(donnees))
    return buf.getvalue()


def flux(debut: str, fin: str, n: int = 1) -> tuple[str, bytes]:
    corps = tgz({
        f"BOFiP/documents/Contenu/Commentaire/IR/{k}-PGP/{fin[:4]}-{fin[4:6]}-{fin[6:]}/{f}": b"<x/>"
        for k in range(n) for f in ("document.xml", "data.html")
    })
    return f"bofip_flux_live_{debut}_{fin}.tgz", corps


class FauxServeur:
    """`Transport` en mémoire : emplacements, empreintes, catalogue, documentation."""

    def __init__(self) -> None:
        self.emplacements: dict[str, tuple[str, bytes, str]] = {}  # "flux/49" -> nom, corps, date
        self.catalogue: list[dict] | None = []
        self.empreintes_faussees: dict[str, str] = {}
        self.pannes: set[str] = set()
        self.statuts: dict[str, list[int]] = {}  # url -> statuts imposés, un par appel
        self.hors_ligne = False
        self.lectures = 0
        self.copies: list[str] = []

    def publier(self, emplacement, nom, corps, modifie="Thu, 03 Dec 2026 01:30:01 GMT",
                catalogue=False, contenu=None):
        self.emplacements[emplacement] = (nom, corps, modifie)
        if catalogue:
            typ = emplacement.split("/")[0]
            self.catalogue.append({
                "nom_du_fichier": nom, "type": typ, "contenu": contenu,
                "telechargement": f"{B.SITE}/{emplacement}",
                "empreinte": f"{B.SITE}/empreinte/{emplacement}",
            })

    def lire(self, url, *, methode="GET"):
        self.lectures += 1
        if self.hors_ligne:
            raise urllib.error.URLError("nom de domaine introuvable")
        if self.statuts.get(url):
            return B.Reponse(self.statuts[url].pop(0), {}, b"")
        if url == B.CATALOGUE:
            if self.catalogue is None:
                return B.Reponse(500, {}, b"")
            return B.Reponse(200, {}, json.dumps({"results": self.catalogue}).encode())
        if url == B.DOCUMENTATION:
            return B.Reponse(200, {"etag": '"673c3f82-37303"'}, b"")
        if url.startswith(f"{B.SITE}/empreinte/"):
            emp = url.removeprefix(f"{B.SITE}/empreinte/")
            if emp not in self.emplacements:
                return B.Reponse(404, {}, b"<!DOCTYPE html><html>introuvable</html>")
            nom, corps, _ = self.emplacements[emp]
            md5 = self.empreintes_faussees.get(emp) or hashlib.md5(corps).hexdigest()
            return B.Reponse(200, {}, f"{md5}  {nom}".encode())
        emp = url.removeprefix(f"{B.SITE}/")
        if emp in self.emplacements:
            nom, _, modifie = self.emplacements[emp]
            return B.Reponse(200, {"content-disposition": f'attachment;filename="{nom}"',
                                   "last-modified": modifie}, b"")
        return B.Reponse(404, {}, b"")

    def copier(self, url, sortie):
        self.copies.append(url)
        if url in self.pannes:
            raise urllib.error.URLError("panne simulée")
        if url == B.DOCUMENTATION:
            sortie.write(b"%PDF-1.4 documentation")
            return {"content-type": "application/pdf"}
        nom, corps, modifie = self.emplacements[url.removeprefix(f"{B.SITE}/")]
        sortie.write(corps)
        return {"content-disposition": f'attachment;filename="{nom}"', "last-modified": modifie}


@pytest.fixture
def serveur() -> FauxServeur:
    s = FauxServeur()
    s.publier("flux/48", *flux("20261119", "20261125", 3), modifie="Thu, 26 Nov 2026 01:30:05 GMT")
    s.publier("flux/49", *flux("20261126", "20261202"), catalogue=True,
              contenu="Aucune publication sur cette période.")
    s.publier("stock/11", "bofip_stock_live_20261125.tgz",
              tgz({f"BOFiP/documents/Contenu/Commentaire/BIC/{k}-PGP/2026-01-01/document.xml": b"<x/>"
                   for k in range(5)}),
              modifie="Thu, 26 Nov 2026 01:19:39 GMT")
    # Stock de juin 2026, publié vide (35 octets, tar sans membre) : vu en amont.
    vide = io.BytesIO()
    with tarfile.open(fileobj=vide, mode="w:gz"):
        pass
    s.publier("stock/6", "bofip_stock_live_20260618.tgz", vide.getvalue())
    return s


def archive(tmp_path: Path, serveur: FauxServeur) -> B.ArchiveBofip:
    return B.ArchiveBofip(tmp_path, http=serveur, horloge=HORLOGE, pause=0)


def passe(a: B.ArchiveBofip, **kw) -> B.Bilan:
    kw.setdefault("marge", 0)
    return a.archiver(**kw)


# -- lectures élémentaires ------------------------------------------------------


def test_lire_nom():
    assert B.lire_nom("bofip_flux_live_20261126_20261202.tgz") == ("flux", date(2026, 11, 26), date(2026, 12, 2))
    assert B.lire_nom("bofip_stock_live_20261125.tgz") == ("stock", None, date(2026, 11, 25))
    assert B.lire_nom("bofip_flux_live_20261126.tgz") is None
    assert B.lire_nom("LEGI_20261126-000000.tar.gz") is None


def test_lire_empreinte_et_entetes():
    assert B.lire_empreinte("d1ca0ce113500e4210d255adbe8092b0  bofip_flux_live_20261126_20261202.tgz\n") == (
        "d1ca0ce113500e4210d255adbe8092b0", "bofip_flux_live_20261126_20261202.tgz")
    # Un emplacement vide renvoie la page 404 du site, pas une empreinte.
    assert B.lire_empreinte("<!DOCTYPE html>\n<html lang=\"fr\">") is None
    assert B.nom_disposition('attachment;filename="bofip_stock_live_20251224.tgz"') == "bofip_stock_live_20251224.tgz"
    assert B.nom_disposition(None) is None
    assert B.date_http("Thu, 03 Dec 2026 01:30:01 GMT") == "2026-12-03T01:30:01+00:00"
    assert B.date_http("pas une date") is None


# -- passes ---------------------------------------------------------------------


def test_lister_sonde_au_dela_du_catalogue(tmp_path, serveur):
    publiees = archive(tmp_path, serveur).lister()
    noms = [p.nom for p in publiees]
    # Le catalogue n'annonce que flux/49 ; les emplacements donnent le reste.
    assert noms == [
        "bofip_flux_live_20261119_20261125.tgz",
        "bofip_flux_live_20261126_20261202.tgz",
        "bofip_stock_live_20260618.tgz",
        "bofip_stock_live_20261125.tgz",
        "bofip_documentation.pdf",
    ]
    f49 = publiees[1]
    assert f49.au_catalogue and f49.contenu.startswith("Aucune") and f49.emplacement == "flux/49"
    assert all(p.md5 for p in publiees[:4])


def test_premiere_passe_puis_rejeu_sans_effet(tmp_path, serveur):
    a = archive(tmp_path, serveur)
    b1 = passe(a)
    assert b1.code == 0 and len(b1.nouvelles) == 5 and b1.deja == 0
    led = a.ledger()
    e = led["stock/bofip_stock_live_20261125.tgz"]
    corps = serveur.emplacements["stock/11"][1]
    assert e["sha256"] == hashlib.sha256(corps).hexdigest()
    assert e["bytes"] == len(corps) and e["md5"] == e["md5_amont"]
    assert e["documents"] == 5 and e["fin"] == "2026-11-25" and e["debut"] is None
    assert e["last_modified"] == "2026-11-26T01:19:39+00:00"
    assert e["fetched_at"] == "2026-12-07T11:00:00+00:00"
    assert led["flux/bofip_flux_live_20261126_20261202.tgz"]["contenu"].startswith("Aucune")
    # Une archive écrite est en lecture seule.
    assert not os.stat(tmp_path / "raw/bofip" / "stock/bofip_stock_live_20261125.tgz").st_mode & stat.S_IWUSR

    avant = (tmp_path / "raw/bofip/ledger.json").read_bytes()
    copies = len(serveur.copies)
    b2 = passe(a)
    assert b2.code == 0 and b2.telechargees == 0 and b2.deja == 5
    assert len(serveur.copies) == copies
    assert (tmp_path / "raw/bofip/ledger.json").read_bytes() == avant
    assert "passe : 5 publiées (2 flux, 2 stocks, 1 documentation), 5 déjà archivées, 0 téléchargées" in a.journal_path.read_text()


def test_stock_publie_vide_est_archive_et_consigne(tmp_path, serveur):
    a = archive(tmp_path, serveur)
    b = passe(a)
    e = a.ledger()["stock/bofip_stock_live_20260618.tgz"]
    assert e["membres"] == 0 and e["anomalies"] == ["archive vide : aucun fichier dans le tar"]
    assert b.anomalies == ["stock/bofip_stock_live_20260618.tgz : archive vide : aucun fichier dans le tar"]
    assert "ANOMALIE stock/bofip_stock_live_20260618.tgz" in a.journal_path.read_text()


def test_changement_amont_garde_les_deux_versions_datees(tmp_path, serveur):
    a = archive(tmp_path, serveur)
    passe(a)
    premier = (tmp_path / "raw/bofip/flux/bofip_flux_live_20261126_20261202.tgz").read_bytes()
    # Même nom, contenu republié une semaine plus tard.
    nom, _ = flux("20261126", "20261202")
    serveur.publier("flux/49", nom, flux("20261126", "20261202", 2)[1], modifie="Thu, 10 Dec 2026 01:30:00 GMT")
    b = passe(a)
    assert b.versions == ["flux/bofip_flux_live_20261126_20261202.20261210T013000Z.tgz"] and not b.nouvelles
    led = a.ledger()
    v1 = led["flux/bofip_flux_live_20261126_20261202.tgz"]
    v2 = led["flux/bofip_flux_live_20261126_20261202.20261210T013000Z.tgz"]
    assert (v1["version"], v2["version"]) == (1, 2) and v1["sha256"] != v2["sha256"]
    assert (tmp_path / "raw/bofip/flux/bofip_flux_live_20261126_20261202.tgz").read_bytes() == premier
    assert a.couverture()["versions_multiples"] == [nom]
    assert passe(a).telechargees == 0


def test_emplacement_qui_tourne_ajoute_sans_effacer(tmp_path, serveur):
    a = archive(tmp_path, serveur)
    passe(a)
    # Un an plus tard, flux/49 porte la semaine 49 de l'année suivante.
    serveur.publier("flux/49", *flux("20271125", "20271201"), modifie="Thu, 02 Dec 2027 01:30:00 GMT")
    b = passe(a)
    assert b.nouvelles == ["flux/bofip_flux_live_20271125_20271201.tgz"]
    assert (tmp_path / "raw/bofip/flux/bofip_flux_live_20261126_20261202.tgz").exists()
    assert a.ledger()["flux/bofip_flux_live_20271125_20271201.tgz"]["emplacement"] == "flux/49"


def test_arborescence_hors_documentation_consignee(tmp_path, serveur):
    # Stock de juillet 2026 : l'arborescence normale, plus sa copie sous un
    # chemin absolu (« /tmp/export_reutilisateurs… »).
    doc = "BOFiP/documents/Contenu/Commentaire/IR/1-PGP/2026-07-01/document.xml"
    serveur.publier("stock/7", "bofip_stock_live_20260729.tgz", tgz({
        doc: b"<x/>", "/" + f"tmp/export_reutilisateursX/{doc}": b"<x/>", "BOFiP/infos/data.dtd": b"",
    }))
    a = archive(tmp_path, serveur)
    passe(a)
    e = a.ledger()["stock/bofip_stock_live_20260729.tgz"]
    assert e["membres"] == 3 and e["documents"] == 2
    assert e["anomalies"] == ["arborescence hors documentation : /tmp/export_reutilisateursX "
                              "(1 fichiers, chemins absolus)"]


def test_md5_discordant_consigne_sans_rejeter(tmp_path, serveur):
    serveur.empreintes_faussees["flux/48"] = "0" * 32
    a = archive(tmp_path, serveur)
    passe(a)
    e = a.ledger()["flux/bofip_flux_live_20261119_20261125.tgz"]
    assert e["md5_amont"] == "0" * 32 and e["md5"] != e["md5_amont"]
    assert e["anomalies"] == [f"MD5 {e['md5']} différent de l'empreinte publiée {'0' * 32}"]


def test_budget_coupe_les_stocks_jamais_les_flux(tmp_path, serveur):
    a = archive(tmp_path, serveur)
    b = passe(a, budget=1000)
    assert b.code == 3
    assert sorted(b.nouvelles) == ["flux/bofip_flux_live_20261119_20261125.tgz",
                                   "flux/bofip_flux_live_20261126_20261202.tgz"]
    assert len(b.hors_budget) == 3  # deux stocks et la documentation
    assert "BUDGET stock bofip_stock_live_20260618.tgz sauté" in a.journal_path.read_text()
    # Le budget relevé, la passe suivante complète.
    b2 = passe(a, budget=None)
    assert b2.code == 0 and len(b2.nouvelles) == 3


def test_marge_disque_arrete_tout(tmp_path, serveur, monkeypatch):
    monkeypatch.setattr(B.shutil, "disk_usage", lambda p: SimpleNamespace(free=10**9, total=0, used=0))
    a = archive(tmp_path, serveur)
    b = a.archiver(marge=5 * 10**9)
    assert b.code == 3 and not b.nouvelles and len(b.hors_budget) == 5
    assert "DISQUE" in a.journal_path.read_text()


def test_passe_a_blanc_n_ecrit_que_le_journal(tmp_path, serveur):
    a = archive(tmp_path, serveur)
    b = passe(a, dry_run=True)
    assert len(b.a_telecharger) == 5 and not serveur.copies
    assert not a.ledger_path.exists()
    assert sorted(p.name for p in (tmp_path / "raw/bofip").iterdir()) == ["journal.log"]


def test_fichier_perdu_restaure_a_l_identique(tmp_path, serveur):
    a = archive(tmp_path, serveur)
    passe(a)
    avant = a.ledger_path.read_bytes()
    perdu = tmp_path / "raw/bofip/flux/bofip_flux_live_20261119_20261125.tgz"
    perdu.unlink()
    b = passe(a)
    assert b.restaurees == ["flux/bofip_flux_live_20261119_20261125.tgz"] and not b.nouvelles
    assert perdu.exists() and a.ledger_path.read_bytes() == avant


def test_fichier_hors_registre_adopte_jamais_ecrase(tmp_path, serveur):
    a = archive(tmp_path, serveur)
    d = tmp_path / "raw/bofip/flux"
    d.mkdir(parents=True)
    nom, corps = flux("20261119", "20261125", 3)
    (d / nom).write_bytes(corps)                   # identique : adopté
    autre = d / "bofip_flux_live_20261126_20261202.tgz"
    autre.write_bytes(b"autre chose")              # différent : intouché
    b = passe(a)
    assert f"flux/{nom}" in b.nouvelles
    assert autre.read_bytes() == b"autre chose"
    led = a.ledger()
    assert "flux/bofip_flux_live_20261126_20261202.tgz" not in led
    assert any(k.startswith("flux/bofip_flux_live_20261126_20261202.") for k in led)


def test_catalogue_illisible_le_sondage_suffit(tmp_path, serveur):
    serveur.catalogue = None
    a = archive(tmp_path, serveur)
    b = passe(a)
    assert b.code == 0 and len(b.nouvelles) == 5
    assert "AVERTISSEMENT catalogue illisible" in a.journal_path.read_text()


def test_panne_reseau_sur_une_ressource(tmp_path, serveur):
    serveur.pannes.add(f"{B.SITE}/stock/11")
    a = archive(tmp_path, serveur)
    b = passe(a)
    assert b.code == 1 and len(b.nouvelles) == 4 and len(b.erreurs) == 1
    assert not list((tmp_path / "raw/bofip/stock").glob(".*part"))
    serveur.pannes.clear()
    assert passe(a).nouvelles == ["stock/bofip_stock_live_20261125.tgz"]


def test_emplacement_illisible_est_une_erreur_pas_un_silence(tmp_path, serveur):
    # Ni 200 ni 404, deux fois de suite : on ne sait pas si l'emplacement est vide.
    serveur.statuts[f"{B.SITE}/empreinte/flux/48"] = [503, 503]
    serveur.statuts[f"{B.SITE}/flux/48"] = [403, 403]
    a = archive(tmp_path, serveur)
    b = passe(a)
    assert b.code == 1 and len(b.nouvelles) == 4
    assert b.erreurs == [f"{B.SITE}/flux/48 : statut 503 pour l'empreinte, 403 pour le fichier"]
    assert "ERREUR listage" in a.journal_path.read_text()


def test_amont_injoignable_abandonne_vite(tmp_path, serveur):
    serveur.hors_ligne = True
    a = archive(tmp_path, serveur)
    b = passe(a)
    assert b.code == 1 and b.publiees == 0 and not serveur.copies
    assert b.erreurs[-1] == "listage abandonné : trois échecs de suite"
    assert serveur.lectures == 8  # catalogue et trois emplacements, deux essais chacun
    assert not a.ledger_path.exists()


def test_refus_passager_refait_une_fois(tmp_path, serveur):
    serveur.statuts[B.DOCUMENTATION] = [403]
    a = archive(tmp_path, serveur)
    b = passe(a)
    assert b.code == 0 and "documentation/bofip_documentation.pdf" in b.nouvelles
    assert "(2 flux, 2 stocks, 1 documentation)" in a.journal_path.read_text()


def test_couverture_et_semaines_manquantes(tmp_path, serveur):
    serveur.publier("flux/47", *flux("20261112", "20261118"))
    serveur.publier("flux/44", *flux("20261022", "20261028"))
    a = archive(tmp_path, serveur)
    passe(a)
    c = a.couverture()
    assert c["flux"] == 4 and c["premier_flux"] == "2026-10-22" and c["dernier_flux"] == "2026-12-02"
    assert c["lacunes"] == [("2026-10-29", "2026-11-11")]
    assert c["stocks"] == ["2026-06-18", "2026-11-25"]
    assert list(c["anomalies"]) == ["stock/bofip_stock_live_20260618.tgz"]


def test_ligne_de_commande_etat(tmp_path, serveur, capsys):
    passe(archive(tmp_path, serveur))
    assert B.main(["--root", str(tmp_path), "etat"]) == 0
    assert json.loads(capsys.readouterr().out)["ressources"] == 5
