"""Schémas du banc point-in-time : question, réponse attendue, réponse obtenue.

Une question est **structurée** : la désignation de l'article est exacte
(IDCC, texte, sections, numéro), la date et la qualité de l'employeur sont
données. Les conditions qui passent par un modèle de langue en reçoivent la
forme rédigée (`texte`) ; la condition `pit` reçoit la désignation.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

Issue = Literal["applicable", "non_opposable", "non_determinable"]
#: Une réponse peut aussi affirmer qu'aucune rédaction n'était en vigueur ;
#: la vérité ne le dit jamais (les dates sont tirées dans la vie de l'article).
IssueReponse = Literal["applicable", "non_opposable", "non_determinable", "non_en_vigueur"]

STRATES = {
    "S1_multi_redactions": "articles à plusieurs rédactions",
    "S2_cle_ambigue": "clé (IDCC, numéro) ambiguë à la date",
    "S3_extension_apres": "extension intervenue après la date (et témoins)",
    "S4_jumeaux": "jumeaux textuels inter-conventions",
    "S5_non_determinable": "cas non déterminables",
}


class Preuve(BaseModel):
    """Fichier source lu pour établir la vérité."""

    id: str
    archive: str
    path: str
    sha256: str


class Designation(BaseModel):
    idcc: str
    conteneur_titre: Optional[str]
    texte_cid: str
    texte_titre: Optional[str]
    sections: list[str] = Field(default_factory=list)          # intitulé courant par niveau
    section_ids: list[list[str]] = Field(default_factory=list)  # identifiants de chaque niveau
    num: str


class Attendu(BaseModel):
    issue: Issue
    node_id: Optional[str] = None      # rédaction en vigueur à la date, si la vérité l'établit
    debut: Optional[str] = None        # sa date d'entrée en vigueur
    raison: str
    regle: str


class Question(BaseModel):
    id: str
    strate: str
    date: str
    adherent: bool
    designation: Designation
    texte: str
    chronique: list[str]
    attendu: Attendu
    #: Réponse sous la règle du texte introducteur, pour les rédactions
    #: historiques interrogées pour un non adhérent (voir truth.py, R4).
    attendu_alt: Optional[Attendu] = None
    preuves: list[Preuve] = Field(default_factory=list)


class Reponse(BaseModel):
    """Forme commune des réponses des trois conditions."""

    issue: IssueReponse
    node_id: Optional[str] = None
    debut: Optional[str] = None
    justification: str = ""


class Resultat(BaseModel):
    question_id: str
    condition: str
    reponse: Optional[Reponse]
    erreur: Optional[str] = None
    brut: Optional[str] = None
    usage: dict = Field(default_factory=dict)
    contexte: dict = Field(default_factory=dict)       # p. ex. identifiants récupérés par le RAG
