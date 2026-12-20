"""Serveur MCP en lecture seule (ACCES-02), éprouvé par un client stdio.

Le client lance `python -m juris.serve` en sous-processus, comme Claude Code
par `.mcp.json`, et lui parle JSON-RPC sur une petite base de fixture, sans
réseau. Ce que ces tests figent :

* la poignée de main et la liste des neuf outils, dont le contrat survit à
  LEGI : aucun paramètre propre à KALI n'est requis, `idcc` et `code` sont
  optionnels partout, sauf `articulation_a_date` (ACCES-04), qui articule la
  loi et une convention ; ses réponses, comme celles de
  `regime_articulation`, sont éprouvées contre la ligne de commande dans
  `test_articulation.py`, sur la base des articles d'articulation ;
* chaque sortie d'outil porte son décompte des non déterminables ;
* mêmes réponses que `juris.py … --json`, à l'octet près : le serveur est un
  adaptateur, il ne choisit rien ;
* les erreurs : d'outil (lues par le modèle) ou de protocole ;
* la base n'est jamais écrite.
"""
import hashlib
import inspect
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from juris.cookbook.store import Store
from juris.query import fts
from juris.query.lecture import Lecture
from juris.query.sorties import (
    EXCLU_COURT,
    ReponseArticle,
    ReponseHistorique,
    ReponseNorme,
    ReponseRecherche,
)
from juris.serve import outils
from juris.serve.outils import OUTILS, EtatDeLaBase, Service, schema_sortie
from juris.serve.stdio import VERSIONS, Serveur

ROOT = Path(__file__).resolve().parent.parent

PROV = json.dumps({
    "fond": "kali", "archive": "KALI_20261117-212708.tar.gz", "archive_date": "2026-11-17",
    "path_in_archive": "kali/global/article/X.xml", "sha256": "b" * 64,
})

# node_id, fond, idcc, num, chronique, état, début, fin, étendu, extension, source, texte
ROWS = [
    ("kali_arti:HISTO", "kali", "9999", "1", "C1", "REMPLACE", "1999-11-26", "2006-11-30",
     None, None, None, "La période d'essai est fixée à un mois."),
    ("kali_arti:COURANT", "kali", "9999", "1", "C1", "VIGUEUR_ETEN", "2006-11-30", None,
     1, "2007-03-01", "article", "La période d'essai est fixée à deux mois."),
    ("kali_arti:NONDATE", "kali", "9999", "3", "C3", "VIGUEUR_ETEN", "2000-01-01", None,
     1, None, None, "Indemnité de licenciement : un cinquième de mois."),
    ("kali_arti:NONETEN", "kali", "9999", "4", "C4", "VIGUEUR_NON_ETEN", "2000-01-01", None,
     0, None, None, "Prime d'ancienneté versée chaque mois."),
    ("kali_arti:DEBUT", "kali", "9999", "5", "C5", "VIGUEUR_ETEN", None, None,
     1, "2001-01-01", "article", "Congés payés supplémentaires."),
    ("kali_arti:TI", "kali", None, "1", "C8", "VIGUEUR", "2000-01-01", None,
     None, None, None, "Accord interprofessionnel sur la période d'essai."),
    ("legi_arti:L1", "legi", None, "L1221-19", "C9", "VIGUEUR", "2000-01-01", None,
     None, None, None, "Le contrat de travail peut comporter une période d'essai."),
]


def _remplir(store: Store) -> None:
    for nid, fond, idcc, num, chron, state, vs, ve, ext, ext_start, src, text in ROWS:
        store.db.execute(
            "INSERT INTO nodes(node_id,fond,kind,num,title,text,text_hash,state,valid_start,"
            "valid_end,idcc,extended,ext_start,ext_source,path,parents,anomalies,chronicle_id,"
            "first_seen,last_seen,provenance) VALUES "
            "(?,?,'article',?,NULL,?,?,?,?,?,?,?,?,?,?,?,NULL,?,'x','x',?)",
            (nid, fond, num, text, hashlib.sha256(text.encode()).hexdigest()[:16], state, vs, ve,
             idcc, ext, ext_start, src,
             json.dumps(["Convention collective de l'essai", "Avenant n° 1", "Titre II"]),
             json.dumps(["kali_text:T1", "kali_scta:S1"]), f"kali_arti:{chron}", PROV),
        )
    store.db.execute(
        "INSERT INTO archives VALUES ('KALI_20261130-213442.tar.gz','kali','delta',"
        "'2026-11-30T21:34:42',1,1,0,'x')")
    store.db.commit()


def _base(path: Path, *, index: bool = True) -> Path:
    s = Store(path)
    _remplir(s)
    if index:
        fts.indexer(s)
    s.close()
    return path


@pytest.fixture
def base(tmp_path) -> Path:
    return _base(tmp_path / "juris.sqlite")


class Client:
    """Client MCP stdio minimal : un sous-processus, une ligne JSON par message."""

    def __init__(self, db: Path, *options: str) -> None:
        self.journal = tempfile.TemporaryFile()
        self.p = subprocess.Popen(
            [sys.executable, "-m", "juris.serve", "--db", str(db), *options], cwd=ROOT,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.journal)
        self.n = 0

    def envoyer(self, msg) -> None:
        self.p.stdin.write(json.dumps(msg).encode() + b"\n")
        self.p.stdin.flush()

    def lire(self) -> dict:
        ligne = self.p.stdout.readline()
        assert ligne, "le serveur s'est arrêté : " + self.fermer()
        return json.loads(ligne)

    def requete(self, method: str, params=None) -> dict:
        self.n += 1
        msg = {"jsonrpc": "2.0", "id": self.n, "method": method}
        if params is not None:
            msg["params"] = params
        self.envoyer(msg)
        rep = self.lire()
        assert rep["id"] == self.n
        return rep

    def ouvrir(self, version: str = "2025-11-25") -> dict:
        rep = self.requete("initialize", {"protocolVersion": version, "capabilities": {},
                                          "clientInfo": {"name": "test", "version": "0"}})
        self.envoyer({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return rep["result"]

    def appeler(self, nom: str, **arguments) -> dict:
        return self.requete("tools/call", {"name": nom, "arguments": arguments})["result"]

    def fermer(self) -> str:
        if self.p.stdin and not self.p.stdin.closed:
            self.p.stdin.close()
        self.p.wait(timeout=20)
        self.journal.seek(0)
        return self.journal.read().decode()


@pytest.fixture
def client(base):
    c = Client(base)
    c.ouvrir()
    yield c
    c.fermer()


def _cli(base: Path, *args: str) -> str:
    p = subprocess.run([sys.executable, "scripts/juris.py", "--db", str(base), *args],
                       cwd=ROOT, capture_output=True, text=True, timeout=60)
    return p.stdout.strip()


def _structure(res: dict) -> dict:
    assert res["isError"] is False, res["content"][0]["text"]
    texte = res["content"][0]["text"]
    assert json.loads(texte) == res["structuredContent"]
    return res["structuredContent"]


# -- poignée de main, liste, contrat ------------------------------------------


def test_poignee_de_main(base):
    c = Client(base)
    res = c.ouvrir("2025-06-18")
    assert res["protocolVersion"] == "2025-06-18"
    assert res["capabilities"] == {"tools": {"listChanged": False}}
    assert res["serverInfo"]["name"] == "juris"
    assert "Pas de conseil juridique" in res["instructions"]
    assert c.requete("ping")["result"] == {}
    c.fermer()
    # Révision inconnue : le serveur propose la plus récente qu'il parle.
    c = Client(base)
    assert c.ouvrir("2099-01-01")["protocolVersion"] == VERSIONS[0]
    c.fermer()


def test_neuf_outils_en_lecture_seule(client):
    outils_ = client.requete("tools/list")["result"]["tools"]
    assert [o["name"] for o in outils_] == [
        "norme_a_date", "non_determinables", "rechercher", "historique_article",
        "lire_article", "etat_de_la_base", "regime_articulation", "articulation_a_date",
        "accords_entreprise"]
    for o in outils_:
        assert o["annotations"]["readOnlyHint"] is True
        assert o["annotations"]["destructiveHint"] is False
        assert o["inputSchema"]["type"] == "object"
        assert o["inputSchema"]["additionalProperties"] is False
        assert o["outputSchema"]["type"] == "object"
        assert o["description"]


def test_contrat_survit_a_legi(client):
    """Aucun paramètre propre à KALI n'est requis ; `idcc` et `code` optionnels."""
    outils_ = {o["name"]: o for o in client.requete("tools/list")["result"]["tools"]}
    # La chaîne loi → branche (ACCES-04) articule une loi et une convention :
    # `idcc` y est l'objet de la question, et `code` y désigne le code de l'article.
    art = outils_.pop("articulation_a_date")
    assert set(art["inputSchema"]["required"]) == {"date", "idcc"}
    # Les accords d'entreprise (ACCES-05) se demandent par employeur, jamais par branche.
    acc = outils_.pop("accords_entreprise")
    assert set(acc["inputSchema"]["required"]) == {"date"}
    assert {"siret", "siren", "theme", "limite"} == set(acc["inputSchema"]["properties"]) - {"date"}
    assert {"matiere", "article", "code", "limite", "court"} <= set(art["inputSchema"]["properties"])
    for nom, o in outils_.items():
        requis = set(o["inputSchema"].get("required", []))
        assert requis <= {"date", "requete", "node_id"}, (nom, requis)
        props = o["inputSchema"]["properties"]
        if nom not in ("lire_article", "etat_de_la_base", "regime_articulation"):
            assert {"idcc", "code"} <= set(props) and not {"idcc", "code"} & requis
            # Optionnel s'écrit par l'absence, pas par un type nul.
            assert props["idcc"] == {"type": "string", "description": props["idcc"]["description"]}


def test_arguments_portent_les_noms_de_lecture():
    """Adaptateur mince : chaque argument est un paramètre de la méthode de
    `Lecture` du même nom (sauf `date`, qui y est `at`, et `court`, la vue)."""
    for nom, o in OUTILS.items():
        params = set(inspect.signature(getattr(Lecture, o.methode_de_lecture)).parameters)
        params -= {"self"}
        champs = set(o.arguments.model_fields) - {"court"}
        champs = {"at" if c == "date" else c for c in champs}
        if nom == "non_determinables":
            params = set(inspect.signature(Lecture.norme_a_date).parameters) - {"self"}
        if nom == "etat_de_la_base":
            assert champs == {"at"}  # la date du décompte ajouté (EtatDeLaBase)
            continue
        assert champs <= params, (nom, champs - params)
    assert OUTILS["rechercher"].arguments.model_fields["champ"].annotation.__args__[0].__args__ \
        == fts.COLONNES


def test_schema_de_sortie_admet_la_vue_courte():
    for o in OUTILS.values():
        red = schema_sortie(o.sortie).get("$defs", {}).get("Redaction")
        if red:
            assert not EXCLU_COURT & set(red["required"])
            assert {"node_id", "validite", "a_la_date"} <= set(red["properties"])


# -- chaque outil, décompte compris ------------------------------------------------


def test_chaque_sortie_porte_le_decompte_des_non_determinables(client):
    s = _structure(client.appeler("norme_a_date", date="2010-01-01", idcc="9999",
                                  opposable_branche=True, court=False))
    ReponseNorme.model_validate(s)
    d = s["decompte"]
    assert d["en_vigueur"] == 3 and d["retenus"] == 1  # COURANT, étendu en 2007
    assert d["non_determinables"] == {"validite_indeterminee": 1, "extension_non_datee": 1,
                                      "extension_non_renseignee": 0, "extension_heritee": 0,
                                      # contrat 1.1 (ACCES-03) : fenêtres consignées
                                      "trou_dans_la_chronique": 0, "chevauchement": 0,
                                      "validite_inversee": 0}
    assert d["total_non_determinables"] == 2
    assert s["hors_convention"]["articles_en_vigueur"] == 1  # l'accord TI

    s = _structure(client.appeler("non_determinables", date="2010-01-01", idcc="9999",
                                  opposable_branche=True, court=False))
    ReponseNorme.model_validate(s)
    assert s["articles"] == [] and s["decompte"]["total_non_determinables"] == 2
    assert {r["motif"] for r in s["non_determinables"]} == {"validite_indeterminee",
                                                            "extension_non_datee"}

    s = _structure(client.appeler("rechercher", requete="période d'essai", date="2010-01-01",
                                  idcc="9999", court=False))
    ReponseRecherche.model_validate(s)
    assert [r["node_id"] for r in s["articles"]] == ["kali_arti:COURANT"]
    assert s["entonnoir"]["texte_seul"] == 4 and s["entonnoir"]["apres_idcc_et_numero"] == 2
    assert "total_non_determinables" in s["decompte"]

    s = _structure(client.appeler("historique_article", idcc="9999", num="1",
                                  date="2003-01-01", court=False))
    ReponseHistorique.model_validate(s)
    assert s["decompte"]["redactions"] == 2 and "non_determinables" in s["decompte"]

    s = _structure(client.appeler("lire_article", node_id="KALIARTI", date="2003-01-01"))
    assert s["trouve"] is False and s["decompte"]["non_determinables"] == 0
    s = _structure(client.appeler("lire_article", node_id="kali_arti:HISTO", date="2003-01-01"))
    ReponseArticle.model_validate(s)
    assert s["article"]["provenance"]["sha256"] == "b" * 64
    assert s["article"]["a_la_date"]["vigueur"] == "en_vigueur"
    assert "non_determinables" in s["decompte"]

    s = _structure(client.appeler("etat_de_la_base"))
    EtatDeLaBase.model_validate(s)
    assert s["decompte"]["date"] == "2026-11-30"  # date de la dernière archive
    assert s["decompte"]["opposable_branche"] is True
    # DEBUT (sans début), NONDATE (extension non datée), TI (non renseignée) ;
    # L1 (Code du travail) n'entre plus par défaut depuis le filtre de fonds (ACCES-03)
    assert s["decompte"]["total_non_determinables"] == 3
    assert s["statistiques"]["nodes"] == len(ROWS)


def test_vue_courte_par_defaut(client):
    s = _structure(client.appeler("norme_a_date", date="2010-01-01", idcc="9999"))
    assert s["articles"] and all(not EXCLU_COURT & set(r) for r in s["articles"])
    assert any("vue courte" in w for w in s["avertissements"])
    # `lire_article` rend toujours tout.
    s = _structure(client.appeler("lire_article", node_id="kali_arti:COURANT"))
    assert EXCLU_COURT <= set(s["article"])


# -- mêmes réponses que la ligne de commande -----------------------------------------


@pytest.mark.parametrize("outil, arguments, cli", [
    ("norme_a_date", {"date": "2003-01-01", "idcc": "9999", "num": "1"},
     ["pit", "--idcc", "9999", "--num", "1", "--at", "2003-01-01", "--json", "--court"]),
    ("norme_a_date", {"date": "2010-01-01", "idcc": "9999", "opposable_branche": True,
                      "limite": 50, "court": False},
     ["pit", "--idcc", "9999", "--at", "2010-01-01", "--require-extension", "--limit", "50",
      "--json"]),
    ("rechercher", {"requete": "période d'essai", "date": "2010-01-01", "idcc": "9999"},
     ["recherche", "période d'essai", "--idcc", "9999", "--at", "2010-01-01", "--json",
      "--court"]),
    ("rechercher", {"requete": "essai", "date": "2010-01-01", "champ": "texte", "texte": True},
     ["recherche", "essai", "--champ", "texte", "--at", "2010-01-01", "--text", "--json",
      "--court"]),
    ("lire_article", {"node_id": "KALIARTI", "date": "2003-01-01"},
     ["lire", "KALIARTI", "--at", "2003-01-01", "--json"]),
    ("lire_article", {"node_id": "kali_arti:COURANT", "date": "2010-01-01"},
     ["lire", "kali_arti:COURANT", "--at", "2010-01-01", "--json"]),
    ("historique_article", {"node_id": "kali_arti:HISTO", "date": "2003-01-01"},
     ["timeline", "--node", "kali_arti:HISTO", "--at", "2003-01-01", "--json", "--court"]),
    ("historique_article", {"idcc": "9999", "num": "1", "max_chroniques": 1, "court": False},
     ["timeline", "--idcc", "9999", "--num", "1", "--max-chronicles", "1", "--json"]),
])
def test_memes_reponses_que_la_ligne_de_commande(client, base, outil, arguments, cli):
    res = client.appeler(outil, **arguments)
    assert res["isError"] is False
    assert res["content"][0]["text"] == _cli(base, *cli)


def test_etat_de_la_base_contient_stats_json(client, base):
    s = _structure(client.appeler("etat_de_la_base", date="2003-01-01"))
    stats = json.loads(_cli(base, "stats", "--json"))
    # Depuis le contrat 1.1, `stats --json` porte aussi un décompte (à la date de
    # la dernière archive) ; l'outil le remplace par celui de la date demandée.
    propres = {k: v for k, v in stats.items() if k not in ("decompte", "avertissements")}
    assert {k: s[k] for k in propres} == propres
    assert s["decompte"]["date"] == "2003-01-01"


# -- erreurs ----------------------------------------------------------------------


def _erreur(res: dict) -> dict:
    assert res["isError"] is True and "structuredContent" not in res
    return json.loads(res["content"][0]["text"])


def test_erreurs_d_outil_lues_par_le_modele(client):
    # `code` servi depuis DATA-10 : inconnu de la base, ou mêlé à `idcc`, une erreur lisible.
    e = _erreur(client.appeler("norme_a_date", date="2010-01-01", code="travail"))
    assert e["type"] == "ValueError" and "absent de la base" in e["erreur"]
    e = _erreur(client.appeler("historique_article", idcc="9999", code="LEGITEXT000006072050",
                               num="L1221-19"))
    assert e["type"] == "ValueError" and "DATA-11" in e["erreur"]
    e = _erreur(client.appeler("historique_article", idcc="9999"))
    assert e["type"] == "ValueError" and "node_id" in e["erreur"]
    e = _erreur(client.appeler("rechercher", requete="   ", date="2010-01-01"))
    assert e["type"] == "ValueError"
    for args in ({"date": "14/03/2019"}, {"date": "2010-01-01", "limite": 0},
                 {"date": "2010-01-01", "limite": outils.LIMITE_MAX + 1}, {"date": "2010-01-01", "at": "x"},
                 {}):
        e = _erreur(client.appeler("norme_a_date", **args))
        assert e["type"] == "ArgumentsInvalides", args
    e = _erreur(client.appeler("rechercher", requete="essai", date="2010-01-01", champ="corps"))
    assert e["type"] == "ArgumentsInvalides" and "champ" in e["erreur"]
    # Le serveur répond encore après chaque erreur.
    assert client.requete("ping")["result"] == {}


def test_index_absent_et_base_absente(tmp_path):
    sans_index = _base(tmp_path / "sans_index.sqlite", index=False)
    c = Client(sans_index)
    c.ouvrir()
    e = _erreur(c.appeler("rechercher", requete="essai", date="2010-01-01"))
    assert e["type"] == "IndexAbsent"
    assert _structure(c.appeler("norme_a_date", date="2010-01-01"))["base"][
        "index_plein_texte"] is False
    c.fermer()

    absente = tmp_path / "sous" / "absente.sqlite"
    c = Client(absente)
    c.ouvrir()  # la poignée de main ne dépend pas de la base
    assert len(c.requete("tools/list")["result"]["tools"]) == len(OUTILS) == 9
    e = _erreur(c.appeler("lire_article", node_id="kali_arti:HISTO"))
    assert e["type"] == "FileNotFoundError"
    c.fermer()
    assert not absente.exists() and not absente.parent.exists()


def test_reponse_trop_longue_refusee_avec_son_decompte(base):
    c = Client(base, "--taille-max", "2000")
    c.ouvrir()
    e = _erreur(c.appeler("norme_a_date", date="2010-01-01", idcc="9999", court=False))
    assert e["type"] == "ReponseTropLongue" and "resserrer" in e["erreur"]
    assert e["decompte"]["en_vigueur"] == 3 and "total_non_determinables" in e["decompte"]
    c.fermer()


def test_erreurs_de_protocole(client):
    rep = client.requete("server/discover")
    assert rep["error"]["code"] == -32601
    rep = client.requete("resources/list")
    assert rep["error"]["code"] == -32601
    rep = client.requete("tools/call", {"name": "ecrire", "arguments": {}})
    assert rep["error"]["code"] == -32602 and "norme_a_date" in rep["error"]["message"]
    rep = client.requete("tools/call", {"name": "lire_article", "arguments": ["x"]})
    assert rep["error"]["code"] == -32602
    client.p.stdin.write(b"{pas du json\n")
    client.p.stdin.flush()
    assert client.lire()["error"]["code"] == -32700
    client.envoyer([{"jsonrpc": "2.0", "id": 99, "method": "ping"}])
    assert client.lire()["error"]["code"] == -32600
    # Une notification n'a pas de réponse : la suivante est celle du ping.
    client.envoyer({"jsonrpc": "2.0", "method": "notifications/cancelled",
                    "params": {"requestId": 1}})
    assert client.requete("ping")["result"] == {}


# -- lecture seule ----------------------------------------------------------------


def test_aucun_appel_n_ecrit_la_base(base):
    avant = hashlib.sha256(base.read_bytes()).hexdigest(), base.stat().st_mtime_ns
    c = Client(base)
    c.ouvrir()
    c.requete("tools/list")
    for nom, args in [
        ("norme_a_date", {"date": "2010-01-01", "opposable_branche": True}),
        ("non_determinables", {"date": "2010-01-01"}),
        ("rechercher", {"requete": "essai", "date": "2010-01-01"}),
        ("historique_article", {"idcc": "9999", "num": "1"}),
        ("lire_article", {"node_id": "kali_arti:HISTO"}),
        ("etat_de_la_base", {}),
    ]:
        assert c.appeler(nom, **args)["isError"] is False, nom
    journal = c.fermer()
    assert (hashlib.sha256(base.read_bytes()).hexdigest(), base.stat().st_mtime_ns) == avant
    # Le journal va sur l'erreur standard, un appel par ligne.
    assert journal.count("juris-mcp INFO") >= 7


def test_service_sans_transport(base):
    """`Service` et `Serveur.traiter` se testent sans sous-processus."""
    srv = Serveur(Service(base))
    rep = srv.traiter({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                       "params": {"name": "norme_a_date", "arguments": {"date": "2010-01-01"}}})
    # 4 et non 5 : l'article du Code du travail n'entre plus par défaut (fond='kali', ACCES-03)
    assert rep["result"]["structuredContent"]["decompte"]["en_vigueur"] == 4
    assert srv.traiter({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    assert srv.traiter({"jsonrpc": "2.0", "id": 2, "result": {}}) is None
    srv.service.close()


def test_mcp_json_lance_ce_serveur():
    conf = json.loads((ROOT / ".mcp.json").read_text())
    juris = conf["mcpServers"]["juris"]
    assert juris["args"][:2] == ["-m", "juris.serve"]
    # aucun chemin de machine : le serveur prend `juris.config`, `JURIS_DB` reste possible (INFRA-05)
    texte = (ROOT / ".mcp.json").read_text()
    assert "/var/lib/" not in texte and "/home/" not in texte
    # 1.1 : outils d'articulation (ACCES-04) ; 1.2 : `fait_generateur` (DATA-16) ;
    # 1.3 : `accords_entreprise` (ACCES-05) ; par ajouts.
    assert outils.VERSION_OUTILS == "1.3"
