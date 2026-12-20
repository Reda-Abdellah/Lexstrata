# Cookbook `legi_social_v1`

Les **codes sociaux** tirés du fonds **LEGI** (codes et textes consolidés,
DILA), dans la même base que KALI : le Code du travail, le Code de la
sécurité sociale et le Code de l'action sociale et des familles. C'est le
niveau « loi et règlement » de la pyramide sociale (décision
[0006](../../docs/decisions/0006-du-general-au-specialise.md)) : celui vers
lequel les conventions collectives renvoient. Avec ces trois codes, la base
porte **94,95 %** des liens KALI vers un code (83,96 % avec le seul Code du
travail ; 95,0 % et 84,0 % sur les XML, §1.5 de
[`docs/07`](../../docs/07_generalisation.md)) ; mesures au §2.7 bis de
[`docs/02`](../../docs/02_these_et_architecture.md).

Anciennement `legi_code_travail_v1` (1.0.0, DATA-08 : Code du travail ; 1.1.0,
DATA-03 : étage 4). Renommé à la 1.2.0 (DATA-14), quand le périmètre est
devenu la pyramide sociale ; décision
[0016](../../docs/decisions/0016-idempotence-par-perimetre-legi-social.md),
proposée. 1.3.0 (DATA-13) : l'étage 1 garde le `NOTA` de chaque rédaction ;
décision [0019](../../docs/decisions/0019-nota-legi-lu-en-base-non-applique.md),
proposée.

Depuis DATA-15, LEGI a une seconde déclaration, **sœur** de celle-ci :
[`legi_fiscal_v1`](../legi_fiscal_v1/README.md) (CGI et annexes, LPF, CIBS,
douanes). `build --fond legi` rejoue les deux ensemble, en une passe par
archive ; les seuils de chacune se mesurent sur son seul périmètre ; rejouée
seule (`--cookbook`), celle-ci rapporte les codes fiscaux dans
`perimetre.en_base_hors_declaration` sans y toucher (décision
[0024](../../docs/decisions/0024-declarations-soeurs-un-fonds.md), proposée).

## Déclaration

[`legi_social_v1.toml`](legi_social_v1.toml) est ce que `build --fond legi`
exécute (décision
[0003](../../docs/decisions/0003-declaration-cookbook-toml-seuils-indicateurs.md)) :

| Étage | Appel | Ce qu'il fait |
|---|---|---|
| 1 `parsing` | `stage1_legi:LegiParser`, `textes = [CT, CSS, CASF]` | texte, subdivisions, articles, arêtes `contient` datées, liens de version, citations, concordances ; le rattachement principal de chaque article (`code`, lu dans `CONTEXTE/TEXTE@cid`) et son niveau (`loi` pour un article L., `reglement` pour R. et D., une annexe suivant l'article qu'elle annexe, à défaut la partie du code ; décision [0010](../../docs/decisions/0010-scope-v2-rattachements-types-niveau.md)) ; le `NOTA` de la rédaction (`nodes.nota`, DATA-13), lu ensuite par `juris/query/nota.py` sans être appliqué |
| 3 `chroniques` | `stage3_chronicle:build_chronicles` | le même étage que KALI, sans modification |
| 4 `resolution_renvois` | `stage4_renvois:resoudre_renvois` | renvois KALI → codes en base, table `renvois` (DATA-03, DATA-14 ; §2.5 de `docs/02`) ; le même étage que KALI, pour qu'un delta LEGI soit pris en compte |

Pas d'étage 2 : la datation de l'opposabilité par arrêté d'extension est
propre aux conventions collectives.

Le périmètre est un paramètre de la déclaration, pas une constante du code :
`textes` liste les `LEGITEXT` ingérés, reconnus sur le chemin de chaque
fichier de l'archive (la DILA range un article sous le répertoire de son
texte). **Ajouter un code, c'est ajouter un identifiant** : `build` sans
`--force` relit chaque archive déjà rejouée pour ce seul texte, dans l'ordre
de rejeu, et consigne ce qu'il a lu (`archives.perimetre`) ; le rejeu suivant
ne fait rien (DATA-14). Retirer un identifiant ne retire rien de la base : le
build le rapporte (`perimetre.en_base_hors_declaration`).

## Source

| | |
|---|---|
| Éditeur | DILA (Direction de l'information légale et administrative) |
| Fonds | LEGI, <https://echanges.dila.gouv.fr/OPENDATA/LEGI/> |
| Licence | Licence Ouverte 2.0 (Etalab), réutilisation commerciale permise |
| Publication | `Freemium_legi_global_<horodatage>.tar.gz` (global), `LEGI_<AAAAMMJJ-HHMMSS>.tar.gz` (delta) |
| Textes | `LEGITEXT000006072050` « Code du travail » (`ANCIEN_ID` `CTRAVAIL`), depuis le 3 janvier 1973 ; `LEGITEXT000006073189` « Code de la sécurité sociale » ; `LEGITEXT000006074069` « Code de l'action sociale et des familles », depuis le 23 décembre 2000 |

L'ancien Code du travail (avant le 1er mai 2008) est publié **dans le même
texte**, sous trois subdivisions de premier niveau : « Partie législative
ancienne », « Partie réglementaire ancienne - Décrets en Conseil d'Etat »,
« … - Décrets simples ». Il est donc ingéré. Le Code du travail applicable à
Mayotte (`LEGITEXT000006072052`, abrogé) et le Code du travail maritime
(`LEGITEXT000006072051`) sont d'autres textes, hors périmètre ; de même
l'ancien Code de la famille et de l'aide sociale (`LEGITEXT000006072637`),
que le CASF a remplacé en 2000.

Relevé sur l'instantané du 8 novembre 2026 (XML, §2.7 de `docs/02`) : la
sécurité sociale a cinq parties (législative ; réglementaire, décrets en
Conseil d'État, décrets simples, arrêtés ; « Annexes », en vigueur, dont les
tableaux des maladies professionnelles), l'action sociale trois (législative,
réglementaire, « Annexe »). Aucune n'est un « ancien code » : la notion reste
propre au Code du travail (`stage4_renvois._est_ancien`).

## Corpus ingéré

Au 7 décembre 2026 : instantané `Freemium_legi_global_20261108-140000.tar.gz`
(1 260 809 118 octets, 2 822 056 fichiers) et 31 deltas jusqu'au
`LEGI_20261205-212714.tar.gz`.

| | Code du travail | Sécurité sociale | Action sociale |
|---|---:|---:|---:|
| Nœuds | 52 958 | 40 912 | 11 949 |
| Rédactions d'articles (en vigueur au 2026-12-07) | 42 326 (11 602) | 34 204 (7 419) | 10 277 (3 692) |
| Chroniques (à plusieurs rédactions) | 21 914 (10 632) | 12 234 (7 420) | 4 670 (2 559) |

Chiffres complets au §2.7 (Code du travail) et au §2.7 bis (les trois codes)
de [`docs/02`](../../docs/02_these_et_architecture.md).

Seuils rapportés, non appliqués, mesurés sur LEGI au 7 décembre 2026 :

| Seuil | Mesure | Pourquoi |
|---|---|---|
| `chroniques_avec_chevauchement == 0` | 273 (84 du Code du travail, 189 des deux autres codes) ; 353 paires — non tenu | la source publie des rédactions qui se recouvrent |
| `chevauchements_consignes_pct >= 100` | 100 % — tenu | l'étage 3 consigne chaque chevauchement (DATA-06) |
| `nota_lu_pct >= 100` | 100 % — tenu (86 807 rédactions, 16 331 à `NOTA`) | une base rejouée avant DATA-13 n'a pas lu le `NOTA` : 0 %, `build --fond legi --force` |

## Exécution

```bash
.venv/bin/python scripts/juris.py sync  --fond legi --include-global --apply   # 1,4 Go
.venv/bin/python scripts/juris.py build --fond legi
```

`sync` descend tout LEGI (1,26 Go pour l'instantané) : l'archive est
immuable et sert de provenance, on ne la découpe pas. `build` la lit en flux
et n'ouvre que les fichiers du périmètre.

Les deux commandes sont idempotentes. L'ordre de rejeu se vérifie **par
fonds**, et **par texte** pour un rejeu partiel : un texte s'ajoute à toutes
les archives du fonds, dans l'ordre, ou le build refuse.

## Sorties

| Chemin | Contenu |
|---|---|
| `$JURIS_DATA_ROOT/raw/legi/` | archives + `ledger.json` (SHA-256, taille, date) |
| `$JURIS_DB` | nœuds `fond='legi'`, colonnes `code` (`Scope.code`), `niveau` et `nota`, arêtes, `changelog`, `archives` (et `perimetre`), `renvois` |
