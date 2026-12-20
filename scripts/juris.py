#!/usr/bin/env python3
"""CLI de Lexstrata.

    juris.py sync   --fond kali --limit 5 --apply
    juris.py build  --fond kali [--cookbook cookbooks/kali_idcc_v1/kali_idcc_v1.toml]
    juris.py index  [--force]
    juris.py stats  [--json]
    juris.py pit    --idcc 1090 --at 2019-03-14 [--require-extension] [--json]
                    [--sans-textes-attaches]   |  pit --code LEGITEXT000006072050 --num L1225-8
                    |  pit --code LEGITEXT000006069577 --num 209 --at 2022-06-30
                           --fait-generateur exercice_clos:2021-12-31
    juris.py recherche "période d'essai" --at 2019-03-14 --idcc 1090 [--json]
    juris.py lire   KALIARTI000005845335 [--at 2003-01-01] [--json]
    juris.py timeline --idcc 1090 --num 12 [--json]  |  timeline --node KALIARTI000005845335
    juris.py articulation regime --at 2020-01-01 [--json]
    juris.py articulation chaine --at 2020-01-01 --idcc 3043 --matiere L2253-1:7 [--json --court]
                                 |  chaine … --article L3121-44  |  … --article L912-1 --code LEGITEXT000006073189
    juris.py articulation mesure --at 2020-01-01 [--idcc 3043]
    juris.py accords --siret 77568907800019 --at 2024-06-30 [--theme 041] [--json]
                     |  accords --siren 775689078 --at 2024-06-30   (ACCO, DATA-12)
    juris.py measure

Les commandes de lecture (stats, pit, recherche, lire, timeline, articulation,
measure) ouvrent la base en lecture seule et ne l'écrivent jamais. `--json`
écrit un modèle de `juris/query/sorties.py` (de `articulation_sorties.py`
pour l'articulation), décompte des non déterminables compris ; une erreur
s'écrit alors `{"erreur": …}`, code de sortie 2.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from juris.config import base_par_defaut  # noqa: E402
from juris.corpus.dila import Mirror  # noqa: E402
from juris.cookbook.declaration import load as load_cookbook  # noqa: E402
from juris.cookbook.run import build  # noqa: E402
from juris.cookbook.store import Store  # noqa: E402
from juris.eval.confusability import measure  # noqa: E402
from juris.query import fts  # noqa: E402
from juris.query.articulation import _texte_chaine, _texte_regime  # noqa: E402
from juris.query.articulation_sorties import (  # noqa: E402
    LIMITE_ARTICULATION,
    serialiser_articulation,
)
from juris.query.fait_generateur import NATURES, FaitGenerateur  # noqa: E402
from juris.query.lecture import Lecture  # noqa: E402
from juris.query.pit import UNDETERMINED, PointInTime  # noqa: E402
from juris.query.sorties import serialiser  # noqa: E402
from juris.schemas.common import Fond  # noqa: E402

DEFAULT_DB = base_par_defaut()


def _d(s: str) -> date:
    return datetime.strptime(s, "%Y-%m-%d").date()


def cmd_sync(a):
    m = Mirror()
    arcs = m.sync(
        Fond(a.fond),
        since=_d(a.since) if a.since else None,
        include_global=a.include_global,
        limit=a.limit,
        dry_run=not a.apply,
    )
    verb = "téléchargées" if a.apply else "à télécharger (--apply pour le faire)"
    print(f"{len(arcs)} archive(s) {verb}")
    for x in arcs:
        print(f"  {x.kind:6} {x.name}")


def cmd_build(a):
    out = build(
        cookbook=load_cookbook(a.cookbook) if a.cookbook else None,
        fond=Fond(a.fond) if a.fond else None,
        db_path=a.db, force=a.force,
    )
    print(json.dumps(out, indent=2, ensure_ascii=False, default=str))


def cmd_index(a):
    s = Store(a.db)
    print(json.dumps(fts.indexer(s, force=a.force), indent=2, ensure_ascii=False))
    s.close()


def cmd_stats(a):
    if a.json:
        lec = Lecture(a.db)
        _out(lec.etat_de_la_base())
        lec.close()
        return
    s = Store(a.db, readonly=True)
    print(json.dumps(s.stats(), indent=2, ensure_ascii=False))
    s.close()


def _n(v: int) -> str:
    return f"{v:,}".replace(",", " ")


def _out(model, a=None) -> None:
    """JSON compact (pour un modèle ; `| jq` pour le lire) ; `--court` allège les listes."""
    print(serialiser(model, court=bool(getattr(a, "court", False))))


def cmd_pit(a):
    # Le fait générateur (DATA-16) : lu avant tout, une forme illisible est une erreur.
    fait = FaitGenerateur.lire(a.fait_generateur) if a.fait_generateur else None
    if a.json:
        lec = _lecture(a)
        kw = {"fait_generateur": fait} if fait else {}
        _out(lec.norme_a_date(
            _d(a.at), idcc=a.idcc, code=a.code, num=a.num, contient=a.contains,
            opposable_branche=a.require_extension, inclut_extension_heritee=a.include_inherited,
            limite=a.limit, texte=a.text, fond=_fond(a), textes_attaches=_attaches(a), **kw), a)
        lec.close()
        return
    q = _pit(a)
    at = _d(a.at)
    code = Lecture(q)._code(a.idcc, a.code)
    filters = dict(idcc=a.idcc, num=a.num, contains=a.contains,
                   fond=None if code else _fond(a), code=code, textes_attaches=_attaches(a))
    inherited = a.require_extension and a.include_inherited
    hits = q.in_force(at, require_extension=a.require_extension,
                      include_inherited=inherited, limit=a.limit, **filters)
    c = q.census(at, **filters)
    total = c.in_force - c.overlapping
    if a.require_extension:
        total = c.opposable + (c.inherited if inherited else 0)
    print(f"{_n(total)} article(s) en vigueur au {a.at}"
          + (" et opposable(s) à toute la branche" if a.require_extension else "")
          + (f", dont {_n(c.inherited)} par extension héritée du texte"
             if inherited and c.inherited else "")
          + (f" — {len(hits)} affiché(s)" if len(hits) < total else ""))
    if c.by_rattachement.get("texte_attache"):
        print(f"  · dont {_n(c.by_rattachement['texte_attache'])} en vigueur par un texte "
              f"attaché à l'IDCC {a.idcc} (sans désigner la convention ; listés après les "
              "siens, --sans-textes-attaches pour les écarter)")
    memo: dict = {}
    for h in hits:
        print("  " + h.cite())
        if h.rattachement:
            print("    " + _lien(h).strip())
        if (h.fond or "").lower() == "legi":       # DATA-22 : le NOTA, à la date
            for line in _pas_encore_texte(q.pas_encore_applicable(h.node_id, at), h.provenance):
                print(line)
        if fait:
            cle = h.chronicle_id or h.node_id
            if cle not in memo:
                memo[cle] = q.application_au_fait(h.node_id, fait)
            for line in _au_fait_texte(memo[cle], h.node_id):
                print(line)
        if a.text and h.text:
            print("      " + " ".join(h.text.split())[:300])

    # Ce que la liste ne montre pas. Écarté pour une raison connue : une
    # ligne d'information. Non déterminable : un avertissement, toujours.
    opp = c.by_opposability
    if a.require_extension:
        known = []
        if opp.get("etendu_apres"):
            known.append(f"{_n(opp['etendu_apres'])} étendu(s) après cette date")
        if opp.get("non_etendu"):
            known.append(f"{_n(opp['non_etendu'])} non étendu(s)")
        if known:
            print("  · en vigueur mais non opposables à toute la branche, écartés : "
                  + ", ".join(known))
        # Issue distincte (décision 0004) : ni opposable confirmé, ni silence.
        if c.inherited and not inherited:
            print(f"  ~ {_n(c.inherited)} en vigueur, non listé(s) : "
                  f"{UNDETERMINED['extension_heritee']} — --include-inherited pour les lister")
        for k in ("extension_non_datee", "extension_non_renseignee"):
            if opp.get(k):
                print(f"  ⚠ {_n(opp[k])} en vigueur, non listé(s) : {UNDETERMINED[k]}")
    if c.undetermined_validity:
        print(f"  ⚠ {_n(c.undetermined_validity)} non listé(s) : "
              f"{UNDETERMINED['validite_indeterminee']}")
    # Fenêtres consignées (ACCES-03) : un trou compte une fois par paire.
    for k, v in c.by_interval.items():
        if v:
            print(f"  ⚠ {_n(v)} non listé(s) : {UNDETERMINED[k]}")
    if q.read_anomalies and not q.has_interval_anomalies():
        print("  ⚠ base sans trous ni chevauchements consignés (étage 3 de DATA-06 non "
              "rejoué) : non comptés ici ; rejouer `juris.py build`")
    if a.idcc:
        # Ce que --idcc ne voit pas (DATA-05) : rendu depuis la même réponse
        # que --json, sans liste d'articles (`limite=0`).
        hors = Lecture(q).norme_a_date(at, idcc=a.idcc, contient=a.contains,
                                       limite=0, fond=_fond(a),
                                       textes_attaches=_attaches(a)).hors_convention
        for line in _hors_texte(hors, a.idcc, a.at):
            print(line)
    if a.show_undetermined:
        rows = q.undetermined(at, require_extension=a.require_extension,
                              include_inherited=inherited, limit=a.limit, **filters)
        if rows:
            print("  ── non déterminables")
        for h, why in rows:
            print(f"  ? {h.cite()}  [{why}]")
            if (h.fond or "").lower() == "legi":   # DATA-22 : en vigueur (chevauchement…)
                for line in _pas_encore_texte(q.pas_encore_applicable(h.node_id, at),
                                              h.provenance):
                    print(line)
    q.close()


def _pas_encore_texte(x, prov=None) -> list[str]:
    """Lignes « en vigueur, pas encore applicable » (DATA-22, décision 0032), depuis
    `PasEncoreApplicable` : la date que fixe le NOTA, sa phrase, la provenance de la
    rédaction. Un avertissement : la rédaction reste listée."""
    if x is None:
        return []
    out = [f"    ⚠ en vigueur, pas encore applicable : application au {x.date_application} "
           "d'après son NOTA" + (f" (faits : {x.objet})" if x.objet else ""),
           "      « " + x.extrait[:400] + (" … »" if len(x.extrait) > 400 else " »")]
    if prov:
        p = prov if isinstance(prov, dict) else prov.model_dump()
        out.append(f"      provenance : {p.get('archive')} · {p.get('path_in_archive')} · "
                   f"sha256 {p.get('sha256')}")
    return out


def _au_fait_texte(x, node_id: str) -> list[str]:
    """Lignes « au fait », rendues depuis le modèle `ApplicationAuFait` (DATA-16)."""
    if x is None:
        return []
    qui = ("cette rédaction" if x.redaction == node_id
           else (x.redaction or "aucune rédaction"))
    tete = {"nota": "par son NOTA", "vigueur": "en vigueur à la date du fait",
            "survie": "survie de l'ancienne règle", "aucune": "aucune ne s'applique",
            "non_determinable": f"NON DÉTERMINABLE ({x.motif})"}[x.issue]
    out = [f"    ↳ au fait {x.fait.ecrit()} : {qui if x.issue != 'aucune' else ''}"
           .rstrip() + f" — {tete}", "      " + x.explication[:400]]
    for r in x.reserves:
        out.append("      réserve non évaluée : " + r[:200])
    return out


def _hors_texte(h, idcc: str, at: str, *, quoi: str = "en vigueur") -> list[str]:
    """Lignes « hors convention », rendues depuis le modèle `HorsConvention`.

    Les accords liés par brochure sont listés à part des articles, jamais
    mêlés : ni rattachés à la convention, ni présumés applicables (décision
    0005)."""
    out = [f"  · hors convention (sans IDCC), {quoi} au {at} : "
           f"{_n(h.articles_en_vigueur)} article(s), invisibles de --idcc (décision 0005)"]
    if h.accords_lies_par_brochure is None:
        out.append("  ⚠ accords liés par brochure non calculés : base sans brochures des "
                   "conteneurs ; rejouer `juris.py build --fond kali --force`")
        return out
    liste = h.accords_lies_par_brochure
    out.append(f"  · {len(liste)} accord(s) hors convention partagent une brochure JO avec "
               f"l'IDCC {idcc}" + (" — à examiner, pas présumés applicables :" if liste else ""))
    for x in liste:
        titre = x.titre or "?"
        titre = titre if len(titre) <= 100 else titre[:99] + "…"
        out.append(f"      {titre} · brochure {x.brochure} · "
                   f"{_n(x.articles_en_vigueur or 0)} article(s) en vigueur · {x.node_id}")
    out.append(f"  · {_n(h.accords_non_situes)} accord(s) hors convention en vigueur qu'aucune "
               "brochure ne situe (dont les accords nationaux interprofessionnels)")
    return out


def _decompte_texte(d) -> list[str]:
    """Lignes de décompte, rendues depuis le modèle `Decompte`."""
    out = []
    if d.ecartes_raison_connue and any(d.ecartes_raison_connue.values()):
        out.append("  · en vigueur mais non opposables à toute la branche, écartés : " + ", ".join(
            f"{_n(v)} {k.replace('_', ' ')}" for k, v in d.ecartes_raison_connue.items() if v))
    for k, v in d.non_determinables.items():
        if v:
            out.append(f"  ⚠ {_n(v)} non listé(s) : {d.libelles[k]}")
    return out


def cmd_recherche(a):
    lec = _lecture(a)
    r = lec.rechercher(
        a.requete, _d(a.at), idcc=a.idcc, code=a.code, num=a.num, champ=a.champ,
        opposable_branche=a.require_extension, inclut_extension_heritee=a.include_inherited,
        limite=a.limit, texte=a.text, fond=_fond(a), textes_attaches=_attaches(a))
    lec.close()
    if a.json:
        _out(r, a)
        return
    e, d = r.entonnoir, r.decompte
    print(f"« {a.requete} » → {r.filtres.expression_fts}")
    etapes = [f"{_n(e.texte_seul)} rédaction(s) répondent au texte"]
    if e.apres_fonds is not None:
        etapes.append(f"{_n(e.apres_fonds)} dans le fonds {r.filtres.fond}")
    if e.apres_idcc_et_numero is not None:
        etapes.append(f"{_n(e.apres_idcc_et_numero)} sous les filtres "
                      + ("code" if r.filtres.code else "IDCC") + "/numéro")
    etapes.append(f"{_n(e.en_vigueur_a_la_date)} en vigueur au {a.at}")
    if d.opposable_branche:
        etapes.append(f"{_n(e.retenus)} opposable(s) à toute la branche")
    print("  " + " → ".join(etapes) + (f" — {d.affiches} affiché(s)" if d.affiches < d.retenus else ""))
    for i, x in enumerate(r.articles, 1):
        print(f"  {i:2}. {x.citation}")
        if x.rattachement:
            print("      " + _lien(x).strip())
        print(f"      {x.extrait}")
        if x.a_la_date:                            # DATA-22
            for line in _pas_encore_texte(x.a_la_date.pas_encore_applicable, x.provenance):
                print("  " + line)
    for line in _decompte_texte(d):
        print(line)
    if r.hors_convention:
        for line in _hors_texte(r.hors_convention, a.idcc, a.at,
                                quoi="répondant au texte et en vigueur"):
            print(line)


def cmd_lire(a):
    lec = _lecture(a)
    r = lec.lire_article(a.node_id, at=_d(a.at) if a.at else None)
    lec.close()
    if a.json:
        _out(r)
        return
    if not r.trouve:
        print(f"aucun nœud d'identifiant {a.node_id}")
        sys.exit(1)
    x = r.article
    print(x.citation)
    if x.a_la_date:
        print(f"  au {x.a_la_date.date} : {x.a_la_date.explication}")
        for line in _pas_encore_texte(x.a_la_date.pas_encore_applicable):   # DATA-22
            print(line[2:])
    print("  chemin : " + " › ".join(x.chemin))
    if x.niveau or x.territoire:
        print(f"  niveau : {x.niveau or '?'} · territoire : {x.territoire or '?'}")
    for r_ in x.rattachements or []:
        cible = r_.idcc and f"IDCC {r_.idcc}" or r_.code or "hors convention"
        print(f"  rattachement {r_.type} : {cible}"
              + (f" · {r_.conteneur}" if r_.conteneur else "")
              + (f" · « {r_.rubrique} » {r_.texte}" if r_.texte else "")
              + (f" · brochure {r_.brochure}" if r_.brochure else "")
              + f" · origine {r_.origine}"
              + ("" if r_.critere_application else " · éditorial, pas un critère d'application"))
    if x.provenance:
        p = x.provenance
        print(f"  provenance : {p.archive} · {p.path_in_archive} · sha256 {p.sha256}")
    for an in x.anomalies:
        print(f"  ⚠ anomalie de la source : {an.brut}")
    print("  texte :")
    for para in (x.texte or "(sans texte)").split("\n"):
        if para.strip():
            print("     " + para.strip())
    print(f"  chronique ({len(r.chronique)} rédaction(s)) :")
    for c in r.chronique:
        print(("   → " if c.node_id == x.node_id else "     ") + c.citation)
    for w in r.avertissements:
        print(f"  ⚠ {w}")
    if r.decompte.trous or r.decompte.chevauchements:
        print(f"  ⚠ chronique : {r.decompte.trous} trou(s), "
              f"{r.decompte.chevauchements} chevauchement(s) entre rédactions consécutives")


def cmd_timeline(a):
    if a.json or a.node or a.at or not a.idcc:
        lec = _lecture(a)
        r = lec.historique_article(idcc=a.idcc, code=a.code, num=a.num, node_id=a.node,
                                   max_chroniques=a.max_chronicles,
                                   at=_d(a.at) if a.at else None, fond=_fond(a),
                                   textes_attaches=_attaches(a))
        lec.close()
        if a.json:
            _out(r, a)
            return
        for ch in r.chroniques:
            print(f"  ── chronique {ch.chronique} ({len(ch.redactions)} rédaction(s))")
            for h in ch.redactions:
                print("     " + h.citation
                      + (f"  [au {a.at} : {h.a_la_date.vigueur}]" if h.a_la_date else "")
                      + _lien(h))
        for e in r.ecarts:
            print(f"  ⚠ {e.type} : {e.chronique} : {e.fin_precedente} → {e.debut_suivante}"
                  + (f" ({' / '.join(e.redactions)})" if e.redactions else ""))
        for w in r.avertissements:
            print(f"  ⚠ {w}")
        return
    if not (a.idcc and a.num):
        raise ValueError("timeline : --node, ou --idcc et --num")
    q = _pit(a)
    Lecture(q)._code(a.idcc, a.code)              # --idcc et --code : l'un ou l'autre
    groups = q.chronicles_under(idcc=a.idcc, num=a.num, fond=_fond(a),
                                textes_attaches=_attaches(a))
    total = sum(len(v) for v in groups.values())
    print(f"IDCC {a.idcc}, articles numérotés « {a.num} » : {total} nœud(s), "
          f"{len(groups)} chronique(s) distincte(s)")
    if len(groups) > 1:
        print("  ⚠ la clé (convention, numéro) regroupe ici plusieurs articles "
              "différents : une chronologie construite sur cette clé serait fausse.")
    for chron, hits in list(groups.items())[: a.max_chronicles]:
        print(f"  ── chronique {chron} ({len(hits)} rédaction(s))")
        for h in hits:
            print("     " + h.cite() + _lien(h))
    for kind, where in q.gaps(idcc=a.idcc, num=a.num, textes_attaches=_attaches(a)):
        print(f"  ⚠ {kind} : {where}")
    q.close()


def cmd_articulation(a):
    """Articulation loi, branche, entreprise (DATA-11, ACCES-04) : régime à une
    date, chaîne pour une convention, mesure du rattachement. `--json` écrit ce
    que rendent les outils MCP `regime_articulation` et `articulation_a_date`,
    à l'octet près."""
    lec = _lecture(a)
    try:
        if a.quoi == "regime":
            r = lec.regime_articulation(_d(a.at))
            print(serialiser_articulation(r) if a.json else "\n".join(_texte_regime(r.regime)))
        elif a.quoi == "chaine":
            c = lec.articulation(_d(a.at), a.idcc, matiere=a.matiere, article=a.article,
                                 code=a.code, limite=a.limit, textes_attaches=_attaches(a),
                                 siret=a.siret, siren=a.siren)
            if a.json:
                print(serialiser_articulation(c, court=a.court))
            else:
                print("\n".join(_texte_chaine(c, a.limit) + _texte_entreprise(c)))
        else:
            # La mesure du §2.8 de docs/02 : environ une minute par date sur le fonds ;
            # `--idcc` pour une convention d'abord.
            print(json.dumps(lec.mesure_articulation([_d(x) for x in a.at], idcc=a.idcc,
                                                     sans_idcc=a.sans_idcc),
                             ensure_ascii=False, indent=1))
    finally:
        lec.close()


def _texte_entreprise(c) -> list[str]:
    """Le niveau entreprise de la chaîne (ACCES-05), s'il est demandé."""
    n = c.entreprise
    if n is None:
        return []
    d = n.decompte
    qui = f"SIRET {n.siret}" if n.siret else f"SIREN {n.siren}"
    out = [f"  entreprise ({qui}) : {d.rapportes} accord(s) rapporté(s) à la matière sur "
           f"{d.retenus} conclus à la date (sans thème {d.sans_theme}, « Autre » seul "
           f"{d.autre_seul}, autres thèmes {d.autres_themes}) ; thèmes ACCO {n.themes_acco}"]
    for x in n.accords:
        out.append(f"    {x.node_id} {x.nature} IDCC {x.idcc or '—'} [{x.a_la_date.situation}] "
                   f"{(x.titre or '')[:70]} · {x.statut}")
    return out


def cmd_accords(a):
    """Accords d'un employeur à une date (ACCO, DATA-12) : métadonnées seules, jamais
    « en vigueur ». Module à part (`juris/query/acco.py`), lecture seule."""
    from juris.query.acco import Accords, texte
    acc = Accords(a.db)
    try:
        rep = acc.accords_employeur(_d(a.at), siret=a.siret, siren=a.siren, theme=a.theme,
                                    limite=a.limit)
    finally:
        acc.close()
    print(rep.model_dump_json() if a.json else texte(rep))


def cmd_measure(a):
    print(measure(a.db, threshold=a.threshold, limit=a.limit).render())


_COURT = ("avec --json : sans provenance, parents ni citation dans les listes "
          "(lire <node_id> les donne)")


def _options_lecture(s, *, fond: bool = True) -> None:
    """Options de lecture communes aux commandes qui qualifient une date (ACCES-03)."""
    if fond:
        s.add_argument("--fond", default="kali",
                       help="fonds interrogé (défaut kali ; legi depuis DATA-08 ; tous)")
    s.add_argument("--ignore-anomalies", action="store_true",
                   help="ne pas lire les trous, chevauchements et bornes inversées consignés "
                        "(réponses d'avant ACCES-03)")
    s.add_argument("--close-by-successor", action="store_true",
                   help="règle R2 : rédaction REMPLACE/MODIFIE sans fin close par l'entrée "
                        "en vigueur de la suivante (non appliquée par défaut)")


def _options_rattachement(s) -> None:
    """Champ d'application (DATA-10) : un code LEGI, et les textes attachés sous `--idcc`."""
    s.add_argument("--code", help="code LEGI (LEGITEXT…, p. ex. LEGITEXT000006072050 pour le "
                                  "Code du travail) ; exclusif de --idcc, ignore --fond")
    s.add_argument("--sans-textes-attaches", action="store_true",
                   help="sous --idcc : ne pas lister les articles dont le texte figure dans le "
                        "conteneur de la convention sans qu'ils la désignent (rattachement "
                        "texte_attache, listés par défaut)")


def _fond(a) -> Optional[str]:
    f = getattr(a, "fond", "kali")
    return None if f in (None, "", "tous") else f


def _attaches(a) -> bool:
    return not getattr(a, "sans_textes_attaches", False)


def _lien(x) -> str:
    """Suffixe d'une ligne d'article qui répond à --idcc par un texte attaché."""
    r = getattr(x, "rattachement", None)
    if not r:
        return ""
    r = r if isinstance(r, dict) else r.model_dump()
    return (f"  ↳ texte attaché : listé sous l'IDCC {r['idcc']} (« {r['rubrique'] or '?'} »), "
            f"{r['texte']}")


def _lecture(a) -> Lecture:
    return Lecture(a.db, fenetres_consignees=not a.ignore_anomalies,
                   clore_par_remplacante=a.close_by_successor)


def _pit(a) -> PointInTime:
    return PointInTime(a.db, read_anomalies=not a.ignore_anomalies,
                       close_by_successor=a.close_by_successor)


def main() -> None:
    p = argparse.ArgumentParser(prog="juris", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--db", default=str(DEFAULT_DB))
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("sync", help="miroir DILA (deltas par défaut)")
    s.add_argument("--fond", default="kali")
    s.add_argument("--since")
    s.add_argument("--limit", type=int)
    s.add_argument("--include-global", action="store_true")
    s.add_argument("--apply", action="store_true", help="télécharge réellement")
    s.set_defaults(func=cmd_sync)

    s = sub.add_parser("build", help="rejoue les archives locales dans la base")
    s.add_argument("--fond", help="fonds ; sa déclaration est cherchée sous cookbooks/ "
                                  "(défaut : kali)")
    s.add_argument("--cookbook", help="chemin d'une déclaration .toml, à la place de --fond")
    s.add_argument("--force", action="store_true")
    s.set_defaults(func=cmd_build)

    s = sub.add_parser("index", help="index plein texte des articles, seul (écrit la base)")
    s.add_argument("--force", action="store_true", help="reconstruire depuis zéro")
    s.set_defaults(func=cmd_index)

    s = sub.add_parser("stats", help="état de la base")
    s.add_argument("--json", action="store_true",
                   help="état typé : dernière archive, statistiques, index plein texte")
    s.set_defaults(func=cmd_stats)

    s = sub.add_parser("pit", help="articles en vigueur à une date")
    s.add_argument("--at", required=True)
    s.add_argument("--idcc")
    s.add_argument("--num")
    s.add_argument("--contains")
    s.add_argument("--require-extension", action="store_true",
                   help="ne lister que l'opposable à toute la branche à cette date "
                        "(extension datée et antérieure)")
    s.add_argument("--include-inherited", action="store_true",
                   help="avec --require-extension : lister aussi les rédactions historiques "
                        "dont l'extension, datée et antérieure, est héritée du texte parent")
    s.add_argument("--show-undetermined", action="store_true",
                   help="lister aussi les articles sur lesquels la base ne peut conclure")
    s.add_argument("--limit", type=int, default=20)
    s.add_argument("--text", action="store_true")
    s.add_argument("--json", action="store_true",
                   help="réponse typée : articles, non déterminables, décompte")
    s.add_argument("--court", action="store_true", help=_COURT)
    s.add_argument("--fait-generateur", metavar="NATURE:DATE",
                   help="fait daté auquel rattacher l'application (DATA-16) : nature parmi "
                        + ", ".join(NATURES) + " ; date AAAA-MM-JJ, ou AAAA pour une imposition ; "
                        "« exercice:OUVERTURE/CLÔTURE ». Chaque rédaction listée dit celle de sa "
                        "chronique qui s'applique au fait (NOTA, sinon vigueur à sa date)")
    _options_lecture(s)
    _options_rattachement(s)
    s.set_defaults(func=cmd_pit)

    s = sub.add_parser("recherche", help="recherche plein texte après les filtres exacts")
    s.add_argument("requete", help="mots (tous requis), \"expression exacte\", préfixe*, OU")
    s.add_argument("--at", required=True)
    s.add_argument("--idcc")
    s.add_argument("--num")
    s.add_argument("--champ", choices=fts.COLONNES,
                   help="chercher dans le corps (texte) ou les titres seulement")
    s.add_argument("--require-extension", action="store_true")
    s.add_argument("--include-inherited", action="store_true")
    s.add_argument("--limit", type=int, default=10)
    s.add_argument("--text", action="store_true", help="texte intégral des articles")
    s.add_argument("--json", action="store_true")
    s.add_argument("--court", action="store_true", help=_COURT)
    _options_lecture(s)
    _options_rattachement(s)
    s.set_defaults(func=cmd_recherche)

    s = sub.add_parser("lire", help="un article par son identifiant : texte, provenance, "
                                    "anomalies, chronique")
    s.add_argument("node_id", help="kali_arti:KALIARTI… ou KALIARTI…")
    s.add_argument("--at", help="qualifier la rédaction à cette date")
    s.add_argument("--json", action="store_true")
    _options_lecture(s, fond=False)
    s.set_defaults(func=cmd_lire)

    s = sub.add_parser("timeline", help="rédactions successives d'un article")
    s.add_argument("--idcc")
    s.add_argument("--num")
    s.add_argument("--node", help="chronique de cet article, à la place de --idcc/--num")
    s.add_argument("--at", help="qualifier chaque rédaction à cette date")
    s.add_argument("--max-chronicles", type=int, default=4)
    s.add_argument("--json", action="store_true")
    s.add_argument("--court", action="store_true", help=_COURT)
    _options_lecture(s)
    _options_rattachement(s)
    s.set_defaults(func=cmd_timeline)

    s = sub.add_parser("articulation", help="articulation loi, branche, entreprise à une date "
                                            "(L. 2253-1 à 3) : régime, chaîne, mesure")
    sous = s.add_subparsers(dest="quoi", required=True)
    r = sous.add_parser("regime", help="articles d'articulation en vigueur, lus en blocs")
    r.add_argument("--at", "--date", dest="at", required=True)
    r.add_argument("--json", action="store_true")
    _options_lecture(r, fond=False)
    r.set_defaults(func=cmd_articulation)
    r = sous.add_parser("chaine", help="loi, bloc, branche rattachée, clauses, accords liés, "
                                       "décompte, pour une convention")
    r.add_argument("--at", "--date", dest="at", required=True)
    r.add_argument("--idcc", required=True)
    g = r.add_mutually_exclusive_group(required=True)
    g.add_argument("--matiere", help="clé à la date (L2253-1:7) ou thème (cdd_ctt) ; "
                                     "`articulation regime` les liste")
    g.add_argument("--article", help="article de code (L3121-44), du Code du travail par défaut")
    r.add_argument("--code", help="avec --article : LEGITEXT… d'un autre code "
                                  "(LEGITEXT000006073189 pour L912-1 de la sécurité sociale)")
    r.add_argument("--limit", type=int, default=LIMITE_ARTICULATION,
                   help="articles listés au plus dans la branche, autant dans les clauses, "
                        "autant sous les accords hors convention ; jamais le décompte "
                        "(défaut : %(default)s)")
    r.add_argument("--json", action="store_true")
    r.add_argument("--court", action="store_true",
                   help="avec --json : régime sans ses blocs, provenance omise des listes")
    r.add_argument("--sans-textes-attaches", action="store_true",
                   help="ne pas compter les articles dont le texte figure dans le conteneur de "
                        "la convention sans qu'ils la désignent (texte_attache)")
    g = r.add_mutually_exclusive_group()
    g.add_argument("--siret", help="niveau entreprise (ACCO) : accords de cet établissement "
                                   "dont un thème se rapporte à la matière, un indice")
    g.add_argument("--siren", help="niveau entreprise (ACCO) : de même, tous les établissements")
    _options_lecture(r, fond=False)
    r.set_defaults(func=cmd_articulation)
    r = sous.add_parser("mesure", help="couverture du rattachement (§2.8 de docs/02), JSON")
    r.add_argument("--at", "--date", dest="at", action="append", required=True,
                   help="répétable ; environ une minute par date sur le fonds")
    g = r.add_mutually_exclusive_group()
    g.add_argument("--idcc", help="une convention (essai avant le fonds)")
    g.add_argument("--sans-idcc", action="store_true", help="les accords hors convention")
    _options_lecture(r, fond=False)
    r.set_defaults(func=cmd_articulation)

    s = sub.add_parser("accords", help="accords d'entreprise d'un employeur à une date (ACCO, "
                                       "métadonnées seules ; statut jamais « en vigueur »)")
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--siret", help="établissement de dépôt (14 chiffres)")
    g.add_argument("--siren", help="entreprise, tous ses établissements (9 chiffres)")
    s.add_argument("--at", "--date", dest="at", required=True)
    s.add_argument("--theme", help="code de thème (THEMES/THEME/CODE), p. ex. 041")
    s.add_argument("--limit", type=int, default=50,
                   help="accords listés au plus ; jamais le décompte (défaut : %(default)s)")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_accords)

    s = sub.add_parser("measure", help="mesure de confusabilité du corpus")
    s.add_argument("--threshold", type=float, default=0.85)
    s.add_argument("--limit", type=int)
    s.set_defaults(func=cmd_measure)

    a = p.parse_args()
    try:
        a.func(a)
    except (FileNotFoundError, ValueError, PermissionError, fts.IndexAbsent,
            sqlite3.OperationalError) as e:
        # Une erreur lisible plutôt qu'une trace : base absente, filtre non
        # servi, requête vide, index absent. Jamais de réponse partielle.
        if getattr(a, "json", False):
            print(json.dumps({"erreur": str(e), "type": type(e).__name__}, ensure_ascii=False))
        else:
            print(f"erreur : {e}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
