# Lexstrata

**Le droit en couches.** Lexstrata restitue le droit français tel qu'il
était à une date donnée : quelle rédaction d'un texte était en vigueur ce
jour-là, et à qui elle s'imposait. Chaque réponse est datée, située et
sourcée jusqu'au fichier de la DILA qui la porte. Ce que la base ne peut pas
établir, elle le décompte et dit pourquoi : elle ne le tait pas et ne le
devine pas.

Les données viennent des fonds ouverts de la Direction de l'information
légale et administrative (DILA), ceux de Légifrance : conventions
collectives, codes, accords d'entreprise. Le code est libre, sous licence
AGPL-3.0-or-later.

*Version 0.1, décembre 2026.* Lexstrata s'installe et s'interroge en local,
en ligne de commande ou depuis un assistant (protocole MCP). Il n'existe pas
encore de service en ligne.

## Pourquoi « Lexstrata »

*Lex*, en latin, c'est la loi écrite. *Strata* est le pluriel de *stratum*,
« ce qui est étendu à plat », du verbe *sternere*, étendre, poser : des
couches déposées les unes sur les autres. La *via strata*, la route pavée, a
donné *street*, *strada* et *Straße*. Le mot est un composé moderne ; un
latiniste écrirait *strata legum*.

Le droit se dépose en couches sur deux axes, et Lexstrata garde les deux.

- **Le temps.** Chaque nouvelle rédaction d'un article se pose sur la
  précédente sans l'effacer. Interroger la base à une date, c'est faire un
  carottage : on lit la couche de ce jour-là, pas la dernière.
- **La hiérarchie.** La loi, la convention de branche, l'accord
  d'entreprise. La base montre les couches superposées à une date. Elle ne
  dit pas laquelle l'emporte dans un cas donné : c'est le travail du juriste.

Un fonds de plus, ce sont des couches de plus. Le projet part du droit du
travail et du droit fiscal ; rien dans sa construction ne l'y limite.

## Le problème

Une question de droit se pose toujours à une date et pour quelqu'un. *Un
salarié relève de la convention collective 1090. Les faits datent du
14 mars 2019. Son employeur n'adhère à aucune organisation signataire.
Quelle clause sur la période d'essai s'imposait à lui ?*

Trois contraintes, dont aucune n'est une affaire de sens :

- le **champ** : cette convention, pas une autre qui dit presque la même
  chose ;
- la **date** : la rédaction en vigueur ce jour-là, pas l'actuelle ;
- l'**opposabilité** : un accord de branche n'oblige un employeur non
  adhérent qu'à partir de l'arrêté qui l'étend.

Un moteur de recherche ou un index vectoriel renvoie le texte le plus proche
de la question. Il ne sait pas poser ces trois filtres, et il rend toujours
quelque chose, parfois le bon texte. Pour un usage juridique c'est le pire
cas : l'erreur a l'air sourcée.

Lexstrata applique d'abord les filtres exacts, cherche ensuite dans ce qui
reste, et dit combien chaque filtre a retiré :

```text
$ scripts/juris.py recherche "période d'essai" --at 2019-03-14 --idcc 1090 --require-extension
« période d'essai » → "période" "d essai"
  5 647 rédaction(s) répondent au texte → 5 283 dans le fonds kali → 50 sous les filtres IDCC/numéro → 13 en vigueur au 2019-03-14 → 4 opposable(s) à toute la branche
   1. IDCC 1090 · art. 2 · VIGUEUR_ETEN (étendu) [2009-01-21 → ∞] · kali_arti:KALIARTI000020549612
   2. IDCC 1090 · art. 1 · VIGUEUR_ETEN (étendu) [2009-01-21 → ∞] · kali_arti:KALIARTI000020549610
   3. IDCC 1090 · art. 3 · VIGUEUR_ETEN (étendu) [2011-07-05 → ∞] · kali_arti:KALIARTI000024891043
   4. IDCC 1090 · art. 31 · VIGUEUR_ETEN (étendu) [2011-07-05 → ∞] · kali_arti:KALIARTI000024891101
  · en vigueur mais non opposables à toute la branche, écartés : 4 etendu apres
  ⚠ 5 non listé(s) : étendu, mais la source ne date pas l'extension : opposabilité à cette date non déterminable
```

*Sortie abrégée : l'extrait de texte sous chaque résultat est omis.* Treize
rédactions étaient en vigueur ce jour-là. Quatre s'imposaient à l'employeur.
Quatre autres n'ont été étendues qu'après le 14 mars 2019 : elles sont
écartées, avec leur raison. Pour les cinq dernières, la source dit qu'elles
sont étendues sans dater l'extension ; la base ne sait pas si elles
s'imposaient ce jour-là, et le dit.

En fiscal, la rédaction applicable dépend souvent d'un fait générateur, un
exercice clos ou une imposition, que désigne une note de la source, le
`NOTA`. Article 209 du Code général des impôts, pour un exercice clos le
31 décembre 2021 :

```text
$ scripts/juris.py pit --code LEGITEXT000006069577 --num 209 --at 2022-06-30 --fait-generateur exercice_clos:2021-12-31
1 article(s) en vigueur au 2022-06-30
  LEGITEXT000006069577 · art. 209 · MODIFIE (—) [2020-12-31 → 2023-12-31] · legi_arti:LEGIARTI000042909650
    ↳ au fait exercice_clos:2021-12-31 : cette rédaction — par son NOTA
      le NOTA de legi_arti:LEGIARTI000042909650 (en vigueur [2020-12-31 → 2023-12-31[) rattache cette rédaction au fait : « Conformément au II de l'article 32 de la loi n° 2020-1721 du 29 décembre 2020, ces dispositions s'appliquent aux exercices clos à compter du 31 décembre 2020. »
```

## Ce que la base contient

État de la base de référence, relevé le 20 décembre 2026 : 1 032 698 nœuds (textes, sections,
articles) et près de 3 millions de liens, lus dans 53 archives de la DILA.

| Fonds | En base | Volume |
|---|---|---|
| **KALI**, conventions collectives | conventions, avenants, accords de branche ; pour chaque article, sa date d'extension, reconstruite depuis le texte qui l'a étendu | 308 197 articles, 420 conventions identifiées par leur IDCC |
| **LEGI**, codes | Code du travail, rédactions antérieures à la recodification de 2008 comprises ; Code de la sécurité sociale ; Code de l'action sociale et des familles ; Code général des impôts et ses annexes I à IV ; Livre des procédures fiscales ; Code des impositions sur les biens et services ; Code des douanes. Les `NOTA` sont lus. | 133 321 articles, 11 textes |
| **ACCO**, accords d'entreprise | métadonnées seules : entreprise, convention déclarée, thèmes, dates de conclusion, d'effet et de fin. Jamais le texte. Jamais « en vigueur » : la source ne publie ni dénonciation ni révision. | 408 036 accords, 61 018 avenants |

Par-dessus, l'articulation de la loi, de la branche et de l'entreprise :
les blocs des articles L. 2253-1 à L. 2253-3 du Code du travail et, avant
la recodification de 2008, de l'ancien article L. 132-23, lus à chaque date, et ce que chaque convention
a écrit sur chaque matière.

La jurisprudence, le droit de l'Union, la doctrine administrative et les
autres codes n'y sont pas.

## Ce qui est mesuré

Chaque affirmation de ce dépôt repose sur un banc dont la méthode, la
vérité et les limites sont publiées avec les chiffres. Les conditions avec
modèle utilisent Claude Sonnet 5.5.

- **Conventions collectives : 200 questions datées**
  ([banc](docs/06_banc_point_in_time.md)). La base répond juste 194 fois et
  affirme à tort une fois. Un RAG naïf (recherche plein texte, puis modèle de
  langue) répond juste 99 fois et affirme à tort 29 fois. Le modèle seul :
  32 justes, 35 affirmations fausses. Les mêmes questions rédigées en langue
  naturelle : le modèle muni des outils de la base répond juste 188 fois et
  affirme à tort 5 fois.
- **Fiscal : 115 faits générateurs datés** ([banc](docs/10_banc_fiscal.md)).
  La base répond juste 95 fois, n'affirme jamais à tort, et s'abstient à
  tort 20 fois, le plus souvent parce que la réponse tient à un texte qu'elle
  n'a pas : un décret, la date du Journal officiel. Le modèle seul : 16
  justes, 9 affirmations fausses.
- **Articulation loi, branche, entreprise : 50 questions datées**
  ([banc](docs/08_banc_articulation.md)). Les blocs que la base lit dans le
  code concordent avec Légifrance 20 fois sur 20. La base ne dit jamais
  quelle norme s'applique ; le modèle seul le fait 23 fois quand on l'y
  invite, dont 6 fois contre les textes en vigueur à la date. Point faible
  de la base : un article de branche qu'elle rattache à une matière s'y
  rapporte dans 96 % des cas, mais ne la règle que dans 59 %.

La vérité du premier banc est recalculée depuis les fichiers XML, par un
chemin qui ne lit pas la base. Celle des bancs fiscal et articulation est
une lecture de Légifrance par un modèle de langue, **pas par un juriste** :
c'est leur première limite, écrite en tête de chaque document.

## Installer

Il faut Python 3.11 ou plus, une connexion pour télécharger les fonds, et
de la place : environ 2 Go d'archives pour KALI et LEGI, 4 Go pour la base
complète.

```bash
cd lexstrata      # le dossier du dépôt cloné
make setup        # crée .venv et installe le paquet ; une dépendance : pydantic
make test         # les tests tournent sans aucune donnée téléchargée
```

Rien n'est stocké dans le dépôt. Archives et base vont sous
`JURIS_DATA_ROOT`, par défaut `~/.local/share/lexstrata` ; la base servie
est `JURIS_DB`, par défaut `derived/juris.sqlite` sous cette racine. La
règle tient dans [`juris/config.py`](juris/config.py).

```bash
J=".venv/bin/python scripts/juris.py"

# Conventions collectives (KALI) : instantané global et deltas, environ 190 Mo
$J sync  --fond kali --include-global           # liste ce qui serait téléchargé
$J sync  --fond kali --include-global --apply
$J build --fond kali

# Codes (LEGI) : environ 1,4 Go ; codes sociaux et fiscaux en une passe
$J sync  --fond legi --include-global --apply
$J build --fond legi
```

Sur la machine de mesure, un `build` prend de l'ordre de dix minutes pour
KALI, vingt au plus pour LEGI. Tout est idempotent : relancées sans nouvelle archive, les commandes ne font rien ;
relancées plus tard, elles ne prennent que les deltas publiés depuis.
`--force` rejoue malgré tout.

**Ne lancez pas `sync --fond acco --include-global`.** L'instantané ACCO
pèse 63 Go, documents bureautiques compris. Lexstrata n'en lit que les
métadonnées, qui tiennent dans ses 70 premiers mégaoctets : l'archive n'est
jamais téléchargée en entier. La marche à suivre est dans
[`cookbooks/acco_meta_v1`](cookbooks/acco_meta_v1/README.md).

## Interroger

```bash
$J pit --at 2019-03-14 --idcc 1261 --require-extension       # une convention à une date
$J recherche "période d'essai" --at 2019-03-14 --idcc 1090    # filtres exacts, puis plein texte
$J lire KALIARTI000005845335 --at 2003-01-01                   # une rédaction, sa provenance, ses anomalies
$J timeline --idcc 1261 --num 1                                # les rédactions successives d'un article
$J articulation regime --at 2019-03-14                         # les blocs L. 2253-1 à 3 à une date
$J accords --siren <SIREN> --at 2024-07-01                     # les accords d'une entreprise
$J stats                                                       # ce que contient la base
```

Chaque réponse range ce qu'elle a trouvé en trois issues : **listé** ;
**écarté** pour une raison connue (étendu après la date, non étendu) ;
**non déterminable**, avec son motif. Les non déterminables sont toujours
décomptés ; sur `pit`, `--show-undetermined` les liste. `--json` rend une
réponse typée, dont le décompte fait partie. Les commandes de lecture
ouvrent la base en lecture seule.

## Avec un assistant

Lexstrata embarque un serveur MCP (*Model Context Protocol*) en lecture
seule, écrit avec la seule bibliothèque standard. Neuf outils : la norme à
une date, les non déterminables, la recherche, l'historique et la lecture
d'un article, l'état de la base, le régime et l'articulation à une date, les
accords d'une entreprise.

- **Claude Code**, ouvert à la racine du dépôt, le lance seul : la
  déclaration est dans [`.mcp.json`](.mcp.json), et le skill
  [`.claude/skills/juris/`](.claude/skills/juris/SKILL.md) dit à
  l'assistant comment s'en servir.
- **Tout autre client MCP** : le paquet installe la commande `juris-mcp`
  (dans `.venv/bin/` après `make setup`), qui parle en stdio ;
  `juris-mcp --db <base>` pour une autre base que celle par défaut.

Le serveur donne ses consignes au modèle : restituer le décompte et les
avertissements, citer chaque rédaction avec sa provenance, ne jamais
compléter une date absente, ne jamais dire quelle norme l'emporte.

## Et en ligne ?

Pas encore. Le serveur ne parle que stdio : il tourne sur la machine de
l'utilisateur, à côté de sa base. Un transport HTTP, pour servir une même
base à plusieurs utilisateurs, est la prochaine étape ; il n'est pas écrit.
La base est un fichier SQLite ouvert en lecture seule : construite une fois,
elle se copie.

## Comment c'est construit

```text
Archives DILA, immuables et datées : un instantané global, puis des deltas
   ↓ miroir          téléchargement, registre SHA-256
   ↓ lecture         XML → nœuds et liens typés, provenance de chaque nœud
   ↓ extension       date d'extension des accords de branche, par grammaire
   ↓ chroniques      les rédactions successives d'un même article
   ↓ renvois         liens vers les codes et entre textes, résolus
   ↓ rattachements   ce que les conteneurs disent d'une norme
   ↓ requête         filtres exacts (date, convention, extension, état), puis plein texte
```

Chaque fonds est déclaré dans [`cookbooks/`](cookbooks/) : archives,
périmètre, étages, seuils. Aucun modèle de langue dans la chaîne : chaque
étape a d'abord été écrite et mesurée en déterministe, et elle a suffi.

```text
juris/
├── corpus/     miroir des fonds DILA
├── cookbook/   orchestration et étages (stages/)
├── schemas/    validité, champ, provenance, nœuds et liens (pydantic)
├── query/      requêtes datées : norme à une date, recherche, articulation, fiscal, accords
├── serve/      serveur MCP en lecture seule
└── eval/       bancs et mesures
scripts/        juris.py (ligne de commande), banc.py (bancs)
cookbooks/      déclaration de chaque corpus
docs/           thèse et mesures, sources, bancs, décisions
```

## Principes

- **Mesurer avant de recommander.** Avant d'introduire un modèle de langue
  à une étape, écrire et chiffrer la version déterministe. La date
  d'extension des conventions semblait une tâche de traitement du langage :
  une grammaire la lit dans 99,9 % des 14 072 libellés du fonds. Sur les
  10 échecs, cinq sont des dates absentes de la source, qu'aucun modèle ne
  devinera.
- **Un résultat négatif se publie.** Une première mesure, sur un échantillon,
  concluait que les articles jumeaux d'une convention à l'autre étaient
  marginaux (0,3 %). Le fonds complet en compte 9,5 %. Les deux chiffres
  restent dans [`docs/02`](docs/02_these_et_architecture.md), avec la raison
  de l'écart.
- **En vigueur n'est pas applicable.** La période de validité (quand) et le
  champ d'application (à qui) sont deux objets distincts du schéma.
- **Toute assertion porte sa provenance** : l'archive, le chemin dans
  l'archive, l'empreinte SHA-256 du fichier.
- **La source n'est pas corrigée en silence.** Une incohérence se consigne
  comme anomalie, sur le nœud qui la porte ; elle ne le fait pas rejeter.
  Une date de fin inconnue reste inconnue.
- **Rejouable.** Tout part d'archives immuables et datées, enregistrées avec
  leur empreinte ; un étage relancé sans changement en amont ne fait rien.

## Ce que Lexstrata ne fait pas

- **Pas de conseil juridique.** Lexstrata restitue des normes datées et
  situées ; il ne dit pas ce qu'il faut faire.
- **Il ne tranche pas.** Il montre les couches de la loi, de la branche et
  de l'entreprise à une date ; il ne dit pas laquelle l'emporte, ni si une
  clause produit effet.
- **Il ne complète pas la source.** Une extension non datée, une date de fin
  absente restent non déterminables.
- **Pas de justice prédictive.** La loi française l'interdit pour les
  magistrats (article 33 de la loi n° 2019-222 du 23 mars 2019), et la
  jurisprudence n'est pas dans la base.

## Documentation

| | |
|---|---|
| [État de l'art](docs/01_etat_de_l_art.md) | l'IA appliquée au droit : marché, recherche, standards, cadre réglementaire, ce que personne ne traite |
| [Thèse, architecture et mesures](docs/02_these_et_architecture.md) | pourquoi la date et le champ passent avant le sens ; chaque mesure, avec sa reproduction |
| [Sources de données](docs/03_sources_donnees.md) | les fonds de la DILA, leurs licences, leurs pièges |
| [Banc point-in-time](docs/06_banc_point_in_time.md) | 200 questions datées sur les conventions collectives |
| [Généraliser au-delà du droit du travail](docs/07_generalisation.md) | ce que demande la largeur : LEGI entier mesuré, généricité du code, applicabilité par domaine |
| [Banc d'articulation](docs/08_banc_articulation.md) | loi, branche et entreprise à une date |
| [Banc fiscal](docs/10_banc_fiscal.md) | la rédaction applicable à un fait générateur |
| [Décisions](docs/decisions/) | les choix structurels, un par fichier, et leurs raisons |
| [Schémas](docs/architecture.html) | ingestion, structure de la base, accès |

Les documents et le code citent des tâches par leur identifiant (`DATA-01`,
`EVAL-05`…) : elles renvoient au backlog de développement, qui n'est pas
publié. Ce qu'une tâche a établi est consigné dans les documents ci-dessus,
avec ses chiffres, et ses choix structurels dans les décisions.

## Contribuer

Les signalements sont bienvenus : une rédaction mal datée, une extension
manquée, une anomalie de la source que la base ne consigne pas. Donnez la
commande, la date, et ce que dit Légifrance.

Pour le code, un accord de contribution est en préparation ; les
contributions seront acceptées une fois qu'il sera publié. Les règles du
dépôt : `make test` passe ; bibliothèque standard d'abord, une dépendance
seulement si elle évite du code non trivial ; commentaires en français,
comme la matière traitée ; une mesure déterministe avant toute proposition
d'un modèle de langue.

## Citer

Si Lexstrata sert un travail de recherche, citez-le. Le fichier
[`CITATION.cff`](CITATION.cff) donne la référence, et GitHub la propose par
le bouton « Cite this repository ». Un article qui décrit la méthode et les
bancs est en préparation ; un identifiant DOI suivra.

```bibtex
@software{lexstrata,
  author  = {Kamraoui, Reda},
  title   = {Lexstrata : le droit en couches},
  version = {0.1.0},
  year    = {2026},
  url     = {https://github.com/Reda-Abdellah/Lexstrata},
  license = {AGPL-3.0-or-later}
}
```

## Licences

**Code.** Copyright © 2026 Reda Kamraoui. Publié sous **GNU Affero General
Public License, version 3 ou ultérieure** (`AGPL-3.0-or-later`), texte dans
[`LICENSE`](LICENSE). Qui opère une version modifiée comme service en ligne
en publie les sources.

**Données.** Les fonds de la DILA sont sous **Licence Ouverte 2.0
(Etalab)**, réutilisation commerciale permise, avec mention de la source.
Le dépôt ne redistribue aucun fonds. Les tests embarquent de courts extraits
de fichiers XML des fonds KALI, LEGI et ACCO (`tests/fixtures/`), réutilisés
sous cette licence. Source : Direction de l'information légale et
administrative (DILA), données ouvertes de Légifrance. Une base construite
avec Lexstrata et redistribuée doit porter la même mention, avec la date de
ses archives.

## In English

Lexstrata answers one question about French law: *which wording of a text
was in force on a given date, and whom did it bind?* It builds a local,
read-only database from the open data of the French legal information
office (DILA): collective agreements (KALI), codes (LEGI: labour, social
security, tax), and company agreements (ACCO, metadata only). Every answer
is dated, scoped and traced to the source file and its SHA-256; what the
database cannot establish is counted and explained, never guessed. It
ships a command-line tool and a read-only MCP server. On 200 dated
questions about collective agreements, the database answers 194 correctly
with one false claim, against 99 correct and 29 false for a naive RAG. It
gives no legal advice. Code under AGPL-3.0-or-later; documentation in
French. To cite it, see [`CITATION.cff`](CITATION.cff).
