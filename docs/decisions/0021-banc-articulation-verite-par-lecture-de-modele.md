# 0021 — Banc de l'articulation : une vérité du rattachement lue par un modèle, deux lectures publiées, le module mesuré tel qu'il est

- Date : 2026-12-07
- Statut : acceptée (Reda, 2026-12-07, validée en bloc avec les décisions proposées 0007 à 0025)
- Proposée à l'origine — prise en autonomie par EVAL-03, à valider par Reda

## Contexte

EVAL-03 doit mesurer le rattachement d'un article de branche à une matière
des blocs (décision [0015](0015-articulation-chaine-datee-qui-ne-tranche-pas.md))
contre une vérité indépendante d'au moins 200 articles. Aucun juriste n'est
disponible dans la session. Les échantillons de DATA-11 avaient été tirés au
fil des corrections et lus par l'agent qui écrivait les règles.

Mesuré sur la base d'intégration (§4 de
[`08`](../08_banc_articulation.md)) :

- sur 225 articles tirés à trois dates, 49 des 135 articles que le module
  rattache sont, à la lecture, des clauses de forme (préambule, dépôt, date
  d'effet) d'un accord sur la matière ; le module n'en signale que 17 comme
  `article_de_forme`, par leur titre ;
- la précision dépend donc de ce qu'on appelle « se rapporter à la
  matière » : 95,7 % des couples rendus si une clause de forme d'un accord
  sur la matière compte, 59,0 % si seule compte une stipulation qui règle la
  matière.

## Décision

1. **La vérité du rattachement est une lecture par un modèle de langue**
   (Claude Opus 5.5 par `claude -p`, sans outil, sans la sortie du module ni
   la strate, sur une grille écrite dans `juris/eval/banc_articulation.py`),
   figée par son sha256. Elle mesure les règles déterministes du module. Elle
   **ne suffit pas à valider un rattachement par LLM** (étage 5,
   décision 0015, point 6) : un lecteur de même nature noterait son
   semblable. Avant d'y recourir, une relecture humaine d'une partie de la
   vérité est un préalable.
2. **Deux lectures sont publiées, côte à côte** : « se rapporte à la
   matière » (stipulation, clause de forme ou d'articulation d'un accord sur
   la matière), qui est la formulation de la tâche ; « règle la matière »
   (stipulation seule), qui dit combien de rattachés sont des clauses de
   forme. Aucune des deux n'est retenue seule.
3. **La vérité des questions datées vient de Légifrance**, transcrite
   rédaction par rédaction (`REDACTIONS_LEGIFRANCE`), jamais du module.
4. **Le banc ne modifie pas le module.** Les écarts mesurés deviennent des
   suites, chacune déterministe et mesurable : l'article 45 de la loi
   n° 2004-391 absent des limites de 2004 à 2017 ; le motif « mutualisation »
   qui prend la mutualisation des risques de prévoyance pour celle des fonds
   de la formation ; les préambules et clauses de forme non signalés ; les
   barèmes titrés « salaires » sans « minima ».

## Conséquences

- Les chiffres du rattachement de `docs/08` se lisent avec cette limite,
  écrite en tête du §4.
- Une passe de vérité coûte environ 244 000 jetons d'entrée et 30 000 de
  sortie (23 invocations, Opus), sur l'allocation du compte.
- Revenir en arrière : retirer cette décision ; le banc garde ses fichiers
  figés, et une vérité relue par un juriste prendrait le nom `verite_v2`
  sans effacer la première.
