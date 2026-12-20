# 0019 — Le `NOTA` de LEGI en base, sur la rédaction ; ses dates d'application lues à la demande, pas appliquées

- Date : 2026-12-07
- Statut : acceptée (Reda, 2026-12-07, validée en bloc avec les décisions proposées 0007 à 0025)
- Proposée à l'origine — prise en autonomie par DATA-13, à valider par Reda.
  Complète les décisions 0008 (LEGI) et 0016 (périmètre) ; ne les remplace
  pas.

## Contexte

Le `NOTA` des articles LEGI n'était pas ingéré (7 897 articles du Code du
travail en portent un dans l'instantané, §4 bis de
[`03`](../03_sources_donnees.md)). C'est pourtant là que la source écrit des
dates d'application que `DATE_DEBUT` n'a pas : la rédaction de L. 2253-3 est
en vigueur depuis le 22 décembre 2017, et son `NOTA` recopie l'article 16 IV
de l'ordonnance n° 2017-1385, qui fait cesser les clauses de branche à
l'égard des accords d'entreprise au 1er janvier 2018. DATA-11 l'avait recopié
en dur (`articulation.NOTA_RELEVES`). Quatre choix se posaient : où le
ranger, avec quelle provenance, comment distinguer « pas de `NOTA` » de « pas
lu », et que faire des dates qu'il porte.

Mesuré sur `agents/DATA-13.sqlite` (copie de la base d'intégration du
7 décembre), §2.7 ter de [`02`](../02_these_et_architecture.md) :

- 16 331 rédactions à `NOTA` dans les trois codes (Code du travail 7 907,
  sécurité sociale 6 893, action sociale 1 531), 4 396 textes distincts code
  par code ;
- une grammaire déterministe y lit une forme de date d'application dans
  92,1 % des cas au Code du travail (97,2 % des rédactions en vigueur), 83,3 %
  et 88,8 % dans les deux autres codes ; 40 sur 40 dates et bornes justes sur
  le dernier tirage de `NOTA` distincts ; la plupart des échecs ne portent pas
  de date d'application (champ, territoire, note éditoriale, décision d'une
  juridiction) ;
- 217 rédactions du Code du travail en vigueur au 7 décembre ont une date
  d'application lue postérieure à leur entrée en vigueur ; 1 993 rédactions
  de l'ancien code portent la date du nouveau (1er mai 2008), qui les clôt.

## Décision

1. **Une colonne de la rédaction**, `nodes.nota`, et un champ
   `NormNode.nota`, hors de `text` : le `NOTA` n'est pas la norme, et le
   mêler au texte changerait `text_hash` et le journal. Lu par l'étage 1 LEGI
   sur les articles et les textes (`lire_nota`, `NOTA/CONTENU`), normalisé
   comme le texte. Colonne ajoutée à la première écriture de nœuds, jamais à
   la lecture.
2. **Trois états** : `NULL` non lu (KALI, subdivision LEGI, nœud écrit avant
   DATA-13), `''` lu et vide, sinon le texte. Même convention que `brochures`
   (DATA-05). En droit, l'absence d'un texte se lit comme son inexistence :
   la base ne doit pas taire qu'elle n'a pas regardé. `nota_de` rend
   `sans_nota` ou `non_lu`, jamais l'un pour l'autre.
3. **La provenance du nœud.** Le `NOTA` est dans le fichier de la rédaction
   et s'écrit avec le reste de la ligne : archive, chemin et SHA-256 sont
   ceux du nœud ; `nota_de` les rend avec l'élément (`NOTA/CONTENU`) et,
   pour chaque forme lue, la phrase et son empan dans le `NOTA`. Pas de
   provenance à part, qui pourrait diverger.
4. **Hors du journal des changements**, comme `niveau` ou `conteneur` : un
   `NOTA` corrigé par l'éditeur n'est pas une modification de la norme, et
   remplir la colonne par `--force` n'y écrit rien.
5. **Les dates sont lues à la demande, pas stockées ni appliquées.** La
   grammaire (`juris/query/nota.py`) lit sept formes (`date`, `faits`,
   `decret`, `publication`, `maintien`, `evenement`, `renvoi`), chaque date
   avec sa borne ; `date_application` n'est rendue que si les formes datées
   donnent une seule date de début. `pit`, l'articulation et le banc ne
   changent pas : dire « en vigueur mais pas encore applicable » est une
   décision à part, à prendre sur les rédactions à application différée.
6. **Un seuil de déclaration**, `nota_lu_pct >= 100` (`legi_social_v1`
   1.3.0) : sur une base rejouée avant DATA-13, il vaut 0 % et dit qu'il faut
   `build --fond legi --force`. L'idempotence par périmètre (décision 0016) ne
   relit pas une archive pour un champ nouveau : c'est le cas où `--force`
   est le bon outil.

## Conséquences

- La base d'intégration doit être rejouée : `build --fond legi --force`,
  10 min 12 s, 331 Mo de mémoire, puis `build --fond legi` et `build --fond
  kali` écrivent 0 ligne (mesuré sur la copie). Tout le reste est identique,
  colonne par colonne (569 142 nœuds, 2 384 950 arêtes) ; le journal reçoit
  66 lignes, 33 nœuds ramenés à l'instantané puis remis à jour par leur delta,
  ce que tout `--force` fait. Base : +20 Mo.
- `NOTA_RELEVES` se remplace par `nota_de` dans `articulation.py` : les six
  rédactions qu'elle recopiait sont exactement celles qui portent un `NOTA`
  en base parmi les 14 de L. 2253-1 à 3 et L. 132-23.
- La même lecture sert un code fiscal le jour où il entre en base : le
  `NOTA` du CGI rattache l'application à un exercice ou à un fait générateur
  (§1.7 de [`07`](../07_generalisation.md)) ; la grammaire n'en lit
  aujourd'hui que la date ou le millésime.

Retour arrière :

- **Colonne** : inerte pour qui ne la lit pas ; la retirer, c'est ignorer
  `nodes.nota` (ou `ALTER TABLE nodes DROP COLUMN nota`), ôter le champ de
  `NormNode` et la lecture de l'étage 1, remettre la déclaration en 1.2.0.
- **Lecture** : `juris/query/nota.py` n'est appelé par aucun étage ; le
  retirer ne change aucune donnée.
