# Cookbook `legi_fiscal_v1`

Les **codes fiscaux** tirés du fonds **LEGI** (codes et textes consolidés,
DILA), dans la même base que KALI et les codes sociaux : le Code général des
impôts et ses annexes I à IV, le Livre des procédures fiscales, le Code des
impositions sur les biens et services et le Code des douanes. C'est
l'assemblage « fiscal » du §1.6 de [`docs/07`](../../docs/07_generalisation.md),
premier élargissement au-delà du droit social (décision
[0022](../../docs/decisions/0022-premier-elargissement-fiscal-fait-generateur.md)) ;
la dimension d'applicabilité qu'il ouvre, le fait générateur lu dans le
`NOTA`, est DATA-16.

Déclaration **sœur** de [`legi_social_v1`](../legi_social_v1/README.md)
(DATA-15, décision
[0024](../../docs/decisions/0024-declarations-soeurs-un-fonds.md), proposée) :
même fonds, même parseur, même étages, périmètre disjoint. `build --fond legi`
rejoue les deux ensemble, en une passe par archive ; chacune mesure ses seuils
sur son périmètre. Mesures au §2.9 de
[`docs/02`](../../docs/02_these_et_architecture.md).

## Déclaration

[`legi_fiscal_v1.toml`](legi_fiscal_v1.toml) est ce que `build --fond legi`
exécute pour ces codes (décision
[0003](../../docs/decisions/0003-declaration-cookbook-toml-seuils-indicateurs.md)) :

| Étage | Appel | Ce qu'il fait |
|---|---|---|
| 1 `parsing` | `stage1_legi:LegiParser`, `textes` = les huit codes ci-dessous | le même parseur que les codes sociaux, sans modification : texte, subdivisions, articles, arêtes, rattachement principal (`code`), niveau (décision 0010), `NOTA` (`nodes.nota`) |
| 3 `chroniques` | `stage3_chronicle:build_chronicles` | le même étage que KALI ; déclaré à l'identique dans les deux sœurs, appliqué une fois |
| 4 `resolution_renvois` | `stage4_renvois:resoudre_renvois` | renvois KALI → codes en base : les liens des conventions vers le CGI se résolvent dès qu'il est en base |

Pas d'étage 2 (l'extension est propre à KALI). Le fait générateur ne fait
pas l'objet d'un étage : comme les dates d'application du `NOTA` (décision
[0019](../../docs/decisions/0019-nota-legi-lu-en-base-non-applique.md)), il se
lit à la demande.

Ajouter un code fiscal, c'est ajouter un identifiant : `build` sans `--force`
relit chaque archive pour ce seul texte. Un identifiant déjà déclaré par une
sœur est refusé : deux parseurs ne lisent jamais le même texte.

## Source

| | |
|---|---|
| Éditeur | DILA (Direction de l'information légale et administrative) |
| Fonds | LEGI, <https://echanges.dila.gouv.fr/OPENDATA/LEGI/> |
| Licence | Licence Ouverte 2.0 (Etalab), réutilisation commerciale permise |
| Publication | `Freemium_legi_global_<horodatage>.tar.gz` (global), `LEGI_<AAAAMMJJ-HHMMSS>.tar.gz` (delta) |

Textes, relevés sur `texte/version` de l'instantané du 8 novembre 2026 (`ID`,
`TITRE`, `ANCIEN_ID`, état, début) ; tous de nature `CODE`, `VIGUEUR`, rangés
sous `code_en_vigueur` :

| `LEGITEXT` | Titre (`TITRE`) | `ANCIEN_ID` | En vigueur depuis |
|---|---|---|---|
| `LEGITEXT000006069577` | Code général des impôts, CGI. | `CGIMPO00` | 1952-02-14 |
| `LEGITEXT000006069568` | Code général des impôts annexe I, CGIANI. | `CGIMPO10` | 1950-04-30 |
| `LEGITEXT000006069569` | Code général des impôts, annexe II, CGIANII. | `CGIMPO20` | 1967-09-16 |
| `LEGITEXT000006069574` | Code général des impôts, annexe III, CGIANIII. | `CGIMPO30` | 1950-04-30 |
| `LEGITEXT000006069576` | Code général des impôts, annexe IV, CGIANIV. | `CGIMPO40` | 1975-12-31 |
| `LEGITEXT000006069583` | Livre des procédures fiscales | `CGLIVPFL` | 1938-06-01 |
| `LEGITEXT000044595989` | Code des impositions sur les biens et services | — | 2022-01-01 |
| `LEGITEXT000006071570` | Code des douanes | `CDYANES0` | 1949-01-01 |

Hors périmètre : le Code des douanes de Mayotte (`LEGITEXT000006071645`,
abrogé le 1er mai 2026, rangé sous `code_non_vigueur`) ; le BOFiP, qui n'est
pas dans LEGI et dont l'historique n'est pas en données ouvertes (décision
0022, archive INFRA-03).

## Corpus ingéré

Au 7 décembre 2026 : instantané `Freemium_legi_global_20261108-140000.tar.gz`
et 31 deltas jusqu'au `LEGI_20261205-212714.tar.gz`, ajoutés sans `--force`
à une base qui portait KALI et les codes sociaux (9 min 44 s, 385 Mo ; rejeu
suivant : 0 ligne ; +0,50 Go).

| | CGI | ann. I | ann. II | ann. III | ann. IV | LPF | CIBS | Douanes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Nœuds | 26 172 | 481 | 4 239 | 6 160 | 3 119 | 4 112 | 6 301 | 4 938 |
| Rédactions d'articles (en vigueur au 2026-12-07) | 23 357 (2 406) | 388 (71) | 3 532 (674) | 5 082 (1 109) | 2 468 (479) | 3 423 (919) | 4 777 (1 785) | 3 489 (1 428) |
| Chroniques (à plusieurs rédactions) | 4 553 (3 450) | 179 (100) | 1 530 (798) | 2 205 (1 127) | 947 (550) | 1 219 (732) | 3 919 (582) | 2 229 (463) |
| Rédactions à `NOTA` | 8 026 | 17 | 545 | 836 | 351 | 898 | 3 230 | 1 871 |

Seuils rapportés, non appliqués, mesurés sur ces huit codes au 7 décembre
2026 :

| Seuil | Mesure | Pourquoi |
|---|---|---|
| `chroniques_avec_chevauchement == 0` | 402 (546 paires) — non tenu | la source publie des rédactions qui se recouvrent (Légifrance aussi : art. 219 du CGI au 1er janvier 2010) |
| `chevauchements_consignes_pct >= 100` | 100 % — tenu | l'étage 3 consigne chaque chevauchement |
| `nota_lu_pct >= 100` | 100 % — tenu (46 516 rédactions, 15 774 à `NOTA`) | le fait générateur se lit dans le `NOTA` (DATA-16) |

Limites mesurées (§2.9 de `docs/02`) : le CGI et ses annexes n'ont pas de
niveau (numéros sans lettre, livres au lieu de parties) ; les références
écrites au CGI dans les conventions ne sont pas lues (la grammaire de l'étage 4
attend une lettre) ; l'article 1904 du CGI, supprimé par un delta, reste en
base (les listes de suppression ne sont pas appliquées).

## Exécution

```bash
.venv/bin/python scripts/juris.py sync  --fond legi --include-global --apply   # 1,4 Go
.venv/bin/python scripts/juris.py build --fond legi        # les deux sœurs, une passe
.venv/bin/python scripts/juris.py build --cookbook cookbooks/legi_fiscal_v1/legi_fiscal_v1.toml   # celle-ci seule
```

Rejouée seule, une sœur rapporte les textes de l'autre dans
`perimetre.en_base_hors_declaration` : en base, non lus par ce build, rien
n'est retiré.

## Sorties

| Chemin | Contenu |
|---|---|
| `$JURIS_DATA_ROOT/raw/legi/` | archives + `ledger.json` (SHA-256, taille, date) |
| `$JURIS_DB` | nœuds `fond='legi'` de `code` fiscal, colonnes `code`, `niveau` et `nota`, arêtes, `changelog`, `archives.perimetre` (union des sœurs), `renvois` |
