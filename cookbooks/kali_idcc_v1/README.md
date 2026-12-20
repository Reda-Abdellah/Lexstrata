# Cookbook `kali_idcc_v1`

Pipeline reproductible sur le fonds **KALI** (conventions collectives,
DILA). Corpus pilote du projet : le plus petit fonds réellement normatif
qui concentre les trois difficultés du domaine — temps, champ d'application,
hiérarchie.

## Pourquoi KALI et pas LEGI

| | KALI | LEGI |
|---|---|---|
| Taille (global) | 184 Mo | 1,2 Go |
| Versionnement par article | oui | oui |
| Champ d'application variable | **oui** (IDCC, extension, géographie) | marginal |
| Opposabilité conditionnée à un acte externe | **oui** (arrêté d'extension) | non |

La colonne qui décide est la dernière : sur LEGI, « en vigueur » suffit à peu
près. Sur KALI, non — et c'est exactement la nuance qu'un assistant
généraliste perd.

## Déclaration

[`kali_idcc_v1.toml`](kali_idcc_v1.toml) est ce que `build --fond kali`
exécute : le parseur, les étages appliqués à la base, et les seuils rapportés
en fin de build. Elle est lue par `juris/cookbook/declaration.py` ; une clé que
le code ne lit pas y est refusée (décision
[0003](../../docs/decisions/0003-declaration-cookbook-toml-seuils-indicateurs.md)).
Le descriptif ci-dessous n'y figure donc pas.

Seuils sur le fonds complet (global + 15 deltas) : rapportés, non
appliqués. Aucun n'était tenu le 2 décembre 2026 ; le troisième l'est
depuis le 6 décembre (DATA-06).

| Seuil | Mesure | Pourquoi |
|---|---|---|
| `extension_datee_pct >= 85` | 81,93 % (123 874 / 151 201), 2 décembre | 3 510 textes étendus publiés sans libellé d'extension ; la grammaire couvre 99,9 % des libellés existants |
| `chroniques_avec_chevauchement == 0` | 1 980 chroniques sur 19 565 multi-rédactions ; 2 220 paires | source : 591 doublons d'intervalle, 185 au même début, 1 444 recouvrements partiels |
| `chevauchements_consignes_pct >= 100` | 100 % (2 220 / 2 220), 6 décembre ; 0 % le 2 | l'étage 3 consigne chaque chevauchement sur ses deux rédactions |

Rapportés aussi, sans seuil : 1 378 trous dans 1 318 chroniques, consignés
eux aussi depuis le 6 décembre.

## Anomalies consignées

Une incohérence de la source se consigne dans `anomalies`, sur le nœud ; elle
ne corrige pas une date et n'écarte pas le nœud. Trois formes, au
6 décembre 2026 sur le fonds complet :

| Forme | Écrite par | Fonds complet |
|---|---|---|
| `validite_inversee:<début>><fin>` | étage 1 : début postérieur à la fin, fin neutralisée | 858 rédactions |
| `chevauchement:<début>/<fin>:<voisine>` | étage 3 : deux rédactions consécutives d'une chronique en vigueur ensemble | 2 220 paires, 4 440 anomalies |
| `trou:<début>/<fin>:<voisine>` | étage 3 : aucune rédaction en vigueur entre la fin de l'une et le début de la suivante | 1 378 paires, 2 756 anomalies |
| `renvoi_contredit:<numéro>:<identifiant>` | étage 4 (DATA-03) : un lien de la source vise le Code du travail, le texte de la rédaction rattache ce numéro à un autre code | 60 liens, 45 rédactions |

`<début>/<fin>` est l'intervalle semi-ouvert, en notation ISO 8601, que
l'anomalie concerne ; `<voisine>` est l'identifiant de l'autre rédaction de
la paire, qui porte la même anomalie avec l'identifiant de la première. Les
paires sont lues comme la mesure les lit : rédactions consécutives dans
l'ordre des débuts, borne inconnue ignorée. 6 905 rédactions portent une
anomalie d'intervalle, dont 291 en portent deux. L'étage 3 recalcule les
siennes à chaque build : celles qu'un delta rend fausses disparaissent,
celles de l'étage 1 restent en tête de liste, et un rejeu sans changement
n'écrit aucune ligne.

Ce que les mesures disent de ces paires :

- **Chevauchements.** Les deux textes diffèrent dans 2 094 paires sur 2 220,
  et dans 517 des 591 doublons d'intervalle : ce sont des conflits de
  rédaction, pas des copies. Dans 1 455 paires, la seconde rédaction tient
  entière dans la première ; dans 48, son intervalle est vide (début égal à
  la fin). Limite de la lecture consécutive : 270 paires non consécutives se
  recouvrent aussi, dans 211 chroniques toutes déjà comptées ; chacune touche
  une rédaction qui porte une anomalie.
- **Trous.** Largeur médiane 258 jours (p10 33, p90 672, 30 d'un seul jour).
  Dans 1 329 cas sur 1 378, la rédaction qui précède le trou est `REMPLACE` ou
  `MODIFIE` : la source annonce une suite qui ne commence pas à la date de
  fin. Les 49 autres suivent une rédaction abrogée (30), dénoncée (8),
  `VIGUEUR_ETEN` mais datée d'une fin (6) ou périmée (5).
- **Banc EVAL-01.** Les huit questions dont la vérité est « non
  déterminable » pour trou (6) ou chevauchement (2) tombent toutes dans une
  fenêtre consignée, sur les deux rédactions de la chronique attendue.
  `pit` les lit depuis ACCES-03 (décision 0013) : non déterminables à toute
  date de la fenêtre, et (c) passe de 185 à 193 réponses justes.

## Rattachements (étage 1 et étage 6, DATA-10)

Décision [0010](../../docs/decisions/0010-scope-v2-rattachements-types-niveau.md).
L'étage 1 lit le **rattachement principal** de chaque article dans son
propre XML (`CONTEXTE/CONTENEUR@cid` → `nodes.conteneur`, hors des
`parents`) et le **niveau** de la norme (`nodes.niveau` : `branche` pour une
convention, `accord_interprofessionnel`, `accord_professionnel` ou `branche`
pour un conteneur `TI`, selon le début de son titre). L'étage 6
(`stage6_rattachements:deriver`) lit dans la base ce que d'autres fichiers
disent de l'article et l'écrit dans la table `rattachements` :
`texte_attache` quand le conteneur d'une autre convention liste son texte,
`brochure` quand un accord `TI` partage une brochure JO avec une convention
(lien éditorial, jamais un critère d'application). Mesures au §2.5 bis de
`docs/02`.

## Source

| | |
|---|---|
| Éditeur | DILA (Direction de l'information légale et administrative) |
| Fonds | KALI, <https://echanges.dila.gouv.fr/OPENDATA/KALI/> |
| Licence | Licence Ouverte 2.0 (Etalab), réutilisation commerciale permise |
| Base légale | arrêté du 24 juin 2014 |
| Publication | `Freemium_kali_global_<horodatage>.tar.gz` (global), `KALI_<AAAAMMJJ-HHMMSS>.tar.gz` (delta) |
| Relevé du 2026-11-30 | dernier global `Freemium_kali_global_20261108-140000.tar.gz` (184 Mo), 15 deltas listés |

## Corpus ingéré

Celui des mesures de `docs/02` depuis le 1ᵉʳ décembre 2026 : global
`Freemium_kali_global_20261108-140000.tar.gz` et 15 deltas jusqu'au
2026-11-30, soit 517 292 fichiers XML. Première campagne, conservée pour les
comparaisons de `docs/02` : 11 deltas depuis le 2026-11-16, 5,7 Mo
compressés.

## Exécution

```bash
.venv/bin/python scripts/juris.py sync  --fond kali --since 2026-11-16 --apply
.venv/bin/python scripts/juris.py build --fond kali
```

Les deux commandes sont idempotentes : relancées sans nouveauté amont, elles
ne font rien. `--force` pour rejouer malgré tout.

## Passage à l'échelle

```bash
.venv/bin/python scripts/juris.py sync --fond kali --include-global --apply
```

184 Mo. À ne pas lancer sous `/home` (voir `docs/03`).

## Sorties

| Chemin | Contenu |
|---|---|
| `$JURIS_DATA_ROOT/raw/kali/` | archives + `ledger.json` (SHA-256, taille, date) |
| `$JURIS_DATA_ROOT/derived/juris.sqlite` | nœuds, arêtes, `changelog`, `archives` |

Le registre et le journal sont la piste d'audit : qui est apparu, quand, et
ce qui a changé.
