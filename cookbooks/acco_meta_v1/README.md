# Cookbook `acco_meta_v1`

Les **accords d'entreprise** du fonds **ACCO** (DILA), métadonnées seules :
le niveau « entreprise » de la pyramide sociale (décision
[0006](../../docs/decisions/0006-du-general-au-specialise.md)). Option B du
relevé DATA-09 (§7 de [`docs/03`](../../docs/03_sources_donnees.md)),
validée par Reda le 2026-12-07 ; DATA-12, décision
[0031](../../docs/decisions/0031-acco-metadonnees-niveau-entreprise.md)
(proposée). Mesures au §2.11 de [`docs/02`](../../docs/02_these_et_architecture.md).

**Jamais le texte des accords ; jamais les propriétés des fichiers
bureautiques**, qui nomment leurs auteurs (91,6 % des fichiers de 2026). Le
parseur ne reçoit que les XML de métadonnées.

## Déclaration

[`acco_meta_v1.toml`](acco_meta_v1.toml) est ce que `build --fond acco`
exécute (décision
[0003](../../docs/decisions/0003-declaration-cookbook-toml-seuils-indicateurs.md)) :

| Étage | Appel | Ce qu'il fait |
|---|---|---|
| 1 `parsing` | `stage1_acco:AccoParser` | un XML `TEXTE_ACCO` → un nœud `acco_text:ACCOTEXT…`, nature `texte`, niveau `entreprise`, sans texte, état `INCONNU` (la source n'en publie pas), validité `[DATE_EFFET, DATE_FIN[` ; rattachement `entreprise` (SIRET, IDCC déclaré à la signature), jamais `nodes.idcc` ; métadonnées dans `accords_entreprise` ; incohérences en anomalies, sans correction |
| 5 `rattachement_avenants` | `stage5_avenants_acco:rattacher_avenants` | l'accord de base de chaque avenant, par les dates de son titre (règle `titre:v1` du relevé DATA-09), sur toute la base ; table `acco_avenants`, méthode ou motif sur chaque ligne ; n'écrit que l'écart |

Seuils, fixés avant la première ingestion, rapportés sans être appliqués :

| Seuil | Ce qu'il garantit |
|---|---|
| `acco_sans_texte_pct >= 100` | aucun texte d'accord en base (option B) |
| `acco_metadonnees_pct >= 100` | chaque accord a sa ligne de métadonnées et une provenance au SHA-256 |

## Source

| | |
|---|---|
| Éditeur | DILA (Direction de l'information légale et administrative) |
| Fonds | ACCO, <https://echanges.dila.gouv.fr/OPENDATA/ACCO/> |
| Licence | Licence Ouverte 2.0 (Etalab) |
| Publication | `Freemium_acco_global_<horodatage>.tar.gz` (instantané, 63,3 Go), `ACCO_<AAAAMMJJ-HHMMSS>.tar.gz` (delta hebdomadaire, 175 à 272 Mo) |
| Couverture | accords conclus depuis le 2017-09-01 (décret n° 2017-752) |

Dans une archive ACCO, tous les XML de métadonnées précèdent tous les
documents. L'instantané se lit donc par son **préfixe XML** (69,8 Mo, les
404 355 accords), sans être téléchargé ; un delta, entier ou par son
préfixe. Les deux supports sont au registre : `raw/acco/ledger.json`
(archives entières), `raw/acco/prefixes.json` (préfixes, SHA-256 compris).

## Corpus ingéré

Dans `derived/agents/nuit.sqlite` seulement (la base de référence n'a pas
ACCO ; la promouvoir est une décision de Reda, 0028) : l'instantané du
2026-11-08 par son préfixe, les deltas du 9 et du 30 novembre entiers, ceux
du 16 et du 23 par leur préfixe.

| | |
|---:|---|
| 408 036 | accords (408 037 publiés, 1 retiré par la liste de suppression du 2026-11-16) |
| 61 018 | avenants, dont 9 053 rattachés à leur base par le titre |
| 25 471 | accords qui portent au moins une anomalie |
| 0,76 Go | ajoutés à la base |

## Exécution

```bash
# préfixes XML (réseau, idempotent ; une fois par archive)
.venv/bin/python -m juris.corpus.acco_releve prefixe Freemium_acco_global_20261108-140000.tar.gz
# ingestion, dans une copie de la base (jamais la référence)
.venv/bin/python scripts/juris.py --db <copie> build --fond acco
# lecture : accords d'un employeur à une date
.venv/bin/python scripts/juris.py --db <copie> accords --siret 33483570900034 --at 2024-07-01
# mesures et vérifications, en lecture seule
.venv/bin/python -m juris.cookbook.stages.stage1_acco mesurer --db <copie>
.venv/bin/python -m juris.cookbook.stages.stage1_acco empreintes --db <copie> [--tout]
```

`build` est idempotent : une archive déjà rejouée est sautée, l'étage 5
n'écrit que l'écart.

## Sorties

| Chemin | Contenu |
|---|---|
| `$JURIS_DB`, `nodes` | un nœud `fond='acco'` par accord : titre, numéro, validité, niveau, anomalies, provenance ; ni texte ni IDCC |
| `accords_entreprise` | métadonnées publiées, une ligne par accord |
| `acco_avenants` | base de chaque avenant, ou motif, et règle |
| `changelog`, `archives`, `suppressions` | comme pour KALI et LEGI |
