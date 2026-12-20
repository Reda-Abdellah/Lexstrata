# Décisions

Une décision structurelle ou méthodologique par fichier, numérotée :
`NNNN-slug.md`. On en écrit une quand un choix engage la suite et qu'on
voudra, dans six mois, savoir pourquoi il a été fait. Une décision ne se
réécrit pas : si elle change, une nouvelle la remplace et l'ancienne passe en
`remplacée par NNNN`.

Format : titre, date, statut (`acceptée`, `remplacée par NNNN`), puis
`Contexte`, `Décision`, `Conséquences`.

| N° | Décision | Date |
|---|---|---|
| [0001](0001-orientation-profondeur-avant-largeur.md) | KALI est le corpus pilote ; généraliser en profondeur avant la largeur | 2026-12-02 |
| [0002](0002-backlog-dans-docs-tasks.md) | Backlog versionné dans `docs/tasks`, décisions dans `docs/decisions` | 2026-12-02 |
| [0003](0003-declaration-cookbook-toml-seuils-indicateurs.md) | Déclaration de cookbook en TOML, lue par `build` ; seuils rapportés, pas appliqués | 2026-12-02 |
| [0004](0004-extension-heritee-du-texte.md) | Extension héritée du texte : provenance `ext_source` et issue distincte de `pit` | 2026-12-02 |
| [0005](0005-accords-hors-convention-situes-par-brochure.md) | Accords hors convention : situés par brochure, listés à part, sans IDCC attribué | 2026-12-02 |
| [0006](0006-du-general-au-specialise.md) | Du général au spécialisé : loi, interprofessionnel, branche, entreprise ; DATA-02 scindée ; dix étapes en vagues | 2026-12-06 |
| [0007](0007-acces-lecture-seule-plein-texte-sorties-typees.md) | Accès : lecture seule, plein texte après les filtres, sorties typées à décompte obligatoire | 2026-12-06 |
| [0008](0008-legi-code-du-travail-base-multi-fonds.md) | LEGI dans la base de KALI : Code du travail entier, ancien code compris, périmètre déclaré | 2026-12-06 |
| [0009](0009-serveur-mcp-stdio-bibliotheque-standard.md) | Serveur MCP : transport stdio en bibliothèque standard, sans le paquet `mcp` ; réponses bornées pour le client | 2026-12-06 |
| [0010](0010-scope-v2-rattachements-types-niveau.md) | `Scope` v2 : rattachements typés et sourcés, niveau, territoire ; textes attachés listés avec la convention ; `code` servi | 2026-12-06 |
| [0011](0011-opposabilite-datee-par-le-createur.md) | Opposabilité datée par le texte créateur ; type et sens dans l'identité des liens | 2026-12-06 |
| [0012](0012-renvois-resolus-par-article-a-la-date.md) | Renvois au Code du travail : un lien par arête, l'article plutôt que la rédaction citée, table `renvois` | 2026-12-06 |
| [0013](0013-fenetres-consignees-non-determinables.md) | Fenêtres consignées (trou, chevauchement, bornes inversées) : non déterminables à la date ; R2 en option | 2026-12-06 |
| [0014](0014-accords-hors-convention-ingestion-et-restitution.md) | Accords hors convention : nature et brochures sur le conteneur, restitution par `pit`, « non calculé » plutôt que partiel | 2026-12-06 |
| [0015](0015-articulation-chaine-datee-qui-ne-tranche-pas.md) | Articulation des niveaux : une chaîne datée et citée, décompte obligatoire, restitue sans trancher | 2026-12-06 |
| [0016](0016-idempotence-par-perimetre-legi-social.md) | Idempotence par archive et par périmètre ; codes sociaux dans `legi_social_v1` ; renvois vers tout code en base | 2026-12-07 |
| 0017 | Bases dérivées sur `/home`, atteintes par lien depuis `JURIS_DATA_ROOT` (propre à la machine de travail, non publiée) | 2026-12-07 |
| [0018](0018-articulation-servie-lecture-cli-mcp.md) | Articulation servie par `Lecture`, la CLI et le serveur MCP : deux outils, lien à la convention explicite, vue courte et limite mesurées | 2026-12-07 |
| [0019](0019-nota-legi-lu-en-base-non-applique.md) | `NOTA` de LEGI sur la rédaction, provenance du nœud, trois états ; dates d'application lues à la demande, pas appliquées | 2026-12-07 |
| [0020](0020-banc-v2-langue-naturelle.md) | Banc v2 : questions rédigées par gabarits relus, contrat de réponse commun et ablation publiée, (d) par le serveur MCP et le skill joint au prompt | 2026-12-07 |
| [0021](0021-banc-articulation-verite-par-lecture-de-modele.md) | Banc de l'articulation : vérité du rattachement lue par un modèle, deux lectures publiées, module mesuré tel qu'il est | 2026-12-07 |
| [0022](0022-premier-elargissement-fiscal-fait-generateur.md) | Premier élargissement : le fiscal, par le fait générateur lu dans le NOTA | 2026-12-07 |
| [0023](0023-archive-bofip-emplacements-stocks-mensuels.md) | Archive BOFiP : emplacements sondés, identité (nom, MD5), chaque stock mensuel gardé, budget de 2 Go sur les stocks, timer du jeudi | 2026-12-07 |
| [0024](0024-declarations-soeurs-un-fonds.md) | Plusieurs déclarations par fonds : sœurs à périmètres disjoints, rejouées en une passe ; le fiscal dans `legi_fiscal_v1` | 2026-12-07 |
| [0025](0025-fait-generateur-parametre-et-regle-de-selection.md) | Fait générateur : paramètre `nature:date`, règle de sélection par le `NOTA`, non déterminable motivé, sorties inchangées sans lui | 2026-12-07 |
| [0026](0026-banc-fiscal-verite-legifrance-tirage-independant.md) | Banc fiscal : tirage lexical indépendant de la règle, vérité lue par un modèle sur Légifrance, issue « mixte » ; abstention correcte comptée juste | 2026-12-07 |
| [0027](0027-suppressions-de-la-source-appliquees-au-rejeu.md) | Suppressions de la source : appliquées au rejeu, la liste avant les fichiers de son delta, par chemin ; nœud retiré de `nodes`, ligne gardée dans `suppressions`, `deleted` au journal | 2026-12-07 |
| [0028](0028-base-de-reference-promue.md) | La base d'intégration du 7 décembre devient la base de référence ; l'ancienne gardée pour EVAL-01 | 2026-12-07 |
| [0029](0029-fait-generateur-seconde-nature-recopie-par-les-regles.md) | Fait générateur : motif `seconde_nature` (règle d'une autre nature, même phrase en réserve, déduction par l'ordre seule), `NOTA` recopié par ses règles ; garde de rétroactivité mesurée, gardée | 2026-12-07 |
| [0031](0031-acco-metadonnees-niveau-entreprise.md) | ACCO en base : métadonnées seules, un nœud par accord au niveau « entreprise », rattaché au SIRET, jamais à `nodes.idcc` ; statut jamais « en vigueur » ; avenants rattachés par le titre | 2026-12-07 |
| [0032](0032-avertissement-pas-encore-applicable-nota.md) | « En vigueur, pas encore applicable » : avertissement tiré du `NOTA` (date unique, dans la vigueur, texte cité antérieur, ni maintien ni décret), champ `a_la_date.pas_encore_applicable`, contrat 1.5 par ajouts | 2026-12-07 |
| [0033](0033-base-de-reference-promue-avec-acco.md) | La référence porte ACCO : base d'intégration promue le 20 décembre, rejeux sans écriture, KALI et LEGI inchangés table par table ; l'ancienne gardée sous `juris_2026-12-07.sqlite` | 2026-12-20 |
| [0034](0034-niveau-entreprise-de-l-articulation.md) | Niveau entreprise de l'articulation : `siret`/`siren` facultatifs, accords rapportés à la matière par une table stricte de thèmes, un indice ; contrat 0.5 sur une base avec ACCO, 0.4 à l'octet sans | 2026-12-20 |
| [0035](0035-une-regle-pour-les-chemins-des-donnees.md) | Une seule règle pour les chemins : `JURIS_DATA_ROOT`, sinon `~/.local/share/lexstrata` ; `JURIS_DB`, sinon `derived/juris.sqlite` ; aucun chemin de machine dans le code (`juris/config.py`) | 2026-12-20 |
| [0036](0036-depot-public-genere-par-liste-blanche.md) | Le dépôt public se génère depuis un commit du dépôt de travail : liste blanche, fuites et tests sans données bloquants, synchronisation gardée, historique neuf, jamais édité à la main | 2026-12-20 |
