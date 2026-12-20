# 0032 — « En vigueur, pas encore applicable » : un avertissement tiré du `NOTA`, sous quatre conditions mesurées

- Date : 2026-12-07
- Statut : acceptée (Reda, 2026-12-20) : les quatre conditions, le contrat 1.5, le skill `juris` inchangé
- Proposée à l'origine (DATA-22 ; prise en autonomie la nuit du 7 décembre, à valider par Reda)
- Le principe est décidé par Reda (7 décembre) : un avertissement seulement,
  sans changer la rédaction désignée, la liste, le décompte ni l'opposabilité,
  et rien quand la date d'application n'est pas rendue. Le reste de cette
  décision est proposé : les conditions de l'avertissement, sa place dans le
  contrat de sortie et les sorties qui le portent.
- Complète [0019](0019-nota-legi-lu-en-base-non-applique.md) (point 5) ; ne
  la remplace pas.

## Contexte

DATA-13 lit en base le `NOTA` de LEGI et sa date d'application
(`nota.date_application`), sans l'appliquer (0019). CLAUDE.md : « En vigueur
n'est pas applicable ». DATA-22 doit le dire pour une rédaction en vigueur à
la date de la question dont le `NOTA` fixe une date d'application postérieure.

Prise à la lettre, la règle avertit des rédactions à tort (base de référence,
toutes les phrases relues à la main) :

- le `NOTA` en base est celui du **dernier état du fichier**. La loi
  n° 2018-771 l'a ajouté à neuf rédactions de L. 6232-2 à L. 6232-10, en
  vigueur depuis 2008 ou 2014. Lu au 2015-01-01, il les dirait pas encore
  applicables ;
- une date égale à la **fin de la vigueur**, ou postérieure, est celle de ce
  qui clôt la rédaction : abrogation différée, nouveau code, décision
  d'inconstitutionnalité à effet différé ;
- une phrase de **maintien** (« continuent de produire leurs effets après
  le… ») ou de **décret** (« à une date fixée par décret et, au plus tard,
  le… ») ne date pas l'application de la rédaction.

## Décision

1. **Quatre conditions.** Une rédaction LEGI en vigueur à la date (règles de
   `PointInTime`, fenêtres consignées comprises) est avertie si toutes sont
   remplies :
   - son `NOTA` donne une date d'application unique, postérieure à la date ;
   - cette date tombe dans la vigueur, après son début
     (`Nota.application_differee`, 0019) ;
   - la phrase qui la porte ne cite pas de texte postérieur à la date
     (`nota.texte_cite_le_plus_recent` : une date écrite après le nom ou le
     numéro du texte, sinon l'année du numéro, qui sert de borne basse) ;
   - cette phrase n'est ni un maintien ni un renvoi à un décret
     (`nota.application_a_la_date`).

   Dans tous les autres cas, **rien** : plusieurs dates de début, ou une
   forme sans date de début (décret, publication, événement, année seule),
   ne donnent pas d'avertissement.
2. **Un champ et un avertissement, par ajout.** Le champ
   `a_la_date.pas_encore_applicable` porte la date, la forme, les faits
   visés, la phrase du `NOTA`, son empan et l'élément. Il est omis quand il
   est nul. L'avertissement de la réponse porte la date, la phrase et la
   provenance de chaque rédaction (archive, fichier, SHA-256), un par phrase
   de `NOTA`. Une phrase le suit : le silence ne vaut pas applicabilité.
3. **Partout où `a_la_date` est calculé.** Le champ est servi par
   `PointInTime.pas_encore_applicable` et par `Lecture` : `norme_a_date`,
   donc `rechercher` et `non_determinables`, et `lire_article` et
   `historique_article` avec une date. La ligne de commande l'écrit en texte
   (`pit`, `recherche`, `lire`) et dans `--json`. L'outil MCP le reçoit, et
   la description de `norme_a_date` dit d'en restituer la phrase.
   L'articulation, qui a son propre `ALaDate`, ne change pas.
4. **Contrat de sortie 1.5**, par ajouts (règle de `sorties.py`). Une réponse
   qui porte le champ est en 1.5. Une réponse sans rédaction concernée est
   inchangée **à l'octet** et garde sa version (1.2, ou 1.4 avec un fait
   générateur). C'est testé sur les quinze commandes et outils de
   `tests/fixtures/fait_generateur/sorties_avant.json`. `VERSION_OUTILS` ne
   change pas : aucun argument n'est ajouté.
5. **Vue courte** : dans les listes, le champ est réduit à la date, la forme
   et les faits. La phrase et la provenance sont dans l'avertissement, et
   `lire_article` avec la date rend le détail. Le schéma de sortie de l'outil
   n'exige que ces champs.

## Mesures (§2.7 ter de `02`, base de référence, lecture seule)

Rédactions averties, toutes LEGI ; entre parenthèses, les justes après
relecture à la main :

| Règle | 2026-12-07 | 2020-01-01 | 2015-01-01 |
|---|---:|---:|---:|
| date d'application unique postérieure (lettre de la tâche) | 45 | 22 | 51 |
| …dans la vigueur, après son début | 40 | 15 | 28 |
| …sans texte cité postérieur | 40 | 12 | 13 |
| **…ni maintien ni décret : retenue** | **39 (39)** | **11 (8)** | **12 (11)** |

Par code, aujourd'hui : sécurité sociale 35, CGI 2, LPF 1, CIBS 1, Code du
travail 0. Les 217 rédactions du Code du travail à application différée
(0019) s'appliquent toutes déjà.

Ce que l'avertissement tait :

- plusieurs dates de début dont l'une est postérieure à la date : 13, 27 et
  45 rédactions ;
- une forme sans date de début : 1 830, 1 319 et 846 rédactions.

La règle retenue avertit 58 rédactions justes sur 62, aux trois dates. Les
quatre fausses portent la date d'un autre régime, sans texte daté (302 Q,
158 novodecies deux fois), ou une date de statut lue comme un début
(L. 313-11-2 CASF).

Coût : deux lectures par rédaction LEGI en vigueur listée. Une rédaction
avertie ajoute 838 caractères en sortie complète et 532 en vue courte. Banc
fiscal, condition (c) : 115 réponses identiques à celles de la base de
référence. `make check` est vert.

## Alternatives écartées

- **La lettre de la tâche** : au 2015-01-01, elle avertit 51 rédactions.
  Parmi elles, 15 anachronismes (tous à tort), un plafond de décret, et
  23 dates de fin de vigueur ou au-delà, le plus souvent à tort.
- **Garder la fin de vigueur ou l'après** (5, 7 et 23 rédactions) : c'est le
  plus souvent la date de ce qui clôt la rédaction, et avertir y dirait le
  contraire du droit. La perte est mesurée : au moins quatre rédactions dont
  une partie s'applique vraiment plus tard ne sont pas averties au
  2015-01-01 (L. 911-7 CSS ; 50-0, 93 et 231 ter du CGI).
- **Avertir aussi pour plusieurs dates toutes postérieures** (1, 2 et
  2 rédactions, dont L. 911-8 CSS au 2014-01-01) : écarté. Reda a décidé :
  rien quand `date_application` n'est pas rendue.
- **Corriger la grammaire** (« et, au plus tard, le… » entre virgules lu
  comme un début) : à part. La correction change `date_application`, que lit
  aussi l'articulation (DATA-21 en cours). La condition « décret » couvre les
  deux cas mesurés.
  **2026-12-20, DATA-23** : la grammaire est corrigée (« au plus tard » entre
  virgules, et avant « du », est un plafond). Les rédactions averties restent
  les mêmes : 39, 11 et 12. Les deux cas écartés par la condition « décret »
  (L. 165-1-1-1 CSS au 2020-01-01, L. 133-6-7-2 CSS au 2015-01-01) n'ont plus
  de date d'application, si bien que la condition n'écarte plus rien aux
  trois dates. Elle reste comme garde. Les chiffres plus haut sont ceux du
  7 décembre ; la mesure d'après est au §2.7 ter de `docs/02`.
- **Un avertissement sans champ** : la version n'aurait pas changé, mais un
  client n'aurait pu rattacher l'avertissement à la rédaction qu'en lisant
  du texte libre. Le champ coûte moins de 100 caractères en vue courte.

## Conséquences

- Restent à trancher par Reda : les quatre conditions (la seule de la
  tâche est « date unique postérieure ») ; le numéro de version 1.5, qui peut
  croiser celui d'une autre tâche à l'intégration ; et le skill `juris`, qui
  n'est pas modifié. Le skill fait déjà restituer les avertissements.
- Une rédaction avertie reste listée, comptée et qualifiée comme avant : un
  client qui ignore l'avertissement lit la réponse d'avant.

Retour arrière :

- **L'avertissement** : faire rendre `None` à `PointInTime.pas_encore_applicable`
  rend les réponses d'avant, à l'octet (c'est ce que fait le test
  `sans_avertissement`) ;
- **une condition** : la retirer de `nota.application_a_la_date` ; la mesure
  (`python -m juris.query.nota … avertissement`) en donne l'effet par issue.
