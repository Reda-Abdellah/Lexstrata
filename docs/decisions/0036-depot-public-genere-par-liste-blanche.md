# 0036 — Le dépôt public se génère depuis un commit du dépôt de travail, par liste blanche

- Date : 2026-12-20
- Statut : acceptée (Reda, 2026-12-20)
- Tâche : INFRA-06, dans l'ouverture du projet (EPIC-OUVERTURE)

## Contexte

Le projet s'ouvre sous le nom Lexstrata. Le dépôt de travail reste la seule
source. Il porte aussi ce qui ne sort pas : le backlog, la feuille de route,
le positionnement économique, la configuration de la machine de travail.

Trois façons de publier ont été pesées :

- **Rendre public le dépôt de travail.** Son historique contient tout ce qui
  ne doit pas sortir ; le réécrire à chaque publication ne se tient pas.
- **Entretenir une copie à la main.** Elle dériverait en quelques jours : une
  tâche touche à la fois le code, les documents et les tests.
- **Générer le dépôt public depuis un commit, par une liste blanche.**
  Retenu.

## Décision

- **Un commit, jamais l'arbre de travail.** Un outil du dépôt de travail
  exporte un commit (par défaut `HEAD`), lu par `git archive` : ce qui sort
  a été commité.
- **Liste blanche.** Un manifeste dit ce qui est public (`inclure`) et ce qui
  est privé par choix (`prive`) ; le privé l'emporte. Un fichier qu'aucune
  des deux listes ne couvre est rapporté « non classé » et reste privé : un
  fichier nouveau ne sort jamais par accident.
- **Bloquant.**
  - Une fuite, dans le nom ou le contenu d'un fichier exporté : un chemin de
    machine, une adresse électronique (hors celles que publie la source,
    dans les extraits de test), un mot interdit. Les mots interdits sont des
    noms qui ne doivent pas paraître ; ils sont cherchés par leur empreinte
    SHA-256, mot par mot, et le manifeste ne les écrit jamais en clair.
  - Un test qui échoue dans l'arbre exporté. Les tests y sont lancés sans
    données : racine des données vide, base absente. L'outil vérifie d'abord
    que le paquet importé est bien celui de l'export.
- **Rapporté, sans bloquer** : les fichiers non classés, les motifs
  d'inclusion sans effet, les liens relatifs cassés, les fichiers requis
  absents (`LICENSE`, `README.md`), et des motifs à relire (aujourd'hui : un
  renvoi en clair vers un document privé).
- **Synchronisation gardée.**
  - Elle n'écrit que dans un dépôt que l'outil a créé (une marque dans sa
    configuration git), sans modification en attente, jamais dans le dépôt de
    travail ni dans un dossier au-dessus.
  - À sa création, le dépôt public reçoit l'identité git locale du dépôt de
    travail. L'outil refuse d'avancer sans identité locale : un commit public
    ne prend jamais l'identité globale de la machine.
  - L'outil remplace l'arbre et indexe ; il ne commite pas. Le commit et
    l'envoi restent un geste humain.
- **Historique neuf.** Le dépôt public a son propre historique, un commit par
  export. Il ne s'édite pas à la main.
- **Un Makefile public sans cible cassée.** Les cibles du dépôt de travail
  (index du backlog, export) passent dans un fichier inclus s'il existe, et
  privé.
- **L'outil reste privé.** L'outil, son manifeste et ses tests restent dans
  le dépôt de travail : ils décrivent ce qui ne sort pas.

## Conséquences

- Premier export le 2026-12-20 : 394 fichiers publics sur 461, aucune fuite,
  aucun lien cassé, 825 tests verts sans données. Premier commit public :
  « Lexstrata 0.1 : premier export ». Le dépôt est rendu public le même
  jour, par décision de Reda.
- Classement tranché par Reda le 2026-12-20. Publics : le produit, l'état de
  l'art, la thèse, les sources, les bancs, l'étude de généralisation, les
  décisions. Privés : le backlog, la feuille de route, le positionnement
  économique, les cartes de couverture et de concurrence, la configuration
  de la machine, la décision 0017. Les identifiants du backlog et le prénom
  de l'auteur restent dans les documents ; le `README.md` dit que le backlog
  n'est pas publié.
- Un document public doit se lire seul : un lien vers un fichier privé est un
  lien cassé du dépôt public, et l'export le compte.
- Un changement destiné au public se fait dans le dépôt de travail, puis
  passe par un export. L'export remplace l'arbre entier : une contribution
  acceptée sur le dépôt public doit d'abord être reportée dans le dépôt de
  travail, sinon le suivant l'efface. Aucune n'est acceptée avant l'accord de
  contribution.
- Retour arrière : supprimer le dépôt public ne touche pas le dépôt de
  travail.
