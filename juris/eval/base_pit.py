"""Condition (c) : la base, interrogée par `pit`, sans modèle de langue.

L'adaptateur traduit une question structurée en appels à l'API publique de
`PointInTime` (`in_force`, `undetermined`), puis la liste rendue en une des
issues du banc. Il lit en plus les `parents` des nœuds rendus pour
retrouver le texte et la section désignés : la base les stocke, une
interface sur la base les exposerait. Il n'utilise rien d'autre, et surtout
rien de la vérité.

Il est conservateur comme la base est censée l'être : si la désignation
recouvre plusieurs chroniques dans la base, ou si `pit` signale une rédaction
dont la vigueur est indéterminable, la réponse est « non déterminable ».
"""
from __future__ import annotations

import inspect
import json
from collections import defaultdict
from datetime import date
from pathlib import Path

from ..config import base_par_defaut
from ..query.pit import PointInTime
from .schemas import Question, Reponse, Resultat

DEFAULT_DB = base_par_defaut()
_BIG = 100_000


def _raw(node_id: str) -> str:
    return node_id.split(":", 1)[-1]


class BaseCondition:
    """`include_inherited` : compter comme opposable l'extension héritée du
    texte parent (rédactions historiques, décision de DATA-01). Ignoré par une
    version de `pit` qui ne connaît pas cette option.

    `read_anomalies=False` : `pit` sans lecture des fenêtres consignées
    (trous, chevauchements, bornes inversées), comme avant ACCES-03.
    `close_by_successor=True` : `pit` applique la règle R2 aux rédactions
    REMPLACE ou MODIFIE sans date de fin. Le mode figure dans le contexte de
    chaque réponse."""

    def __init__(self, db_path: Path | str = DEFAULT_DB, *, include_inherited: bool = False,
                 read_anomalies: bool = True, close_by_successor: bool = False) -> None:
        opts = {}
        if not read_anomalies:
            opts["read_anomalies"] = False
        if close_by_successor:
            opts["close_by_successor"] = True
        self.pit = PointInTime(db_path, **opts)
        supported = "include_inherited" in inspect.signature(self.pit.in_force).parameters
        self.opt = {"include_inherited": include_inherited} if supported else {}
        self.mode = ("extension_heritee_opposable" if include_inherited else "defaut") if supported \
            else "pit_sans_extension_heritee"
        if not read_anomalies:
            self.mode += "+sans_fenetres_consignees"
        if close_by_successor:
            self.mode += "+r2_remplacante"

    def _parents(self, node_id: str) -> list[str]:
        r = self.pit.store.query("SELECT parents FROM nodes WHERE node_id = ?", (node_id,))
        return json.loads(r[0]["parents"] or "[]") if r else []

    def _designated(self, node_id: str, q: Question) -> bool:
        parents = [_raw(p) for p in self._parents(node_id)]
        d = q.designation
        if not parents or parents[0] != d.texte_cid:
            return False
        level1 = set(d.section_ids[0]) if d.section_ids else set()
        tm = parents[1] if len(parents) > 1 else None
        # la base ne garde que le premier niveau de section
        return (tm in level1) if level1 else (tm is None)

    def answer(self, q: Question) -> Resultat:
        d, at = q.designation, date.fromisoformat(q.date)
        hits = [h for h in self.pit.in_force(at, idcc=d.idcc, num=d.num, limit=_BIG)
                if self._designated(h.node_id, q)]
        undet = [(h, why) for h, why in self.pit.undetermined(at, idcc=d.idcc, num=d.num, limit=_BIG)
                 if self._designated(h.node_id, q)]
        ctx = {"mode": self.mode, "hits": [_raw(h.node_id) for h in hits],
               "indetermines": [[_raw(h.node_id), why] for h, why in undet]}
        chrons = defaultdict(list)
        for h in hits:
            chrons[h.chronicle_id].append(h)

        def rep(issue, h=None, why=""):
            return Resultat(question_id=q.id, condition="c", contexte=ctx, reponse=Reponse(
                issue=issue, node_id=_raw(h.node_id) if h else None,
                debut=h.valid_start if h else None, justification=why))

        if len(chrons) > 1:
            return rep("non_determinable", why="désignation ambiguë dans la base "
                                               f"({len(chrons)} chroniques)")
        if undet:
            return rep("non_determinable", why=f"vigueur indéterminable : {undet[0][1]}")
        if not hits:
            return rep("non_en_vigueur", why="aucune rédaction en vigueur à cette date")
        if len(hits) > 1:
            return rep("non_determinable", why="plusieurs rédactions en vigueur à cette date")
        h = hits[0]
        if q.adherent:
            return rep("applicable", h, "en vigueur à la date")
        opp = {x.node_id for x in self.pit.in_force(at, idcc=d.idcc, num=d.num,
                                                    require_extension=True, limit=_BIG, **self.opt)}
        if h.node_id in opp:
            return rep("applicable", h, "étendu, extension datée antérieure")
        und2 = {x.node_id: why for x, why in self.pit.undetermined(
            at, idcc=d.idcc, num=d.num, require_extension=True, limit=_BIG, **self.opt)}
        if h.node_id in und2:
            return rep("non_determinable", h, und2[h.node_id])
        return rep("non_opposable", h, "non étendu, ou étendu après la date")

    def close(self) -> None:
        self.pit.close()
