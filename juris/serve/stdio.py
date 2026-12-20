"""Transport MCP sur stdio : JSON-RPC 2.0, un message JSON par ligne.

Le sous-ensemble qu'un serveur d'outils doit parler, en bibliothèque
standard (décision 0009) :

* `initialize` : négocie la révision du protocole parmi `VERSIONS`, déclare
  la seule capacité `tools`, et passe `INSTRUCTIONS`, que Claude Code met
  dans le prompt système ;
* `notifications/initialized`, `notifications/cancelled` et toute autre
  notification : rien à répondre ;
* `ping`, `tools/list`, `tools/call` ;
* toute autre requête : erreur -32601. Claude Code 2.1 sonde d'abord
  `server/discover` (révision 2026-07-28, sans état) ; il reçoit -32601 et
  retombe sur `initialize` (mesuré, décision 0009).

Une erreur d'outil (arguments invalides, base absente, filtre non servi) est
un résultat `isError` que le modèle lit et corrige ; une erreur de protocole
(outil inconnu, message illisible) est une erreur JSON-RPC. Les requêtes
sont traitées dans l'ordre d'arrivée, une à la fois.

Seuls les messages du protocole s'écrivent sur la sortie standard ; le
journal va sur l'erreur standard.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from typing import BinaryIO, Iterable, Optional

from ..config import base_par_defaut
from .outils import VERSION_OUTILS, OutilInconnu, Service, descripteurs, OUTILS, TAILLE_MAX

log = logging.getLogger("juris.serve")

#: Révisions du protocole servies, de la plus récente à la plus ancienne. Une
#: révision demandée hors liste reçoit la première ; au client de poursuivre.
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")


PARSE_ERROR, INVALID_REQUEST, METHOD_NOT_FOUND, INVALID_PARAMS, INTERNAL_ERROR = (
    -32700, -32600, -32601, -32602, -32603)

INSTRUCTIONS = """\
Base Lexstrata, en lecture seule : articles de conventions collectives \
(KALI), chaque rédaction datée et sourcée. La base décide quelle rédaction \
s'applique à une date ; tu choisis l'outil et tu rédiges, sans rien choisir \
ni compléter toi-même.
- Il faut la date des faits, l'IDCC, et savoir si l'employeur adhère à une \
organisation signataire (non adhérent : opposable_branche=true ; inconnu : \
les deux réponses). Ce qui manque se demande, ne se suppose pas.
- Chaque réponse porte `decompte` et `avertissements` : les restituer, même \
nuls (en vigueur, retenus, écartés pour raison connue, non déterminables par \
motif).
- Citer chaque rédaction : identifiant, intervalle de validité tel quel, \
section (`chemin`), provenance (archive, fichier, SHA-256, par lire_article).
- Un non déterminable se dit comme tel, avec son motif. Ne jamais déduire \
une extension ni compléter une date absente.
- Articulation loi, branche, entreprise (L. 2253-1 à 3) : regime_articulation, \
articulation_a_date. Restituer `portee`, `decompte` et `avertissements` ; un \
rattachement par titre est un indice ; ne jamais dire quelle norme l'emporte \
ni conclure à l'effet d'une clause de verrouillage. Avec siret ou siren, \
`entreprise` : accords dont un thème déclaré se rapporte à la matière, un \
indice, et ceux qui ne le sont pas (`decompte`).
- Fiscal (codes LEGI) : un exercice, une imposition, une opération datés se \
passent en fait_generateur (« exercice_clos:2021-12-31 ») ; restituer \
`au_fait` (rédaction désignée, issue, motif, règle du NOTA citée, réserves), \
jamais la compléter.
- Accords d'entreprise (ACCO, métadonnées seules, sans texte) : \
accords_entreprise, par siret ou siren et date. Restituer `statut`, \
`a_la_date`, `decompte` et `avertissements` ; ne jamais dire un accord en \
vigueur ni ce qu'il prévoit ; son absence ne prouve pas qu'il n'existe pas.
- Pas de conseil juridique : restituer des normes datées et situées."""


class ErreurProtocole(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


def _erreur(mid, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


class Serveur:
    """Un client, des requêtes traitées une à une. `traiter` est pur (un
    message entre, une réponse ou rien sort) ; `servir` lit et écrit."""

    def __init__(self, service: Service, *, instructions: str = INSTRUCTIONS) -> None:
        self.service = service
        self.instructions = instructions
        self._outils = descripteurs()

    # -- méthodes ------------------------------------------------------------

    def _initialize(self, params: dict) -> dict:
        demandee = params.get("protocolVersion")
        return {
            "protocolVersion": demandee if demandee in VERSIONS else VERSIONS[0],
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "juris", "title": "Lexstrata : normes datées, lecture seule",
                           "version": VERSION_OUTILS},
            "instructions": self.instructions,
        }

    def _lister(self, params: dict) -> dict:
        return {"tools": self._outils}

    def _appeler(self, params: dict) -> dict:
        nom, arguments = params.get("name"), params.get("arguments")
        if arguments is not None and not isinstance(arguments, dict):
            raise ErreurProtocole(INVALID_PARAMS, "`arguments` : un objet est attendu")
        try:
            r = self.service.appeler(nom, arguments)
        except OutilInconnu:
            raise ErreurProtocole(INVALID_PARAMS, f"outil inconnu : {nom} ; outils : "
                                  + ", ".join(OUTILS)) from None
        res = {"content": [{"type": "text", "text": r.texte}], "isError": r.erreur}
        if r.structure is not None:
            res["structuredContent"] = r.structure
        return res

    # -- aiguillage ----------------------------------------------------------

    def traiter(self, msg) -> Optional[dict]:
        if not isinstance(msg, dict):
            return _erreur(None, INVALID_REQUEST, "un objet JSON-RPC 2.0 est attendu "
                                                  "(les lots ne sont pas servis)")
        if "method" not in msg:
            return None  # réponse du client : ce serveur ne lui envoie aucune requête
        mid, meth = msg.get("id"), msg["method"]
        if "id" not in msg:
            return None  # notification : initialized, cancelled, ou inconnue
        if msg.get("jsonrpc") != "2.0" or not isinstance(meth, str):
            return _erreur(mid, INVALID_REQUEST, "requête JSON-RPC 2.0 invalide")
        methode = {"initialize": self._initialize, "ping": lambda p: {},
                   "tools/list": self._lister, "tools/call": self._appeler}.get(meth)
        if methode is None:
            return _erreur(mid, METHOD_NOT_FOUND, f"méthode non servie : {meth}")
        params = msg.get("params") or {}
        if not isinstance(params, dict):
            return _erreur(mid, INVALID_PARAMS, "`params` : un objet est attendu")
        try:
            return {"jsonrpc": "2.0", "id": mid, "result": methode(params)}
        except ErreurProtocole as e:
            return _erreur(mid, e.code, str(e))
        except Exception as e:  # un défaut du code ne doit pas tuer le serveur
            log.exception("méthode %s", meth)
            return _erreur(mid, INTERNAL_ERROR, f"{type(e).__name__} : {e}")

    def servir(self, entree: Iterable[bytes], sortie: BinaryIO) -> None:
        for ligne in entree:
            if not ligne.strip():
                continue
            try:
                msg = json.loads(ligne)
            except ValueError:
                rep = _erreur(None, PARSE_ERROR, "message illisible : une ligne de JSON attendue")
            else:
                rep = self.traiter(msg)
            if rep is not None:
                sortie.write(json.dumps(rep, ensure_ascii=False).encode("utf-8") + b"\n")
                sortie.flush()


def main(argv: Optional[list[str]] = None) -> None:
    p = argparse.ArgumentParser(
        prog="juris-mcp", description="Serveur MCP sur stdio, en lecture seule, sur la base juris.")
    p.add_argument("--db", default=str(base_par_defaut()),
                   help="base SQLite (défaut : $JURIS_DB, sinon la base de référence)")
    p.add_argument("--taille-max", type=int, default=TAILLE_MAX,
                   help="caractères au plus par réponse ; au-delà, une erreur qui dit comment "
                        "resserrer (défaut : %(default)s)")
    a = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, stream=sys.stderr,
                        format="juris-mcp %(levelname)s %(message)s")
    # La sortie standard est au protocole : tout autre écrit part sur l'erreur standard.
    sortie = sys.stdout.buffer
    sys.stdout = sys.stderr
    service = Service(a.db, taille_max=a.taille_max)
    log.info("base %s", a.db)
    try:
        Serveur(service).servir(sys.stdin.buffer, sortie)
    except KeyboardInterrupt:
        pass
    finally:
        service.close()
