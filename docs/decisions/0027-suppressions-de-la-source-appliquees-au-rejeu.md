# 0027 — Suppressions de la source : appliquées au rejeu, la liste avant les fichiers de son delta, le nœud retiré de `nodes` et gardé dans `suppressions`

- Date : 2026-12-07
- Statut : acceptée (Reda, 2026-12-07)
- Proposée à l'origine — prise en autonomie par DATA-17, **à valider par Reda**.
  Complète les décisions 0016 (idempotence par périmètre) et 0024
  (déclarations sœurs) ; ne les remplace pas.

## Contexte

Les deltas DILA portent, à leur racine, des listes de suppression
(`liste_suppression_kali.dat`, `liste_suppression_legi.dat`,
`liste_suppression_legi_dossier.dat`). `build` ne lisait que les `.xml` : une
rédaction que la source a supprimée restait en base, et se lisait en vigueur.
L'article 1904 du CGI (`LEGIARTI000049258365`, `ABROGE_DIFF` jusqu'au
2222-02-22), supprimé par le delta du 17 novembre 2026, se lisait **en vigueur
au 7 décembre 2026** ; Légifrance rend 404 (relevé de DATA-15).

Mesuré avant de choisir (§4 ter de [`03`](../03_sources_donnees.md), §2.10 de
[`02`](../02_these_et_architecture.md)) :

- **forme** : une ligne est un **chemin** de fichier, sans `.xml`, préfixé de
  `<fonds>/global/` ; une liste `_dossier` donne un répertoire de texte suivi
  de « D ». Les deux instantanés n'en portent aucune (aucun fichier non XML) ;
- **volume** : KALI 27 lignes (2 deltas sur 15) ; LEGI 1 631 lignes (24 deltas
  sur 31) : 1 539 fichiers (1 126 articles, 233 subdivisions, 90 `texte/version`,
  90 `texte/struct`) et 92 répertoires ;
- **sens, sur toutes les archives du miroir** (1 539 lignes de fichiers LEGI) :
  666 **déplacements** (l'identifiant republié à un autre chemin, le texte
  passé de `TNC_en_vigueur` à `TNC_non_vigueur`), 444 chemins jamais publiés
  dans le miroir, **356 chemins que le même delta publie aussi**, 71 retraits
  nets (26 articles, 45 subdivisions), 2 autres. Les 27 lignes KALI visent des
  fichiers absents de toutes les archives ;
- **Légifrance tranche l'ordre** : les articles que le même delta publie et
  supprime sont rendus (`LEGIARTI000053674048`, `LEGIARTI000043280962`), les
  déplacés aussi (`LEGIARTI000054042681`, `LEGIARTI000006368527`) ; les retraits
  nets rendent 404 (`LEGIARTI000049258365`, `LEGIARTI000049265782`,
  `LEGIARTI000050735028`, `LEGIARTI000055139417`), comme l'article KALI
  `KALIARTI000055126739` (« Pas de contenu disponible ») ;
- **en base** (copie d'intégration : KALI, trois codes sociaux, huit codes
  fiscaux) : 2 nœuds touchés, les articles 1904 et 1954 du CGI. Aucune ligne
  KALI ne touche un nœud.

Quatre formes étaient ouvertes pour consigner la suppression : un état, une
anomalie, une colonne, le journal des changements.

| | Garder le nœud, état `SUPPRIME` | Garder, anomalie | Garder, colonne `supprime_le` | **Retirer de `nodes`, garder la ligne ailleurs** |
|---|---|---|---|---|
| L'état de la source (`ABROGE_DIFF`) | perdu | gardé | gardé | gardé, dans la ligne retirée |
| Ce que la base rend | chaque lecteur doit connaître l'état | chaque lecteur doit lire l'anomalie | chaque lecteur doit filtrer | **aucun lecteur n'a à changer** |
| Lecteurs à modifier | `pit` (`_VALIDITY`), étages 3 et 4, `Lecture`, articulation, fait générateur, index, banc | idem | idem | aucun ; `Lecture` le **dit** |
| Une anomalie est | — | une incohérence de la source ; une suppression n'en est pas une (CLAUDE.md) | — | — |
| Un lecteur oublié | rend la rédaction | rend la rédaction | rend la rédaction | ne la voit pas |

## Décision

1. **Une suppression est un événement daté de la source, appliqué au rejeu,
   pour tous les fonds.** `build` lit les listes dans la même passe que les
   fichiers (`Mirror.iter_members`, `.xml` et `.dat`), et les applique après
   les fichiers de leur archive, archive par archive dans l'ordre du rejeu
   (`juris/cookbook/suppressions.py`). Elles valent pour le fonds entier,
   quelle que soit la déclaration rejouée.
2. **La liste d'un delta vaut avant ses fichiers** : un fichier que le même
   delta publie au chemin supprimé le remplace. Appliquée après eux, la règle
   s'écrit : un nœud est retiré s'il est en base, **lu à ce chemin** (clé :
   chemin dans le fonds, sans horodatage ni `.xml`), et écrit pour la dernière
   fois par une archive **antérieure** au delta. Lu à un autre chemin : un
   déplacement, gardé. Écrit par ce delta ou un postérieur : gardé.
3. **Le nœud retiré quitte `nodes`** ; sa ligne entière est gardée, en JSON,
   dans la table `suppressions` ; le journal des changements reçoit
   l'événement `deleted` (archive du delta, empreinte du texte retiré). La
   base ne rend plus la rédaction, **à aucune date** : elle dit ce que la
   source publie à sa dernière archive, et en droit l'absence d'un texte se lit
   comme son inexistence. Ce n'est pas une coupe à la date de suppression
   (« en vigueur jusqu'au 17 novembre ») : la source ne dit pas que la
   rédaction a cessé de s'appliquer ce jour-là, elle la retire ; la garder
   avant cette date laisserait l'affirmation fausse sur le passé.
4. **Chaque ligne est consignée** dans `suppressions`, avec sa provenance
   (archive, date du delta, fichier de liste, numéro de ligne, SHA-256 de la
   liste) et son effet : `retire`, `absent`, `hors_perimetre`, `deja_retire`,
   `autre_chemin`, `republie_meme_delta`, `republie_depuis`, `structure`
   (`texte/struct` d'un texte lu : des arêtes, sans nœud), `dossier`,
   `illisible`. Le périmètre ne sert qu'à expliquer une ligne sans nœud : un
   nœud en base est retiré quelle que soit la déclaration rejouée. Un
   répertoire supprimé donne une ligne par nœud retiré. Une ligne `retire` ne
   change plus d'effet.
5. **Un nœud retiré puis republié revient** (événement `restored`). Rejouer une
   archive déjà journalisée (`--force`) ne journalise rien de plus.
6. **Idempotence** : rejouer sans changement amont n'écrit aucune ligne. Une
   archive rejouée avant DATA-17 (`archives.suppressions` à `NULL`, colonne
   ajoutée à la première écriture) voit ses listes lues seules au build
   suivant, sans `--force` ; un instantané n'est pas relu. Un texte ajouté au
   périmètre (rejeu partiel, décision 0016) voit les lignes qui le concernent
   appliquées dans la même passe.
7. **Les arêtes ne sont pas retirées.** Elles ne portent pas de provenance :
   une arête vers ou depuis un nœud retiré peut venir d'un autre fichier
   toujours publié. Limite antérieure à DATA-17 : une arête que la source ne
   publie plus (fichier republié sans elle, ou supprimé) reste en base.
8. **`Lecture` le dit** : lire un identifiant retiré, ou l'historique d'une
   chronique dont une rédaction l'a été, rend un avertissement daté et sourcé
   (`PointInTime.suppressions_de`).

## Conséquences

Mesuré sur `agents/DATA-17.sqlite` (§2.10 de `02`) :

- **LEGI** : 1 631 lignes consignées (1 607 hors périmètre, 22 absentes :
  chemins du CGI qu'aucune archive du miroir n'a publiés, 2 retraits) ;
  **2 nœuds retirés** : l'article 1904 (`LEGIARTI000049258365`, sa seule
  rédaction : l'article n'a plus de rédaction en base, comme sur Légifrance)
  et la rédaction de 1954 `LEGIARTI000049265782` (sa chronique garde
  `LEGIARTI000006313386`, [1950-04-30 → 1982-01-01[, ce que Légifrance
  affiche).
- **KALI** : 27 lignes, toutes `absent` ; étage 2 inchangé (23 168
  créateurs, 81,55 %).
- **Rien d'autre ne bouge** : les 624 662 autres nœuds, chroniques,
  anomalies, colonnes de l'étage 2, arêtes, renvois, rattachements, archives
  identiques ligne à ligne (empreintes avant/après) ; étages 2, 3, 4 et 6 :
  0 ligne écrite ; index plein texte : 2 documents retirés ; 3 arêtes pointent
  désormais vers un nœud absent (deux `contient` de subdivisions, une
  `remplace_version`).
- **Rejeu suivant** : 0 ligne, sur les deux fonds. Coût : la lecture des
  listes des archives déjà rejouées, une fois (LEGI 155 s et KALI 398 s,
  étages de base compris, machine chargée) ; ensuite rien.
- **Rejeu complet = rejeu incrémental** : les huit codes fiscaux rejoués
  depuis zéro, listes appliquées dans l'ordre, donnent les mêmes 55 520 nœuds
  fiscaux, ligne à ligne, et les mêmes 1 631 lignes de suppression que la
  copie qui les a lues après coup.
- **Banc v1, condition (c)** : 194/200, 1 affirmation fausse, fichier de
  réponses identique octet pour octet à celui de DATA-15 (le banc v1 ne
  porte que sur KALI).
- Tests : `tests/test_suppressions.py` (listes réelles des deltas du 17 et du
  20 novembre et du 24 novembre KALI, rédactions réelles des articles 1904 et
  1954 ; rejeu complet, idempotence, `--force`, base d'avant DATA-17, sœur
  ajoutée, remplacement dans le même delta, déplacement, republication,
  KALI, mesure à blanc).

Retour arrière :

- Retirer l'appel `supp.appliquer` de `run.build` (deux endroits) : `build`
  ne lit plus les listes. Pour rendre les nœuds retirés à `nodes` : réinsérer
  `suppressions.noeud` (JSON d'une ligne de `nodes`) pour les lignes
  `retire`, effacer les événements `deleted`/`restored` du journal, la table
  `suppressions` et la colonne `archives.suppressions`, puis rejouer les
  étages de base. Ou rejouer depuis zéro avec le code d'avant.
- **Coupe à la date de suppression** (option écartée au point 3) : garder le
  nœud et rendre « hors vigueur » à partir de la date du delta. Possible sans
  perte : la ligne gardée porte tout ce qu'il faut.
