"""Stockage de la base : SQLite, append-only sur le journal des changements.

Pourquoi SQLite et pas un index vectoriel comme réceptacle principal :

* les questions qui comptent en droit sont des **filtres exacts** — quel IDCC,
  quelle date, quel état, étendu ou non. Un index vectoriel ne sait pas les
  poser ; une base relationnelle les pose en une ligne et sans erreur ;
* la base doit être **auditable** : savoir quand un nœud est apparu, par
  quelle archive, et ce qui a changé. Un journal ordonné le donne ;
* l'embedding vient *après*, sur le sous-ensemble déjà filtré, et il est
  reconstructible. L'inverse ne l'est pas.

Trois tables :

    nodes      état courant d'un nœud (dernière archive qui l'a vu)
    edges      relations typées, dédoublonnées
    changelog  journal append-only : apparition, modification, suppression
               par la source et retour de chaque nœud
    archives   archives déjà rejouées, et pour quel périmètre (garantit
               l'idempotence du rejeu, par archive et par unité : DATA-14)

La table `suppressions` (DATA-17, décision 0027, `suppressions.py`) consigne
chaque ligne des listes de suppression des deltas, et garde la ligne entière
d'un nœud que la source a retiré.

Les tables `accords_entreprise` et `acco_avenants` (DATA-12, décision 0031)
portent les métadonnées des accords d'entreprise (ACCO), sans texte, et le
rattachement de leurs avenants.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date
from pathlib import Path
from typing import Iterable, Iterator, Optional, Sequence

from ..schemas.common import Fond
from ..schemas.norm import NormEdge, NormNode

SCHEMA = """
CREATE TABLE IF NOT EXISTS nodes (
    node_id        TEXT PRIMARY KEY,
    fond           TEXT NOT NULL,
    kind           TEXT NOT NULL,
    num            TEXT,
    title          TEXT,
    text           TEXT,
    text_hash      TEXT,
    state          TEXT NOT NULL,
    valid_start    TEXT,
    valid_end      TEXT,
    idcc           TEXT,
    extended       INTEGER,
    ext_start      TEXT,
    ext_end        TEXT,
    ext_source     TEXT,               -- 'article' | 'texte' : d'où vient ext_start (étage 2, décision 0004)
    ext_texte      TEXT,               -- texte dont l'extension date ext_start : parent ou avenant créateur (étage 2, DATA-07)
    geo            TEXT,
    code           TEXT,               -- Scope.code : texte LEGI d'appartenance (DATA-08)
    nature         TEXT,               -- conteneur KALI : 'IDCC' | 'TI' (DATA-05, décision 0005)
    brochures      TEXT,               -- conteneur KALI : NUMS_BROCH en JSON ; NULL : non lu
    path           TEXT,
    parents        TEXT,
    anomalies      TEXT,
    chronicle_id   TEXT,
    first_seen     TEXT NOT NULL,
    last_seen      TEXT NOT NULL,
    provenance     TEXT NOT NULL
    -- nota TEXT : NOTA de LEGI, ajoutée à la première écriture de nœuds
    -- (DATA-13), `Store._ensure_nota`
);
CREATE INDEX IF NOT EXISTS idx_nodes_idcc   ON nodes(idcc);
CREATE INDEX IF NOT EXISTS idx_nodes_kind   ON nodes(kind);
CREATE INDEX IF NOT EXISTS idx_nodes_valid  ON nodes(valid_start, valid_end);
CREATE INDEX IF NOT EXISTS idx_nodes_state  ON nodes(state);
CREATE INDEX IF NOT EXISTS idx_nodes_hash   ON nodes(text_hash);
CREATE INDEX IF NOT EXISTS idx_nodes_anom   ON nodes(anomalies);

CREATE TABLE IF NOT EXISTS edges (
    edge_id     TEXT PRIMARY KEY,
    src         TEXT NOT NULL,
    dst         TEXT NOT NULL,
    kind        TEXT NOT NULL,
    valid_start TEXT,
    valid_end   TEXT,
    label       TEXT,
    unresolved  TEXT,
    typelien    TEXT,                 -- LIEN@typelien brut (DATA-07) ; NULL hors des liens
    sens        TEXT,                 -- LIEN@sens : 'source' | 'cible'
    signature   TEXT,                 -- LIEN@datesignatexte : signature du texte lié
    dst_element TEXT                  -- LIEN@id : article ou section liés, plus fins que dst
);
CREATE INDEX IF NOT EXISTS idx_edges_src ON edges(src, kind);
CREATE INDEX IF NOT EXISTS idx_edges_dst ON edges(dst, kind);

CREATE TABLE IF NOT EXISTS changelog (
    seq       INTEGER PRIMARY KEY AUTOINCREMENT,
    node_id   TEXT NOT NULL,
    archive   TEXT NOT NULL,
    event     TEXT NOT NULL,          -- 'created' | 'text_changed' | 'meta_changed'
                                      -- | 'deleted' | 'restored' (DATA-17)
    old_hash  TEXT,
    new_hash  TEXT,
    at        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_changelog_node ON changelog(node_id);

CREATE TABLE IF NOT EXISTS archives (
    name       TEXT PRIMARY KEY,
    fond       TEXT NOT NULL,
    kind       TEXT NOT NULL,
    stamp      TEXT NOT NULL,
    files      INTEGER NOT NULL DEFAULT 0,
    nodes      INTEGER NOT NULL DEFAULT 0,
    edges      INTEGER NOT NULL DEFAULT 0,
    replayed_at TEXT NOT NULL
    -- perimetre TEXT : ajoutée à la première écriture d'une archive (DATA-14),
    -- `Store._ensure_perimetre`
    -- suppressions INTEGER : lignes de listes de suppression lues et appliquées
    -- (DATA-17) ; NULL : non lues. Ajoutée à la première écriture,
    -- `Store._ensure_suppressions`
);
"""


# Rattachements dérivés (DATA-10, décision 0010), écrits par l'étage 6 seul et
# créés à sa première écriture : ce que d'autres fichiers de la source disent
# d'une norme (le conteneur d'une autre convention liste son texte ; une
# brochure JO situe un accord hors convention). Le rattachement principal est
# sur la ligne de `nodes` (`idcc`, `conteneur`, `code`). `rid` : empreinte
# des autres colonnes, pour un rejeu qui n'écrit que ce qui change.
RATTACHEMENTS_SCHEMA = """
CREATE TABLE IF NOT EXISTS rattachements (
    rid        TEXT PRIMARY KEY,
    node_id    TEXT NOT NULL,      -- la norme rattachée : article, ou conteneur TI (brochure)
    type       TEXT NOT NULL,      -- 'texte_attache' | 'brochure'
    idcc       TEXT,               -- convention visée par le lien
    code       TEXT,               -- code visé (LEGI) ; vide sur KALI
    conteneur  TEXT,               -- conteneur de la convention visée
    texte      TEXT,               -- texte listé par ce conteneur (texte_attache)
    rubrique   TEXT,               -- TITRE_TM qui le liste : Textes Attachés, Textes Salaires…
    brochure   TEXT,               -- brochure JO partagée (brochure)
    origine    TEXT NOT NULL       -- où la source porte le lien
);
CREATE INDEX IF NOT EXISTS idx_ratt_idcc ON rattachements(idcc, type);
CREATE INDEX IF NOT EXISTS idx_ratt_node ON rattachements(node_id);
"""


# Accords d'entreprise (ACCO, DATA-12, décision 0031). `accords_entreprise` :
# les métadonnées publiées d'un accord, une ligne par nœud `acco_text:…`,
# écrite avec le nœud (étage 1), donc issue du même fichier que sa
# `provenance` ; jamais de texte. `acco_avenants` : l'accord de base de chaque
# avenant, ou le motif pour lequel la règle ne le trouve pas, écrite par
# l'étage 5 seul, qui recalcule tout et n'écrit que l'écart. Tables créées à
# la première écriture d'un accord, jamais à la lecture.
ACCO_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS accords_entreprise (
    node_id        TEXT PRIMARY KEY,   -- acco_text:ACCOTEXT…
    nature         TEXT NOT NULL,      -- ACCORD | AVENANT | ACCORD_CADRE | DECISION_UNILATERALE_…
    numero         TEXT,
    siret          TEXT,               -- établissement de dépôt
    siren          TEXT,
    siret_valide   INTEGER NOT NULL,   -- clé de Luhn
    raison_sociale TEXT,
    ape            TEXT,
    secteur        TEXT,
    idcc           TEXT,               -- CODE_IDCC normalisé : convention déclarée à la signature
    idcc_brut      TEXT,
    unite          TEXT,               -- CODE_UNITE_SIGNATAIRE, brut
    signataires    TEXT,               -- JSON, codes
    syndicats      TEXT,               -- JSON
    themes         TEXT,               -- JSON [{code, libelle, groupe}]
    signature      TEXT,               -- DATE_TEXTE
    depot          TEXT,
    effet          TEXT,               -- NULL : sentinelle (anomalie du nœud)
    fin            TEXT,               -- telle que publiée ; NULL : sentinelle ou absente
    fin_sentinelle INTEGER NOT NULL,   -- 1 : durée indéterminée
    diffusion      TEXT,
    maj            TEXT,
    conforme       INTEGER,            -- CONFORME_VERSION_INTEGRALE
    document       TEXT,               -- nom du fichier bureautique, jamais lu
    empreinte      TEXT NOT NULL       -- métadonnées et titre : republication modifiée → meta_changed
)""",
    "CREATE INDEX IF NOT EXISTS idx_acco_siret ON accords_entreprise(siret)",
    "CREATE INDEX IF NOT EXISTS idx_acco_siren ON accords_entreprise(siren)",
    "CREATE INDEX IF NOT EXISTS idx_acco_idcc ON accords_entreprise(idcc)",
    """CREATE TABLE IF NOT EXISTS acco_avenants (
    avenant TEXT PRIMARY KEY,          -- acco_text:… de nature AVENANT
    base    TEXT,                      -- accord de base ; NULL : non rattaché
    issue   TEXT NOT NULL,             -- méthode du lien, ou motif de l'absence (acco_releve.ISSUES)
    regle   TEXT NOT NULL              -- règle appliquée, versionnée
)""",
    "CREATE INDEX IF NOT EXISTS idx_acco_avenants_base ON acco_avenants(base)",
)


def _d(v: Optional[date]) -> Optional[str]:
    return v.isoformat() if v else None


class Store:
    """Accès à la base.

    `readonly=True` est l'ouverture des commandes de lecture : URI
    `mode=ro`, sans création du fichier, du schéma ni du mode WAL, et
    `query_only` en garde-fou. Une base absente est une erreur, pas une base
    vide créée en silence. Sur une base en WAL, SQLite tient à jour le
    fichier `-shm` (index des lecteurs) et crée `-wal`/`-shm` s'ils
    manquent ; le fichier de la base, lui, n'est jamais écrit.
    """

    def __init__(self, path: Path | str, *, readonly: bool = False) -> None:
        self.path = Path(path)
        self.readonly = readonly
        if readonly:
            if not self.path.is_file():
                raise FileNotFoundError(f"base absente : {self.path}")
            self.db = sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)
            self.db.row_factory = sqlite3.Row
            self.db.execute("PRAGMA query_only = ON")
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.commit()
        self._edge_cols_ok = False

    # -- idempotence du rejeu ---------------------------------------------

    def archive_done(self, name: str) -> bool:
        cur = self.db.execute("SELECT 1 FROM archives WHERE name = ?", (name,))
        return cur.fetchone() is not None

    def mark_archive(self, *, name: str, fond: Fond, kind: str, stamp: str,
                     files: int, nodes: int, edges: int,
                     perimetre: Optional[Iterable[str]] = None,
                     suppressions: Optional[int] = None) -> None:
        """Consigne une archive rejouée en entier, et le périmètre qui l'a été.

        `perimetre` : les unités déclarées au rejeu (les textes LEGI), ou
        `None` pour un fonds sans périmètre déclaré (KALI), lu en entier.
        `suppressions` : lignes de listes de suppression lues et appliquées
        (DATA-17) ; `None` : non lues."""
        self._ensure_perimetre()
        self._ensure_suppressions()
        self.db.execute(
            "INSERT OR REPLACE INTO archives(name,fond,kind,stamp,files,nodes,edges,replayed_at,"
            "perimetre,suppressions) VALUES (?,?,?,?,?,?,?,datetime('now'),?,?)",
            (name, fond.value, kind, stamp, files, nodes, edges,
             None if perimetre is None else json.dumps(sorted(set(perimetre))), suppressions),
        )
        self.db.commit()

    # Listes de suppression (DATA-17, décision 0027). `archives.suppressions`
    # dit combien de lignes de l'archive ont été lues et appliquées ; `NULL` :
    # non lues (archive rejouée avant DATA-17), et `build` les lit au rejeu
    # suivant, sans `--force`. Colonne ajoutée à la première écriture.
    _suppressions_ok = False

    def _ensure_suppressions(self) -> None:
        if self._suppressions_ok:
            return
        if "suppressions" not in {r[1] for r in self.db.execute("PRAGMA table_info(archives)")}:
            self.db.execute("ALTER TABLE archives ADD COLUMN suppressions INTEGER")
        self._suppressions_ok = True

    def suppressions_lues(self, name: str) -> Optional[int]:
        """Lignes de suppression appliquées pour l'archive `name` ; `None` si non lues."""
        if "suppressions" not in {r[1] for r in self.db.execute("PRAGMA table_info(archives)")}:
            return None
        r = self.db.execute("SELECT suppressions FROM archives WHERE name = ?", (name,)).fetchone()
        return None if r is None else r[0]

    def marquer_suppressions(self, name: str, lignes: int) -> None:
        """Consigne les listes d'une archive déjà rejouée comme lues et appliquées."""
        self._ensure_suppressions()
        self.db.execute("UPDATE archives SET suppressions = ? WHERE name = ?", (lignes, name))
        self.db.commit()

    # Nœuds retirés par une liste de suppression : node_id → archives qui l'ont
    # retiré. Lu une fois dans `suppressions`, tenu à jour par `retirer_noeud`.
    _retraits: Optional[dict[str, set[str]]] = None

    def retraits(self) -> dict[str, set[str]]:
        if self._retraits is None:
            self._retraits = {}
            if self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                               "AND name='suppressions'").fetchone():
                for nid, arc in self.db.execute(
                        "SELECT node_id, archive FROM suppressions WHERE effet = 'retire'"):
                    self._retraits.setdefault(nid, set()).add(arc)
        return self._retraits

    def _journalise(self, node_id: str, archive: str, event: str) -> bool:
        return self.db.execute(
            "SELECT 1 FROM changelog WHERE node_id = ? AND archive = ? AND event = ? LIMIT 1",
            (node_id, archive, event)).fetchone() is not None

    def retirer_noeud(self, node_id: str, *, archive: str) -> bool:
        """Retire un nœud que la source a supprimé : la ligne quitte `nodes`,
        le journal reçoit `deleted` (une fois par archive). La ligne entière est
        gardée par l'appelant dans `suppressions`. Rend `True` si un nœud a
        été retiré. Ne valide pas : l'appelant le fait."""
        cur = self.db.execute("SELECT text_hash FROM nodes WHERE node_id = ?", (node_id,)).fetchone()
        if cur is None:
            return False
        self.db.execute("DELETE FROM nodes WHERE node_id = ?", (node_id,))
        if not self._journalise(node_id, archive, "deleted"):
            self._log(node_id, archive, "deleted", cur["text_hash"], None)
        self.retraits().setdefault(node_id, set()).add(archive)
        return True

    # Idempotence par (archive, périmètre), DATA-14. Une archive rejouée pour
    # le Code du travail ne l'a pas été pour la sécurité sociale : élargir le
    # périmètre déclaré d'un fonds doit relire les seules unités ajoutées,
    # sans `--force`. La colonne `perimetre` de `archives` (JSON, unités
    # triées) est ajoutée à la première écriture, jamais à la lecture. `NULL` :
    # fonds sans périmètre (KALI), ou base antérieure à DATA-14, où le
    # périmètre rejoué n'a pas été consigné (`unites_en_base` le déduit).
    _perimetre_ok = False

    def _ensure_perimetre(self) -> None:
        if self._perimetre_ok:
            return
        if "perimetre" not in {r[1] for r in self.db.execute("PRAGMA table_info(archives)")}:
            self.db.execute("ALTER TABLE archives ADD COLUMN perimetre TEXT")
        self._perimetre_ok = True

    def perimetre_rejoue(self, name: str) -> Optional[frozenset[str]]:
        """Unités déjà rejouées de l'archive `name` ; `None` si non consigné (ou absente)."""
        if "perimetre" not in {r[1] for r in self.db.execute("PRAGMA table_info(archives)")}:
            return None
        r = self.db.execute("SELECT perimetre FROM archives WHERE name = ?", (name,)).fetchone()
        if r is None or r[0] is None:
            return None
        return frozenset(json.loads(r[0]))

    def mark_perimetre(self, *, name: str, perimetre: Iterable[str], nodes: int, edges: int,
                       suppressions: Optional[int] = None) -> None:
        """Consigne le rejeu partiel d'une archive déjà rejouée : unités ajoutées.

        `perimetre` est le périmètre rejoué en tout (déjà fait et ajouté) ;
        les décomptes de nœuds et d'arêtes s'ajoutent à ceux de l'archive.
        `suppressions` : lignes de suppression relues et appliquées avec les
        unités ajoutées (DATA-17)."""
        self._ensure_perimetre()
        self._ensure_suppressions()
        self.db.execute(
            "UPDATE archives SET perimetre = ?, nodes = nodes + ?, edges = edges + ?, "
            "suppressions = COALESCE(?, suppressions), replayed_at = datetime('now') WHERE name = ?",
            (json.dumps(sorted(set(perimetre))), nodes, edges, suppressions, name),
        )
        self.db.commit()

    def unites_en_base(self, fond: Fond) -> frozenset[str]:
        """Les textes d'un fonds dont la base porte le nœud `texte` (`nodes.code`).

        Sert à lire une base antérieure à DATA-14 : son périmètre rejoué
        n'est pas consigné, mais une seule déclaration rejouait toutes les
        archives d'un fonds, et chaque texte déclaré y a laissé son nœud
        `texte` (lu dans `texte/version`). Sur KALI : vide (`code` y est NULL).
        """
        return frozenset(r[0] for r in self.db.execute(
            "SELECT DISTINCT code FROM nodes WHERE fond = ? AND kind = 'texte' AND code IS NOT NULL",
            (fond.value,)))

    # -- écriture ----------------------------------------------------------

    _code_ok = False

    def _ensure_code(self) -> None:
        """Ajoute `nodes.code` à une base créée avant DATA-08 (LEGI).

        À la première écriture, pas à l'ouverture : lire une base ne la
        modifie pas. Sur KALI la colonne reste vide.
        """
        if self._code_ok:
            return
        if "code" not in {r[1] for r in self.db.execute("PRAGMA table_info(nodes)")}:
            self.db.execute("ALTER TABLE nodes ADD COLUMN code TEXT")
        self.db.execute("CREATE INDEX IF NOT EXISTS idx_nodes_code ON nodes(code)")
        self._code_ok = True

    # NOTA de LEGI (DATA-13) : colonne ajoutée à la première écriture de
    # nœuds, jamais à la lecture, comme `code`. NULL : non lu (KALI,
    # subdivision, nœud écrit avant DATA-13) ; '' : lu, la rédaction n'en porte
    # pas. Écrite avec le reste de la ligne, donc toujours issue du même
    # fichier que `provenance`. Hors du journal des changements, qui ne suit
    # que le texte, l'état et l'intervalle : un rejeu `--force` qui la remplit
    # n'y écrit rien.
    _nota_ok = False

    def _ensure_nota(self) -> None:
        if self._nota_ok:
            return
        if "nota" not in {r[1] for r in self.db.execute("PRAGMA table_info(nodes)")}:
            self.db.execute("ALTER TABLE nodes ADD COLUMN nota TEXT")
        self._nota_ok = True

    def upsert_nodes(self, nodes: Sequence[NormNode], *, archive: str) -> dict[str, int]:
        """Insère ou met à jour, en journalisant tout changement réel.

        « Réel » = l'empreinte du texte change. Une archive quotidienne
        réémet des nœuds inchangés ; les compter comme des modifications
        rendrait le journal inexploitable.

        Un nœud qu'une liste de suppression a retiré et qu'une archive
        republie revient : événement `restored` (DATA-17). Rejouer l'archive
        qui l'avait écrit (`--force`) le réécrit sans rien journaliser de plus.
        """
        counts = {"created": 0, "text_changed": 0, "meta_changed": 0, "unchanged": 0,
                  "restored": 0}
        self._ensure_code()
        self._ensure_nota()
        for n in nodes:
            cur = self.db.execute(
                "SELECT text_hash, state, valid_start, valid_end FROM nodes WHERE node_id = ?",
                (n.node_id,),
            ).fetchone()
            prov = n.provenance.model_dump(mode="json")
            row = (
                n.node_id, n.fond.value, n.kind.value, n.num, n.title, n.text, n.text_hash,
                n.state.value, _d(n.validity.start), _d(n.validity.end),
                n.scope.idcc,
                None if n.scope.extended is None else int(n.scope.extended),
                _d(n.scope.extension_validity.start) if n.scope.extension_validity else None,
                _d(n.scope.extension_validity.end) if n.scope.extension_validity else None,
                n.scope.geo,
                n.scope.code,
                n.nota,
                json.dumps(n.path, ensure_ascii=False),
                json.dumps(n.parents, ensure_ascii=False),
                json.dumps(n.anomalies, ensure_ascii=False) if n.anomalies else None,
                json.dumps(prov, ensure_ascii=False),
            )
            if cur is None:
                self.db.execute(
                    "INSERT INTO nodes(node_id,fond,kind,num,title,text,text_hash,state,"
                    "valid_start,valid_end,idcc,extended,ext_start,ext_end,geo,code,nota,path,"
                    "parents,anomalies,first_seen,last_seen,provenance) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    row[:-1] + (archive, archive, row[-1]),
                )
                if n.node_id not in self.retraits():
                    self._log(n.node_id, archive, "created", None, n.text_hash)
                    counts["created"] += 1
                elif (self._journalise(n.node_id, archive, "created")
                      or self._journalise(n.node_id, archive, "restored")):
                    counts["unchanged"] += 1        # rejeu d'une archive déjà journalisée
                else:
                    self._log(n.node_id, archive, "restored", None, n.text_hash)
                    counts["restored"] += 1
                continue

            event = None
            if cur["text_hash"] != n.text_hash:
                event = "text_changed"
            elif (cur["state"], cur["valid_start"], cur["valid_end"]) != (
                n.state.value, _d(n.validity.start), _d(n.validity.end)
            ):
                event = "meta_changed"
            elif n.accord is not None and self._accord_modifie(n):
                # ACCO : pas de texte ; une métadonnée republiée autrement
                # (titre, thèmes, conformité) est un changement à journaliser.
                event = "meta_changed"

            self.db.execute(
                "UPDATE nodes SET fond=?,kind=?,num=?,title=?,text=?,text_hash=?,state=?,"
                "valid_start=?,valid_end=?,idcc=?,extended=?,ext_start=?,ext_end=?,geo=?,code=?,"
                "nota=?,path=?,parents=?,anomalies=?,last_seen=?,provenance=? WHERE node_id=?",
                row[1:-1] + (archive, row[-1], n.node_id),
            )
            if event:
                self._log(n.node_id, archive, event, cur["text_hash"], n.text_hash)
                counts[event] += 1
            else:
                counts["unchanged"] += 1
        self._upsert_conteneurs(nodes)
        self._upsert_scope_v2(nodes)
        self._upsert_accords(nodes)
        self.db.commit()
        return counts

    # Accords d'entreprise (ACCO, DATA-12) : `ACCO_SCHEMA`.
    _acco_ok = False

    def ensure_acco(self) -> None:
        """Crée les tables ACCO à leur première écriture (sans commit implicite)."""
        if self._acco_ok:
            return
        for ddl in ACCO_SCHEMA:
            self.db.execute(ddl)
        self._acco_ok = True

    def has_acco(self) -> bool:
        """La base porte-t-elle les accords d'entreprise ? Lecture seule, sans rien créer."""
        return bool(self.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='accords_entreprise'").fetchone())

    def _accord_modifie(self, n: NormNode) -> bool:
        if not self.has_acco():
            return True
        r = self.db.execute("SELECT empreinte FROM accords_entreprise WHERE node_id = ?",
                            (n.node_id,)).fetchone()
        return r is None or r[0] != n.accord.empreinte(n.title)

    def _upsert_accords(self, nodes: Sequence[NormNode]) -> None:
        rows = []
        for n in nodes:
            a = n.accord
            if a is None:
                continue
            rows.append((
                n.node_id, a.nature, a.numero, a.siret, a.siren, int(a.siret_valide),
                a.raison_sociale, a.ape, a.secteur, a.idcc, a.idcc_brut, a.unite,
                json.dumps(a.signataires, ensure_ascii=False),
                json.dumps(a.syndicats, ensure_ascii=False),
                json.dumps([t.model_dump() for t in a.themes], ensure_ascii=False),
                _d(a.signature), _d(a.depot), _d(a.effet), _d(a.fin), int(a.fin_sentinelle),
                _d(a.diffusion), _d(a.maj), None if a.conforme is None else int(a.conforme),
                a.document, a.empreinte(n.title),
            ))
        if not rows:
            return
        self.ensure_acco()
        self.db.executemany(
            "INSERT OR REPLACE INTO accords_entreprise(node_id,nature,numero,siret,siren,"
            "siret_valide,raison_sociale,ape,secteur,idcc,idcc_brut,unite,signataires,syndicats,"
            "themes,signature,depot,effet,fin,fin_sentinelle,diffusion,maj,conforme,document,"
            "empreinte) VALUES (" + ",".join("?" * 25) + ")", rows)

    # `Scope` v2 (DATA-10, décision 0010) : le rattachement principal lu par
    # l'étage 1 (le conteneur que l'article désigne, `CONTEXTE/CONTENEUR@cid`,
    # hors des `parents` pour ne pas changer l'identification du créateur de
    # DATA-07) et le niveau de la norme. Colonnes ajoutées à la première
    # écriture, jamais à la lecture, comme `code`. Hors du journal des
    # changements. Les rattachements dérivés vont dans la table
    # `rattachements`, écrite par l'étage 6 seul.
    _scope_v2_ok = False
    SCOPE_V2_COLS = ("conteneur", "niveau")

    def _ensure_scope_v2(self) -> None:
        if self._scope_v2_ok:
            return
        cols = {r[1] for r in self.db.execute("PRAGMA table_info(nodes)")}
        for col in self.SCOPE_V2_COLS:
            if col not in cols:
                self.db.execute(f"ALTER TABLE nodes ADD COLUMN {col} TEXT")
        self.db.execute("CREATE INDEX IF NOT EXISTS idx_nodes_niveau ON nodes(niveau)")
        self._scope_v2_ok = True

    def _upsert_scope_v2(self, nodes: Sequence[NormNode]) -> None:
        self._ensure_scope_v2()
        rows = []
        for n in nodes:
            p = n.scope.principal()
            rows.append((p.conteneur if p is not None else None,
                         n.scope.niveau.value if n.scope.niveau else None, n.node_id))
        self.db.executemany("UPDATE nodes SET conteneur=?, niveau=? WHERE node_id=?", rows)

    def ensure_rattachements(self) -> None:
        """Crée la table des rattachements dérivés (étage 6) à sa première écriture."""
        self.db.executescript(RATTACHEMENTS_SCHEMA)

    def has_rattachements(self) -> bool:
        """La base porte-t-elle la table de l'étage 6 ? Lecture seule, sans rien créer."""
        return bool(self.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='rattachements'").fetchone())

    # Nature et brochures des conteneurs KALI (DATA-05). Colonnes ajoutées à
    # la première écriture, jamais à la lecture, comme `code`. Hors du journal
    # des changements, qui ne suit que le texte, l'état et l'intervalle.
    _conteneur_ok = False

    def _upsert_conteneurs(self, nodes: Sequence[NormNode]) -> None:
        rows = [(n.nature, json.dumps(n.brochures, ensure_ascii=False), n.node_id)
                for n in nodes if n.brochures is not None]
        if not rows:
            return
        if not self._conteneur_ok:
            cols = {r[1] for r in self.db.execute("PRAGMA table_info(nodes)")}
            for col in ("nature", "brochures"):
                if col not in cols:
                    self.db.execute(f"ALTER TABLE nodes ADD COLUMN {col} TEXT")
            self._conteneur_ok = True
        self.db.executemany("UPDATE nodes SET nature=?, brochures=? WHERE node_id=?", rows)

    def _log(self, node_id: str, archive: str, event: str,
             old: Optional[str], new: Optional[str]) -> None:
        self.db.execute(
            "INSERT INTO changelog(node_id,archive,event,old_hash,new_hash,at)"
            " VALUES (?,?,?,?,?,datetime('now'))",
            (node_id, archive, event, old, new),
        )

    # Attributs de lien ajoutés par DATA-07. Une base antérieure les reçoit à
    # la première écriture d'arêtes, jamais à la simple lecture : `pit` ouvre
    # des bases figées (banc EVAL-01) qu'il ne doit pas modifier.
    _EDGE_COLS_DATA07 = ("typelien", "sens", "signature", "dst_element")

    def _ensure_edge_cols(self) -> None:
        if self._edge_cols_ok:
            return
        cols = {r[1] for r in self.db.execute("PRAGMA table_info(edges)")}
        for col in self._EDGE_COLS_DATA07:
            if col not in cols:
                self.db.execute(f"ALTER TABLE edges ADD COLUMN {col} TEXT")
        self._edge_cols_ok = True

    def upsert_edges(self, edges: Sequence[NormEdge]) -> int:
        self._ensure_edge_cols()
        rows = [
            (
                e.edge_id(), e.src, e.dst, e.kind.value,
                _d(e.validity.start), _d(e.validity.end), e.label, e.unresolved_ref,
                e.typelien, e.sens, _d(e.signature), e.dst_element,
            )
            for e in edges
        ]
        self.db.executemany(
            "INSERT OR REPLACE INTO edges(edge_id,src,dst,kind,valid_start,valid_end,label,"
            "unresolved,typelien,sens,signature,dst_element) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            rows,
        )
        self.db.commit()
        return len(rows)

    # -- lecture -----------------------------------------------------------

    def stats(self) -> dict[str, object]:
        q = self.db.execute
        out: dict[str, object] = {
            "nodes": q("SELECT COUNT(*) c FROM nodes").fetchone()["c"],
            "edges": q("SELECT COUNT(*) c FROM edges").fetchone()["c"],
            "archives": q("SELECT COUNT(*) c FROM archives").fetchone()["c"],
            "changelog": q("SELECT COUNT(*) c FROM changelog").fetchone()["c"],
        }
        out["by_kind"] = {
            r["kind"]: r["c"]
            for r in q("SELECT kind, COUNT(*) c FROM nodes GROUP BY kind ORDER BY c DESC")
        }
        out["by_state"] = {
            r["state"]: r["c"]
            for r in q("SELECT state, COUNT(*) c FROM nodes GROUP BY state ORDER BY c DESC")
        }
        out["idcc_distincts"] = q(
            "SELECT COUNT(DISTINCT idcc) c FROM nodes WHERE idcc IS NOT NULL"
        ).fetchone()["c"]
        # Liens de la source sans cible (ni texte ni élément lié), libellé
        # gardé. Nommé `renvois_non_resolus` jusqu'à DATA-03 : ce n'en sont
        # pas, à 94,7 % des liens de provenance (`CREATION` : « Accord du…
        # étendu par arrêté du… »), §2.7 de docs/02. Les renvois au code, et
        # ceux que l'étage 4 ne résout pas, sont comptés à part (`renvois`).
        out["liens_sans_cible"] = q(
            "SELECT COUNT(*) c FROM edges WHERE unresolved IS NOT NULL"
        ).fetchone()["c"]
        if q("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'renvois'").fetchone():
            out["renvois"] = {
                r["origine"]: {"renvois": r["n"], "non_resolus": r["nr"]}
                for r in q("SELECT origine, COUNT(*) n, SUM(methode IS NULL) nr "
                           "FROM renvois GROUP BY origine ORDER BY origine")
            }
        out["noeuds_avec_anomalie"] = q(
            "SELECT COUNT(*) c FROM nodes WHERE anomalies IS NOT NULL"
        ).fetchone()["c"]
        # Accords d'entreprise (DATA-12) : seulement si la base les porte, pour
        # qu'une base sans ACCO rende les statistiques d'avant.
        if self.has_acco():
            r = q("SELECT COUNT(*) n, COALESCE(SUM(a.nature = 'AVENANT'), 0) av "
                  "FROM accords_entreprise a JOIN nodes USING (node_id)").fetchone()
            out["accords_entreprise"] = {
                "accords": r["n"], "avenants": r["av"],
                "avenants_rattaches": q("SELECT COUNT(*) c FROM acco_avenants v JOIN nodes n "
                                        "ON n.node_id = v.avenant WHERE v.base IS NOT NULL"
                                        ).fetchone()["c"],
            }
        # Listes de suppression des deltas (DATA-17) : lignes lues, par fonds et
        # par effet ; les nœuds retirés sont hors de `nodes`, gardés là.
        if q("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'suppressions'").fetchone():
            par: dict[str, dict[str, int]] = {}
            for r in q("SELECT fond, effet, COUNT(*) n FROM suppressions GROUP BY 1, 2 ORDER BY 1, 2"):
                par.setdefault(r["fond"], {})[r["effet"]] = r["n"]
            out["suppressions"] = par
        # arêtes dont la cible n'est pas (encore) dans la base : un delta
        # quotidien référence des nœuds publiés avant lui. Le taux chute à
        # mesure que l'instantané global est ingéré ; le suivre est la façon
        # la moins coûteuse de savoir si la base est complète.
        out["chroniques"] = q(
            "SELECT COUNT(DISTINCT chronicle_id) c FROM nodes WHERE kind='article'"
        ).fetchone()["c"]
        out["aretes_cible_absente"] = q(
            "SELECT COUNT(*) c FROM edges e LEFT JOIN nodes n ON n.node_id = e.dst "
            "WHERE n.node_id IS NULL"
        ).fetchone()["c"]
        return out

    def query(self, sql: str, params: Sequence = ()) -> list[sqlite3.Row]:
        return list(self.db.execute(sql, params))

    def close(self) -> None:
        self.db.close()
