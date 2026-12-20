# 0007 — Accès : lecture seule, plein texte après les filtres, sorties typées à décompte obligatoire

- Date : 2026-12-06
- Statut : acceptée (Reda, 2026-12-07, validée en bloc avec les décisions proposées 0007 à 0025)
- Proposée à l'origine, prise en autonomie par l'agent d'ACCES-01 (vague 1,
  décision 0006) ; à valider par Reda. Numéro provisoire : à renuméroter à
  l'intégration si une autre décision l'a pris.

## Contexte

Un modèle doit interroger la base sans pouvoir s'y tromper (EPIC-ACCES).
Avant ACCES-01, `PointInTime` ouvrait la base en écriture (schéma, WAL), la
seule recherche de texte était un `LIKE`, aucune méthode ne lisait un article
par identifiant, et la sortie était du texte. Après ACCES-01 viennent un
serveur MCP, adaptateur mince (ACCES-02), puis LEGI dans la même base
(DATA-08) et un `Scope` généralisé (DATA-10). Mesures au §3.4 de
[`02`](../02_these_et_architecture.md).

## Décision

1. **Lecture seule par défaut.** `PointInTime(chemin)` ouvre la base par
   l'URI `mode=ro`, avec `query_only` ; une base absente est une erreur. Un
   code qui écrit (tests, `build`) passe un `Store` déjà ouvert. Toutes les
   commandes de lecture de `juris.py` passent par là.
2. **Index plein texte FTS5 dans la base**, sans contenu (le texte reste
   dans `nodes`), colonnes `texte` et `titres` (chemin et titre de
   l'article), tokeniseur `unicode61 remove_diacritics 2`. Une table de
   correspondance à clé `INTEGER PRIMARY KEY` relie l'index aux nœuds : le
   `rowid` implicite de `nodes` peut changer à un `VACUUM`, pas elle. Elle
   porte l'empreinte de ce qui est indexé : rejouer sans changement n'écrit
   rien. Mesuré sur un article sur dix avant de choisir : 17,3 Mo (texte
   seul), 22,1 Mo (avec titres, retenu), 80,5 Mo (contenu recopié).
3. **L'index est une structure d'accès, pas un étage du corpus.** `build` le
   met à jour après les étages déclarés, pour tous les fonds de la base, sans
   entrée dans la déclaration TOML (comme les index SQL du schéma) ;
   `juris.py index` le rejoue seul.
4. **Le plein texte est un filtre de plus**, jamais un premier tri. Il
   restreint l'ensemble désigné par les filtres exacts ; BM25 n'ordonne que
   ce qui reste ; la coupe vient après. Toute réponse de recherche dit
   combien de rédactions chaque filtre a retirées (`entonnoir`).
5. **Contrat de sortie** : `juris/query/sorties.py`, version 1.0. Chaque
   réponse a un `decompte` obligatoire, validé (sous opposabilité : retenus,
   écartés pour raison connue et non déterminables font le total des
   articles en vigueur), où chaque motif du mode figure à zéro compris.
   L'inconnu est `None` (`accords_lies_par_brochure: null` = non calculé).
   `idcc` et `code` sont optionnels partout ; `code` n'est pas encore servi
   (DATA-10). Les méthodes de `juris/query/lecture.py` portent les noms des
   outils prévus pour ACCES-02.

## Conséquences

- La base grossit de 250,6 Mo (1 639,5 → 1 899,0 Mo) ; l'index se construit
  en 39,6 s, et 1,6 s sans changement.
- La base de référence n'a pas d'index tant qu'elle n'est pas rebâtie :
  `recherche` y rend une erreur explicite, sans repli sur un autre moyen.
- Un champ de sortie retiré ou renommé change `VERSION_SORTIES`.
- Revenir en arrière : supprimer les tables `nodes_fts*` et l'appel dans
  `run.py` ; rouvrir en écriture en passant `Store(chemin)` à `PointInTime`.
