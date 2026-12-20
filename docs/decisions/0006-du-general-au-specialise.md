# 0006 — Du général au spécialisé : loi, accords interprofessionnels, branche, entreprise, tous datés

- Date : 2026-12-06
- Statut : acceptée

## Contexte

Le MVP est en place : KALI complet en base, opposabilité datée (étage 2),
chroniques (étage 3), requête *point-in-time*, et un banc qui la mesure
(EVAL-01 : 185 réponses justes sur 200 pour la base, 99 pour un RAG naïf,
32 pour un modèle seul).

Orientation donnée par Reda le 2026-12-06 : aller au-delà, inclure le Code
du travail et généraliser. La force du projet est de pouvoir descendre **du
plus général au plus spécialisé**, avec le versionnement de chaque niveau.

C'est la suite de la décision 0001 (non publiée : généraliser en profondeur
avant la largeur), pas son abandon : la profondeur, en droit social, c'est la pyramide entière.

| Niveau | Fonds DILA | État au 2026-12-06 |
|---|---|---|
| loi et règlement (Code du travail) | LEGI | absent ; 31,2 % des articles KALI y renvoient |
| accords nationaux interprofessionnels, accords professionnels | KALI, conteneurs `TI` | en base, situés par brochure (décision 0005) |
| branche | KALI, conteneurs `IDCC` | en base, opposabilité datée |
| entreprise | ACCO | non relevé |

`DATA-02` faisait attendre l'ingestion de LEGI derrière le serveur MCP
(`ACCES-02`), pour que le contrat d'outils survive au changement de `Scope`.
Ce contrat est déjà écrit pour cela (`idcc` et `code` optionnels) ; seule la
généralisation de `Scope` le touche.

## Décision

1. **Cible** : chaque niveau de la pyramide est un fonds, avec son cookbook,
   ses étages idempotents et les mêmes garanties (`Validity`, `Scope`,
   `Provenance`, anomalies). Le niveau d'une norme devient une donnée.
2. **DATA-02 est scindée** et annulée :
   - `DATA-08` ingère LEGI, limité au Code du travail, et rend le moteur
     multi-fonds ; elle n'attend plus `ACCES-02` ;
   - `DATA-10` généralise `Scope` (rattachement multiple, population,
     territoire, niveau), après `DATA-05` et `DATA-08`.
3. **Le niveau entreprise se mesure avant de s'ingérer** : `DATA-09` relève
   ACCO (volume, structure, métadonnées, liens vers les IDCC), sans écrire
   en base.
4. **L'articulation des niveaux** (`DATA-11`) restitue, à une date, la chaîne
   des normes et le bloc de matières dont relève la question, tel que les
   articles L. 2253-1 à L. 2253-3 en vigueur à cette date le définissent.
   Elle ne tranche pas un cas : pas de conseil juridique.
5. **Dix étapes, en vagues parallèles**, chacune menée par un agent dans son
   propre worktree et sa propre copie de la base, intégrées sur la branche
   `suite-dix-etapes` ; master n'est modifié qu'à la demande de Reda.

| Vague | Tâches | Pourquoi ensemble |
|---|---|---|
| 1 | DATA-07, ACCES-01, DATA-08, DATA-06, DATA-09 | dépendances fermées, fichiers peu communs |
| 2 | DATA-05, ACCES-02, DATA-03 | après ACCES-01, DATA-07 et DATA-08 |
| 3 | DATA-10 | après DATA-05 et DATA-08 |
| 4 | DATA-11 | après DATA-03 et DATA-10 |

## Conséquences

- Pendant les vagues, la base de référence
  (`JURIS_DATA_ROOT/derived/juris.sqlite`) reste figée : chaque agent
  travaille sur une copie, et l'intégration rebâtit une base commune.
- Les décisions à soumettre de chaque tâche sont prises par l'agent quand
  elles sont réversibles, avec les chiffres et les alternatives au journal,
  marquées « à valider par Reda ». Le principe qui les guide est celui du
  banc : une affirmation fausse coûte plus qu'un « non déterminable » motivé.
- Après la vague 4 : banc de la chaîne en langue naturelle (EVAL-02), puis
  un banc qui mesure l'articulation des niveaux ; ingestion d'ACCO si le
  relevé la justifie.
