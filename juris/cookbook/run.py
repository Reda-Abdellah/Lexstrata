"""Orchestrateur : rejoue les archives dans l'ordre, alimente la base.

Le rejeu est **ordonné et idempotent**. Ordonné parce qu'un delta du 16
novembre n'a de sens qu'après celui du 15 : la base est le résultat de
l'application successive des événements, pas d'un agrégat. Idempotent parce
qu'une archive déjà rejouée est sautée — c'est la table `archives` qui le
garantit, pas une convention de nommage de fichiers.

L'idempotence se lit **par archive et par unité du périmètre** (DATA-14).
Un parseur qui déclare un périmètre (`LegiParser.perimetre` : les textes
LEGI) le voit consigné, archive par archive (`archives.perimetre`). Élargir
la déclaration (ajouter la sécurité sociale au Code du travail) relit chaque
archive pour les seules unités qui y manquent, dans l'ordre de rejeu, sans
`--force` ; le rejeu suivant ne fait rien. Une base antérieure, où le
périmètre n'est pas consigné, est lue comme ayant rejoué les textes dont
elle porte le nœud (`Store.unites_en_base`) : à déclaration inchangée, rien
n'est rejoué, comme avant. Un fonds sans périmètre (KALI) garde
l'idempotence par archive.

Conséquence : `juris-build` peut tourner tous les jours en cron sans
précaution. Il ne fait du travail que s'il y a du nouveau, et le journal
`changelog` raconte exactement ce qui a bougé.

Ce qui est rejoué et mesuré vient de la déclaration du cookbook
(`cookbooks/<nom>/<nom>.toml`, voir `declaration.py`) : le parseur, les
étages appliqués à la base, et les seuils rapportés en fin de build.

Un fonds peut avoir plusieurs déclarations **sœurs** (DATA-15, décision
0024 : sur LEGI, les codes sociaux et les codes fiscaux). Chacune déclare son
périmètre, et les périmètres sont disjoints. `build --fond legi` les rejoue
ensemble : une seule passe par archive, où chaque parseur lit les fichiers de
son périmètre ; l'idempotence se lit sur l'union des périmètres, unité par
unité, comme pour une seule déclaration ; un étage de base que deux sœurs
déclarent à l'identique (chroniques, renvois) s'applique une fois ; les
seuils de chacune se mesurent sur son périmètre.

Les **listes de suppression** des deltas (DATA-17, décision 0027,
`suppressions.py`) sont lues dans la même passe que les fichiers, et
appliquées après eux, archive par archive : le nœud désigné quitte `nodes`,
sa ligne est gardée dans `suppressions`, le journal reçoit `deleted`. Elles
valent pour tout le fonds, quelle que soit la déclaration rejouée. Une
archive rejouée avant DATA-17 (`archives.suppressions` à `NULL`) voit ses
listes lues seules au build suivant, sans `--force` ; puis plus jamais.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from pathlib import Path
from typing import Iterable, Optional, Sequence

from ..corpus.dila import Archive, Mirror
from ..query import fts
from ..schemas.common import Fond, Provenance
from . import suppressions as supp
from .declaration import Cookbook, Stage, declarations
from .store import Store


def _soeurs(cookbooks: Sequence[Cookbook]) -> Optional[tuple[str, ...]]:
    """Le périmètre commun de déclarations sœurs : l'union, dans l'ordre déclaré.

    Une déclaration seule peut ne pas avoir de périmètre (KALI, `None`). Des
    sœurs en ont chacune un, et aucune unité n'est déclarée deux fois : deux
    parseurs qui liraient le même texte écriraient deux fois les mêmes nœuds,
    et l'idempotence ne saurait plus lequel l'a lu.
    """
    fonds = {cb.fond for cb in cookbooks}
    if len(fonds) != 1:
        raise ValueError("déclarations de fonds différents : "
                         + ", ".join(f"{cb.cookbook.name} ({cb.fond.value})" for cb in cookbooks))
    noms = [cb.cookbook.name for cb in cookbooks]
    if len(set(noms)) != len(noms):
        raise ValueError(f"déclaration nommée deux fois : {noms}")
    if len(cookbooks) == 1:
        return cookbooks[0].perimetre
    sans = [cb.cookbook.name for cb in cookbooks if cb.perimetre is None]
    if sans:
        raise ValueError(f"déclarations sœurs sans périmètre déclaré : {', '.join(sans)}")
    vus: dict[str, str] = {}
    for cb in cookbooks:
        for u in cb.perimetre:
            if u in vus:
                raise ValueError(f"{u} déclaré par {vus[u]} et par {cb.cookbook.name}")
            vus[u] = cb.cookbook.name
    return tuple(vus)


def _etages_de_base(cookbooks: Sequence[Cookbook]) -> list[tuple[Cookbook, Stage]]:
    """Les étages `store` des sœurs, un appel identique (même `call`, mêmes
    `params`) une seule fois, dans l'ordre de leurs identifiants."""
    vus: set[tuple[str, str]] = set()
    out: list[tuple[int, int, Cookbook, Stage]] = []
    for i, cb in enumerate(cookbooks):
        for s in cb.store_stages():
            cle = (s.call or "", json.dumps(s.params, sort_keys=True))
            if cle not in vus:
                vus.add(cle)
                out.append((s.id, i, cb, s))
    return [(cb, s) for _, _, cb, s in sorted(out, key=lambda t: (t[0], t[1]))]


def _archives_locales(mirror: Mirror, fond: Fond) -> list[Archive]:
    """Les archives d'un fonds à rejouer, dans l'ordre. ACCO (DATA-12) se lit
    aussi par le préfixe XML d'une archive, que le registre du miroir ignore :
    l'instantané de 63,3 Go n'est jamais téléchargé, ses métadonnées tiennent
    dans ses 69,8 premiers Mo (§7.1 de `docs/03`)."""
    if fond is Fond.ACCO:
        from ..corpus import acco_releve
        return acco_releve.archives_locales(mirror.root)
    return mirror.archives(fond)


def _membres(mirror: Mirror, arc: Archive):
    """Les fichiers d'une archive que les parseurs lisent : XML et listes de
    suppression (DATA-17). Sur ACCO, jamais un fichier bureautique."""
    if arc.fond is Fond.ACCO:
        from ..corpus import acco_releve
        return acco_releve.membres_metadonnees(mirror.root, arc)
    return mirror.iter_members(arc, suffix=(".xml", ".dat"))


def build(
    *,
    cookbook: Optional[Cookbook] = None,
    cookbooks: Optional[Sequence[Cookbook]] = None,
    fond: Optional[Fond] = None,
    db_path: Path | str,
    mirror: Optional[Mirror] = None,
    archives: Optional[Iterable[Archive]] = None,
    force: bool = False,
    verbose: bool = True,
) -> dict[str, object]:
    """Rejoue les archives locales d'un fonds, puis applique les étages déclarés.

    Sans `cookbook` ni `cookbooks`, prend les déclarations du fonds (`kali` par
    défaut) : une seule, ou des sœurs (LEGI). Les seuils sont rapportés dans
    `seuils`, tenus ou non, chacun avec sa déclaration : un seuil non tenu
    n'interrompt pas le build (décision 0003).
    """
    if cookbook is not None and cookbooks is not None:
        raise ValueError("`cookbook` ou `cookbooks`, pas les deux")
    if cookbook is not None:
        cbs = [cookbook]
    elif cookbooks is not None:
        cbs = list(cookbooks)
        if not cbs:
            raise ValueError("`cookbooks` vide")
    else:
        cbs = declarations(fond or Fond.KALI)
    if fond is not None and any(cb.fond != fond for cb in cbs):
        raise ValueError(
            f"fonds {fond.value} demandé, mais "
            + ", ".join(f"{cb.cookbook.name} déclare {cb.fond.value}" for cb in cbs if cb.fond != fond)
        )
    # Périmètre déclaré : les unités que les parseurs lisent (textes LEGI),
    # l'union des sœurs ; ou `None` (KALI, lu en entier).
    declare = _soeurs(cbs)
    fond = cbs[0].fond

    mirror = mirror or Mirror()
    store = Store(db_path)
    todo = list(archives if archives is not None else _archives_locales(mirror, fond))
    todo.sort(key=Archive.sort_key)

    totals = {"archives": 0, "files": 0, "nodes": 0, "edges": 0,
              "created": 0, "text_changed": 0, "meta_changed": 0, "unchanged": 0,
              "restored": 0}
    # Listes de suppression : appliquées au rejeu, ou rattrapées pour une
    # archive rejouée avant DATA-17.
    sup: dict[str, object] = {"archives_appliquees": 0, "archives_rattrapees": 0, "entrees": 0,
                              "noeuds_retires": 0, "lignes_ecrites": 0, "par_effet": {}}

    def _cumuler(r: dict) -> None:
        for k in ("entrees", "noeuds_retires", "lignes_ecrites"):
            sup[k] += r[k]
        for k, v in r["par_effet"].items():
            sup["par_effet"][k] = sup["par_effet"].get(k, 0) + v

    # Garde-fou d'ordre. Le rejeu est un journal d'événements : appliquer une
    # archive antérieure à ce qui est déjà en base écraserait du récent par du
    # vieux, silencieusement. Le cas se produit naturellement quand on ingère
    # l'instantané global (daté du 8 novembre) après des deltas quotidiens
    # plus récents. La base n'est pas réparable en place : il faut rejouer
    # dans l'ordre, ce qui est peu coûteux puisque les archives sont déjà au
    # miroir. L'ordre se lit par fonds : chaque fonds est son propre journal,
    # et l'instantané LEGI du 8 novembre n'est pas « antérieur » à un delta
    # KALI du 30 (DATA-08).
    replayed = store.query(
        "SELECT name, stamp FROM archives WHERE fond = ? ORDER BY stamp DESC LIMIT 1",
        (fond.value,),
    )
    if replayed and not force:
        newest = datetime.fromisoformat(replayed[0]["stamp"])
        stale = [a for a in todo if not store.archive_done(a.name) and a.stamp < newest]
        if stale:
            raise RuntimeError(
                "rejeu hors ordre : "
                + ", ".join(a.name for a in stale[:3])
                + f" est antérieure à {replayed[0]['name']} déjà en base. "
                "Reconstruire depuis zéro (supprimer la base) ou passer force=True "
                "en connaissance de cause."
            )

    # Une base antérieure à DATA-14 n'a pas consigné ce qu'elle a rejoué : il
    # est déduit une fois, de la base.
    perim: dict[str, object] = {
        "declare": list(declare) if declare is not None else None,
        "archives_partielles": 0, "unites_ajoutees": {}, "deduit_de_la_base": None,
        "en_base_hors_declaration": None,
    }
    # Ce que chaque archive déjà rejouée du fonds a lu : unités consignées, ou
    # déduites de la base pour une archive antérieure à DATA-14.
    faites: dict[str, tuple[datetime, frozenset[str]]] = {}
    if declare is not None and not force:
        herite: Optional[frozenset[str]] = None
        for name, stamp in store.query("SELECT name, stamp FROM archives WHERE fond = ?",
                                       (fond.value,)):
            faits = store.perimetre_rejoue(name)
            if faits is None:
                if herite is None:
                    herite = store.unites_en_base(fond)
                    perim["deduit_de_la_base"] = sorted(herite)
                faits = herite
            faites[name] = (datetime.fromisoformat(stamp), faits)
        # Garde-fou d'ordre, par unité : relire l'instantané du 8 novembre
        # pour la sécurité sociale après qu'un delta du 30 l'a déjà lue
        # écraserait du récent par du vieux ; lire le delta du 30 pour elle
        # sans l'instantané laisserait un texte sans son état initial. Une
        # unité s'ajoute à toutes les archives qui la manquent, dans l'ordre.
        a_relire = {a.name for a in todo}
        for u in declare:
            lira = [a for a in todo if a.name not in faites or u not in faites[a.name][1]]
            avec = [s for s, f in faites.values() if u in f]
            tard = [a for a in lira if a.name in faites and avec and a.stamp < max(avec)]
            avant = sorted({b for a in lira for b, (s, f) in faites.items()
                            if s < a.stamp and u not in f and b not in a_relire})
            if tard or avant:
                raise RuntimeError(
                    f"rejeu hors ordre pour {u} : "
                    + (", ".join(a.name for a in tard[:3]) + " ne l'a pas lu, mais une archive "
                       "plus récente l'a déjà fait. " if tard else "")
                    + (", ".join(avant[:3]) + ", antérieure(s), ne l'ont pas lu et ne sont pas "
                       "rejouées ici. " if avant else "")
                    + "Rejouer toutes les archives du fonds, reconstruire ce texte depuis zéro, "
                    "ou passer force=True en connaissance de cause.")

    for arc in todo:
        manque: Optional[list[str]] = None     # None : rejeu complet
        deja: frozenset[str] = frozenset()
        if not force and store.archive_done(arc.name):
            if declare is not None:
                deja = faites[arc.name][1]
                manque = [u for u in declare if u not in deja]
            if not manque:
                if store.suppressions_lues(arc.name) is None:
                    # Archive rejouée avant DATA-17 : ses listes de suppression,
                    # lues seules, appliquées dans l'ordre du rejeu, consignées.
                    r = supp.appliquer(store, arc, supp.listes_d_archive(mirror, arc),
                                       perimetre=declare)
                    store.marquer_suppressions(arc.name, r["entrees"])
                    _cumuler(r)
                    sup["archives_rattrapees"] += 1
                    if verbose:
                        print(f"  — {arc.name}: déjà rejouée ; listes de suppression lues : "
                              f"{r['entrees']} lignes, {r['noeuds_retires']} nœud(s) retiré(s)")
                elif verbose:
                    print(f"  — {arc.name}: déjà rejouée")
                continue

        def prov_factory(path_in_archive: str, raw: bytes, _arc=arc) -> Provenance:
            return Provenance(
                fond=_arc.fond,
                archive=_arc.name,
                archive_date=_arc.archive_date,
                path_in_archive=path_in_archive,
                sha256=hashlib.sha256(raw).hexdigest(),
                source_url=_arc.url,
                extracted_at=date.today(),
            )

        # Un parseur par déclaration ; pour un rejeu partiel, seulement celles
        # à qui il manque une unité, restreintes à ces unités.
        parsers = []
        for cb in cbs:
            if manque is not None:
                mien = [u for u in cb.perimetre if u in manque]
                if not mien:
                    continue
            parser = cb.parser()(prov_factory)
            if manque is not None:
                # Rejeu partiel : seules les unités qui manquent à cette archive.
                parser.restreindre(mien)
            parsers.append(parser)
        n_files = n_nodes = n_edges = 0
        batch_nodes, batch_edges = [], []
        listes: list[tuple[str, bytes]] = []

        for path_in_archive, raw in _membres(mirror, arc):
            if not path_in_archive.endswith(".xml"):
                # Listes de suppression : appliquées après les fichiers.
                if supp.est_liste(path_in_archive):
                    listes.append((path_in_archive, raw))
                continue
            n_files += 1
            # Périmètres disjoints, lus sur le chemin : un fichier n'est lu
            # que par le parseur de son texte, les autres le comptent hors
            # périmètre sans l'ouvrir.
            for parser in parsers:
                nodes, edges = parser.parse(path_in_archive, raw)
                batch_nodes.extend(nodes)
                batch_edges.extend(edges)
            if len(batch_nodes) >= 2000:
                c = store.upsert_nodes(batch_nodes, archive=arc.name)
                for k, v in c.items():
                    totals[k] += v
                n_nodes += len(batch_nodes)
                batch_nodes = []
            if len(batch_edges) >= 5000:
                n_edges += store.upsert_edges(batch_edges)
                batch_edges = []

        if batch_nodes:
            c = store.upsert_nodes(batch_nodes, archive=arc.name)
            for k, v in c.items():
                totals[k] += v
            n_nodes += len(batch_nodes)
        if batch_edges:
            n_edges += store.upsert_edges(batch_edges)

        # La liste d'un delta vaut avant ses fichiers (un fichier que le delta
        # publie au chemin supprimé le remplace) : appliquée après eux, elle
        # garde ce que le delta vient d'écrire (`suppressions.evaluer`).
        r = supp.appliquer(store, arc, listes, perimetre=declare)
        _cumuler(r)
        sup["archives_appliquees"] += 1

        if manque is None:
            # Sous `--force`, une archive déjà rejouée garde les unités qu'elle
            # avait lues hors de cette déclaration (une sœur rejouée seule par
            # `--cookbook`) : leurs nœuds sont en base, rien ne les a retirés,
            # et les relire au build suivant ne servirait à rien.
            avant = store.perimetre_rejoue(arc.name) if declare is not None else None
            store.mark_archive(
                name=arc.name, fond=arc.fond, kind=arc.kind,
                stamp=arc.stamp.isoformat(), files=n_files, nodes=n_nodes, edges=n_edges,
                perimetre=None if declare is None else set(declare) | (avant or set()),
                suppressions=r["entrees"],
            )
        else:
            store.mark_perimetre(name=arc.name, perimetre=set(deja) | set(manque),
                                 nodes=n_nodes, edges=n_edges, suppressions=r["entrees"])
            perim["archives_partielles"] += 1
            for u in manque:
                perim["unites_ajoutees"][u] = perim["unites_ajoutees"].get(u, 0) + 1
        totals["archives"] += 1
        totals["files"] += n_files
        totals["nodes"] += n_nodes
        totals["edges"] += n_edges
        if verbose:
            quoi = "" if manque is None else f" (rejeu partiel : {', '.join(manque)})"
            retires = f", {r['noeuds_retires']} retiré(s) par la source" if r["noeuds_retires"] else ""
            print(f"  ✓ {arc.name}{quoi}: {n_files} fichiers → {n_nodes} nœuds, {n_edges} arêtes"
                  + (f" ; {r['entrees']} lignes de suppression{retires}" if r["entrees"] else ""))
    totals["suppressions"] = sup
    if declare is not None:
        # Ce que la base porte et que les déclarations rejouées ne lisent plus
        # (un texte retiré ; ou une sœur que `--cookbook` n'a pas rejouée) :
        # rapporté, jamais effacé en silence.
        perim["en_base_hors_declaration"] = sorted(store.unites_en_base(fond) - set(declare))
        totals["perimetre"] = perim

    # Étages appliqués à la base après le rejeu, dans l'ordre déclaré. Sur
    # KALI : l'opposabilité (la date d'extension vit sur le texte, la question
    # se pose sur l'article), puis les chroniques. Un étage que deux sœurs
    # déclarent à l'identique recalcule toute la base : une fois suffit.
    for cb, stage in _etages_de_base(cbs):
        cle = stage.name if stage.name not in totals else f"{stage.name}:{cb.cookbook.name}"
        totals[cle] = stage.resolve()(store)
    # Index plein texte (ACCES-01) : une structure d'accès sur tous les
    # articles de la base, quel que soit le fonds, pas un étage du corpus.
    # Idempotent : sans changement amont, il n'écrit rien ; `--force` le
    # reconstruit. `juris.py index` le rejoue seul.
    totals["index_plein_texte"] = fts.indexer(store, force=force)
    if verbose:
        print(f"  index plein texte : {totals['index_plein_texte']['statut']}")
    totals["store"] = store.stats()

    # Seuils : rapportés, pas appliqués ; ceux de chaque déclaration sur son
    # périmètre.
    totals["seuils"] = []
    for cb in cbs:
        seuils = cb.evaluate(store.db)
        totals["seuils"] += [r.model_dump() for r in seuils]
        if verbose:
            print(f"  seuils de {cb.cookbook.name} {cb.cookbook.version} :")
            for r in seuils:
                print("    " + r.ligne())
    totals["cookbook"] = cbs[0].ref() if len(cbs) == 1 else {
        "name": " + ".join(cb.cookbook.name for cb in cbs),
        "fond": fond.value,
        "declarations": [cb.ref() for cb in cbs],
    }
    store.close()
    return totals
