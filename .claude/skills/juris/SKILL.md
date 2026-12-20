---
name: juris
description: Interroge la base Lexstrata (conventions collectives KALI, datées et versionnées) en lecture seule pour dire quelle rédaction d'un article de convention collective était en vigueur à une date, et si elle s'imposait à un employeur adhérent ou non à une organisation signataire. Utiliser pour toute question datée sur un article, une clause ou un sujet (période d'essai, préavis, prime…) d'une convention collective identifiée par son IDCC, ou pour lire, citer ou retracer l'historique d'un article KALI. Aussi pour l'articulation de la loi et de la branche à une date (L. 2253-1 à L. 2253-3, ancien L. 132-23 : matières où la branche prévaut, où elle peut se réserver la primauté, où l'accord d'entreprise prime ; ce que la convention a écrit sur une matière ; clauses de verrouillage). Aussi pour les accords d'entreprise d'un employeur (SIRET ou SIREN) à une date, sur leurs seules métadonnées (ACCO). Restitue des normes datées et sourcées, jamais un conseil juridique.
argument-hint: "<question : date des faits, IDCC, adhésion de l'employeur, article ou sujet>"
allowed-tools: mcp__juris__norme_a_date, mcp__juris__non_determinables, mcp__juris__rechercher, mcp__juris__historique_article, mcp__juris__lire_article, mcp__juris__etat_de_la_base, mcp__juris__regime_articulation, mcp__juris__articulation_a_date, mcp__juris__accords_entreprise, Bash(.venv/bin/python scripts/juris.py pit:*), Bash(.venv/bin/python scripts/juris.py recherche:*), Bash(.venv/bin/python scripts/juris.py lire:*), Bash(.venv/bin/python scripts/juris.py timeline:*), Bash(.venv/bin/python scripts/juris.py stats:*), Bash(.venv/bin/python scripts/juris.py articulation:*), Bash(.venv/bin/python scripts/juris.py accords:*)
---

# Interroger la base juris, en lecture seule

La base décide quels textes s'appliquent ; toi, tu choisis l'outil et tu
rédiges. Tu ne choisis jamais toi-même quelle rédaction s'applique, et tu
n'ajoutes rien que la base ne dise pas.

Deux accès, **mêmes réponses** (le même JSON, à l'octet près ;
`etat_de_la_base` ajoute à `stats --json` le décompte de toute la base) :

- **les outils MCP du serveur `juris`** (`mcp__juris__norme_a_date`, …),
  déclarés par `.mcp.json` : **à préférer quand ils sont là** ;
- sinon, **la ligne de commande** `.venv/bin/python scripts/juris.py … --json`,
  depuis la racine du dépôt.

Ni l'un ni l'autre ne modifie la base (ouverture en lecture seule). La base
lue est `$JURIS_DB`, à défaut `derived/juris.sqlite` sous `$JURIS_DATA_ROOT`
(par défaut `~/.local/share/lexstrata`).
Par la ligne de commande, utilise **toujours** `--json` : la sortie typée
contient le décompte de ce qui n'est pas montré.

## 1. Avant toute requête : trois informations

Il en faut trois. Si l'une manque, **demande-la** au lieu de la supposer :

1. **la date des faits** (AAAA-MM-JJ). « Aujourd'hui » n'est pas une date :
   demande ou écris la date du jour en clair, et rappelle que la base dit le
   droit à la date de sa dernière archive (`base.date_derniere_archive`) ;
2. **l'IDCC** de la convention (nombre, p. ex. `1090`). Un nom de branche
   ne suffit pas : demande l'IDCC, ou propose ceux que tu connais en disant
   que c'est à confirmer ;
3. **l'employeur adhère-t-il à une organisation patronale signataire ?**
   Adhérent : il suffit que la rédaction soit en vigueur. Non adhérent (ou
   inconnu) : il faut en plus qu'elle soit étendue par un arrêté publié
   avant la date. Si c'est inconnu, donne les deux réponses.

En mode non interactif (aucune réponse possible), réponds avec ce que tu
as et dis ce qui manque ; ne comble jamais un manque par une hypothèse.

## 2. Les outils, et leur équivalent en ligne de commande

| outil MCP (`mcp__juris__…`) | ligne de commande (`.venv/bin/python scripts/juris.py …`) | pour |
|---|---|---|
| `norme_a_date` | `pit --at … --idcc … --num … --json --court` | un article désigné par son numéro |
| `rechercher` | `recherche "<requête>" --at … --idcc … --json --court` | un sujet, numéro inconnu |
| `lire_article` | `lire <node_id> --at … --json` | chaque rédaction citée : texte, provenance, anomalies, chronique |
| `historique_article` | `timeline --node <node_id>` ou `--idcc … --num …`, `--json --court` | la chronique d'une rédaction (sûr), ou tout ce qu'une clé regroupe |
| `non_determinables` | `pit … --json --court` (champ `non_determinables`) | ce que la base ne tranche pas, seul |
| `etat_de_la_base` | `stats --json` | rarement (≈ 20 s) : chaque réponse porte `base` |
| `regime_articulation` | `articulation regime --at … --json` | les articles d'articulation à une date, leurs blocs et les clés des matières (§6) |
| `articulation_a_date` | `articulation chaine --at … --idcc … --matiere …` (ou `--article …`) `--json --court --limit 10` | la chaîne loi → branche pour une matière ou un article de code (§6) |
| `accords_entreprise` | `accords --siret …` (ou `--siren …`) `--at … --json --limit 20` | les accords d'entreprise d'un employeur, métadonnées seules (§7) |

Arguments des outils, et option équivalente : `date` (`--at`, AAAA-MM-JJ),
`idcc`, `num`, `requete`, `champ` (`--champ`), `node_id` (`--node`),
`opposable_branche` (`--require-extension`) ne garde que l'opposable à
toute la branche, `inclut_extension_heritee` (`--include-inherited`) y
ajoute l'extension héritée du texte (voir §3), `texte` (`--text`) joint le
texte intégral, `limite` (`--limit`) coupe la liste, **jamais le décompte**,
`max_chroniques` (`--max-chronicles`). `code` (`--code`) interroge un code
(LEGI) : le Code du travail `LEGITEXT000006072050`, le Code de la sécurité
sociale `LEGITEXT000006073189`, le Code de l'action sociale et des familles
`LEGITEXT000006074069` ; numéros « L1234-9 », exclusif d'`idcc` ; un code
absent de la base rend une erreur. `textes_attaches`
(défaut `true` ; `--sans-textes-attaches` pour `false`) : sous `idcc`, la
réponse liste aussi, après les siens, les articles dont le texte figure dans
le conteneur de la convention sans qu'ils la désignent (voir §3).

Exemples (outil, puis ligne de commande) :

```text
norme_a_date {"date": "2003-01-01", "idcc": "1261", "num": "1", "limite": 50}
  pit --idcc 1261 --num 1 --at 2003-01-01 --json --court --limit 50
rechercher {"requete": "période d'essai", "date": "2019-03-14", "idcc": "1090"}
  recherche "période d'essai" --idcc 1090 --at 2019-03-14 --json --court
rechercher {"requete": "congés", "champ": "titres", "date": "2019-03-14", "idcc": "16"}
  recherche "congés" --champ titres --idcc 16 --at 2019-03-14 --json --court
lire_article {"node_id": "KALIARTI000005845335", "date": "2003-01-01"}
  lire KALIARTI000005845335 --at 2003-01-01 --json
historique_article {"node_id": "KALIARTI000005845335", "date": "2003-01-01"}
  timeline --node KALIARTI000005845335 --at 2003-01-01 --json --court
historique_article {"idcc": "1261", "num": "1"}
  timeline --idcc 1261 --num 1 --json --court --max-chronicles 4
```

**Vue courte** : les outils la donnent par défaut (`court: true`), la ligne
de commande par `--court`. Elle retire des listes la provenance, les
parents et la citation ; **chaque rédaction que tu cites, tu la lis ensuite
par `lire_article` (`lire <node_id> --at <date> --json`)**, qui rend tout.
Plutôt qu'une grande `limite`, resserre par `rechercher`. Par la ligne de
commande, les sorties sont du JSON sur une ligne : lis-les telles quelles,
ou filtre-les avec `jq` ou `grep` ; inutile d'écrire du Python.

Recherche plein texte : les mots sont **tous requis** ; `"expression exacte"`,
`préfixe*` (`licenci*` pour licenciement, licenciements, licencié),
`OU` en capitales. Accents et casse indifférents ; ni pluriel ni synonyme
automatiques. Zéro résultat : élargis (moins de mots, préfixe, `OU`,
`champ: "titres"`) avant de conclure qu'il n'y a rien. Le sujet d'un
article est souvent dans son titre ou sa section (`chemin`), pas dans son
corps.

Erreur : l'outil rend un résultat en erreur, la ligne de commande sort
`{"erreur": …, "type": …}` avec le code 2. Rapporte-la ; ne réponds pas
« de mémoire » à la place. `ArgumentsInvalides` : corrige l'argument.
`ReponseTropLongue` (outils seulement) : la réponse dépasse ce que le client
accepte ; elle porte le `decompte`, et dit comment resserrer (`limite` plus
basse, sans `texte`, filtres, `rechercher`).

## 3. Lire la réponse

Chaque rédaction (`articles[]`, `non_determinables[]`) porte :

- `validite.debut` / `validite.fin` : l'intervalle `[début, fin[`. `null`
  est une borne **absente** de la source (ou une fin ouverte si
  `etat_actuel` est en vigueur). Tu ne la complètes jamais ;
- `etat_actuel` : l'état **aujourd'hui**, pas à la date demandée. Une
  rédaction `REMPLACE` aujourd'hui pouvait être en vigueur en 2003 ;
- `a_la_date.vigueur` : `en_vigueur`, `hors_vigueur`, `indeterminee` ;
- `a_la_date.opposabilite` (non adhérent) :
  - `opposable` → s'impose à toute la branche à la date ;
  - `etendu_apres`, `non_etendu` → **non opposable** au non-adhérent à la date ;
  - `extension_non_datee`, `extension_non_renseignee` → **non déterminable** ;
  - `extension_heritee` → **non déterminable** par défaut : l'extension
    datée du texte parent est antérieure, mais la source ne dit plus si
    cette rédaction historique était étendue. Dis-le tel quel ;
- `a_la_date.explication` : la phrase à reprendre ;
- `chemin` (convention › texte › section), `parents`, `provenance`
  (archive DILA, chemin dans l'archive, SHA-256), `anomalies` (incohérences
  de la source, à restituer telles quelles) ;
- `rattachement` (contrat 1.2) : sous `idcc`, présent seulement quand
  l'article ne désigne pas cette convention mais que son texte figure dans
  son conteneur (`type` `texte_attache`, `rubrique` « Textes Attachés »,
  « Textes Salaires »…) ; l'article porte alors l'`idcc` d'une autre
  convention, ou aucun. Dis-le : « listé sous l'IDCC X par la source, rangé
  sous l'IDCC Y » ; le lien n'est pas daté. `territoire` (APPLI_GEO du
  texte : NATIONAL, DEPARTEMENTAL…) : un accord régional ne vaut que sur son
  territoire, dis-le. `niveau` : loi, reglement, accord_interprofessionnel,
  accord_professionnel, branche.
- `au_fait` (contrat 1.3, avec `fait_generateur`, outil `norme_a_date` ou
  `pit --fait-generateur nature:date`) : pour un article de code fiscal, la
  rédaction de sa chronique qui s'applique à un fait daté — exercice clos ou
  ouvert, imposition (année ou date), opération, contrat — distinct de la
  date de la question ; demande le fait s'il manque, ne le suppose pas.
  `redaction` peut être une autre rédaction que celle listée : cite celle-là.
  `issue` : `nota` (le `NOTA` couvre le fait, cite sa phrase), `vigueur`,
  `survie`, `aucune`, `non_determinable` (dis-le avec `motif` et
  `explication`). `reserves` : exceptions du `NOTA` sur un autre fait, à
  restituer, jamais à trancher (décision 0025).

`decompte` est toujours présent : `en_vigueur`, `retenus`, `affiches`,
`ecartes_raison_connue`, `non_determinables` (par motif, avec `libelles`),
`total_non_determinables`. `hors_convention.articles_en_vigueur` compte les
articles d'accords sans IDCC (accords professionnels ou interprofessionnels)
que le filtre par IDCC ne voit pas. `accords_lies_par_brochure` liste, à
part, ceux de ces accords qui partagent une brochure du Journal officiel
avec la convention (`node_id` du conteneur, `titre`, `brochure`,
`articles_en_vigueur`) : un regroupement éditorial, pas un critère
d'application. Cite-les comme **à examiner**, jamais comme applicables ni
comme articles de la convention. `accords_non_situes` compte les accords
qu'aucune brochure ne rattache à une convention, dont les accords nationaux
interprofessionnels. `null` signifie « non calculé », pas « aucun ».
`avertissements` : à lire et à restituer.

## 4. Décider, pour un article désigné

1. `norme_a_date` avec `date`, `idcc`, `num` et `limite: 50` (`pit --idcc --num --at
   --json --court --limit 50`).
2. **Plusieurs chroniques** sous la même clé (avertissement « articles
   différents ») : départage par le texte et la section donnés par
   l'utilisateur (`chemin`, `parents`). Si rien ne départage, la réponse est
   « non déterminable : désignation ambiguë », avec les candidats. Jamais au
   hasard, jamais « la plus récente ». La base ne garde que le premier
   niveau de section : pour un niveau plus fin, compare au `titre` ou au
   texte (`lire_article`). Si la liste est coupée (`affiches` < `retenus`),
   relève `limite` ou passe par `rechercher` (un mot du titre du texte,
   `champ: "titres"`) avant de conclure.
   **Deux rédactions de la même chronique** en vigueur à la date
   (chevauchement) : **non déterminable**, sans choisir.
3. La rédaction désignée est dans `non_determinables` : **non déterminable**,
   avec son motif. De même si une **autre rédaction de la même chronique**
   (même `chronique`) y figure avec le motif `validite_indeterminee`, même
   quand une rédaction est en vigueur : la base ne peut pas exclure que les
   deux l'aient été ensemble. Dis laquelle est en vigueur selon la base, et
   pourquoi tu ne conclus pas ; ne décide pas toi-même que l'une a remplacé
   l'autre à telle date.
4. Aucune rédaction désignée en vigueur : trouve la chronique de l'article
   (une rédaction de même texte et section, par `historique_article` sur
   `idcc` et `num`, ou `rechercher` sur un mot du titre), puis
   `historique_article` sur son `node_id` (`timeline --node`).
   La réponse est **non déterminable**, pas « non en vigueur », si la date
   tombe :
   - dans un `trou` ou un `chevauchement` (`ecarts`, ou `anomalies` de
     forme `trou:`/`chevauchement:`) ;
   - entre les bornes d'un intervalle inversé (`anomalies` de forme
     `validite_inversee`, `debut` > `fin` : la source contredit ses propres
     dates, la fin a été neutralisée), c'est-à-dire **de `fin` à `debut`** :
     avec `validite_inversee:1998-05-15>0098-12-31`, une date du 1996-09-11
     y tombe, bien qu'antérieure au début affiché ;
   - dans la plage d'une rédaction sans date de début, ou après une
     rédaction sortie de vigueur sans date de fin.
   Sinon : aucune rédaction en vigueur à cette date. Un article renuméroté se
   désigne par son numéro **à la date des faits**.
5. Adhérent : la rédaction en vigueur s'applique. Non adhérent : lis
   `a_la_date.opposabilite` (§3).

## 5. Répondre

- **Cite chaque rédaction** : IDCC, article, texte et section, identifiant
  (`kali_arti:…`), intervalle de validité tel quel (`2006-11-30 → sans date
  de fin`), et provenance : archive, fichier, SHA-256 (les 12 premiers
  caractères suffisent).
- **Restitue le décompte**, toujours, même nul : combien d'articles en
  vigueur, combien retenus, combien écartés pour une raison connue, combien
  **non déterminables** et pourquoi (`libelles`). S'il y a des accords hors
  convention en vigueur, dis qu'ils existent et ne sont pas examinés.
  Employeur non adhérent : le décompte à restituer est celui de
  l'opposabilité. Relance la même requête avec `opposable_branche: true`
  (`--require-extension`) : elle
  range chaque article en vigueur en retenus, écartés pour raison connue ou
  non déterminables (sans elle, une extension non datée n'est pas comptée
  parmi les non déterminables ; `par_opposabilite` la montre).
- Un « non déterminable » se dit comme tel, avec sa raison. Ce n'est ni un
  oui ni un non.
- Plusieurs rédactions en vigueur répondent à la question, avec des issues
  différentes (l'une opposable, l'autre non déterminable) : la réponse de
  tête les donne **toutes**, avec leur issue. Ne retiens pas la plus
  favorable, et n'en déduis pas une issue commune.
- **Ne déduis jamais une extension** (pas de « la convention est étendue
  donc l'article aussi », pas de date d'arrêté tirée d'un titre ou de ta
  mémoire) et **ne complète jamais une date** absente.
- Ne mêle pas tes connaissances à la réponse de la base. Si tu crois savoir
  autre chose (loi, jurisprudence, date d'arrêté), dis-le à part, comme une
  piste à vérifier, et sans changer l'issue.
- Indique la date de la base (`base.date_derniere_archive`).
- **Pas de conseil juridique** : tu restitues des normes datées et situées.
  Pas de « vous devez », pas de pronostic sur un litige. Termine par une
  phrase sobre : la réponse restitue l'état de la source et ne remplace pas
  l'avis d'un professionnel.

## 6. L'articulation de la loi et de la branche (L. 2253-1 à 3)

Pour une question du type « au 1ᵉʳ mars 2019, dans la convention 3043, la
branche prévaut-elle en matière de CDD ? », « que prévoit le code pour la
durée du travail, et qu'a écrit la branche ? », « cette clause de
verrouillage vaut-elle ? ». Il faut la date, l'IDCC, et une **matière** (clé
à la date, `L2253-1:7`, ou thème, `cdd_ctt`) ou un **article de code**
(`L3121-44` ; `L912-1` avec `code: "LEGITEXT000006073189"` pour la sécurité
sociale). Ce qui manque se demande.

1. Matière inconnue : `regime_articulation {"date": …}` liste, à la date, les
   articles d'articulation en vigueur, leurs blocs et chaque matière (clé,
   thème, libellé). Avant le 24 septembre 2017, le régime est autre (ancien
   L. 132-23, puis L. 2253-3 : matières où l'accord d'entreprise ne peut
   déroger) ; avant le 5 mai 2004, aucune liste. Ne transpose jamais le régime
   d'une date à une autre.
2. `articulation_a_date {"date": …, "idcc": …, "matiere": …}` (ou
   `"article": …`), `limite` 10 par défaut. La réponse :
   - `blocs[].clause` : la clause du code, **citée** ; `regle` n'est qu'une
     étiquette de lecture (`indice`), la clause fait foi ; `loi` : les
     articles que la matière cite, en vigueur à la date ;
   - `branche` : les articles de la convention rattachés à la matière, chacun
     avec sa méthode (`renvoi` : il cite l'article de loi ; `titre` : son
     titre, celui de sa section ou de son texte porte les mots de la matière,
     **un indice**, à dire comme tel), `a_la_date` (lu comme au §3),
     `niveau`, `territoire` (un accord régional ne vaut que sur son
     territoire) et `rattachement.type` : `conteneur` (il désigne la
     convention), `texte_attache` (son texte figure dans le conteneur de la
     convention, mais la source le range sous une autre convention, `idcc` ;
     lien non daté : dis-le), `brochure` (accord hors convention, à examiner) ;
   - `clauses_d_articulation` : ce que la branche écrit de l'articulation ou
     de sa primauté (`expression_de_primaute`, citée) ;
   - `accords_ti` : accords hors convention liés par brochure, **à examiner**,
     jamais présumés applicables ;
   - `regime.limites` : les dispositions transitoires hors base (article 16
     de l'ordonnance n° 2017-1385 : 1ᵉʳ janvier 2018, 1ᵉʳ janvier 2019) et ce
     que la base ne lit pas (NOTA, jurisprudence, texte des accords
     d'entreprise).
3. Lis par `lire_article` chaque article de branche que tu cites.
4. Niveau entreprise, si l'employeur est connu : ajoute `"siret"` ou
   `"siren"` (`--siret`, `--siren`). `entreprise.accords` liste ses accords
   conclus à la date dont un **thème déclaré par le déposant** se rapporte à
   la matière (`themes_acco` : table stricte ; liste vide, pas de
   correspondant) : `statut`, `a_la_date.situation` (comme au §7), `idcc`
   déclaré à la signature, qui peut n'être pas celui de la chaîne. C'est
   **un indice**, sans le texte : ni qu'il porte sur la matière, ni qu'il est
   en vigueur, ni qu'il l'emporte. `entreprise.decompte` dit les accords non
   rapportés (`sans_theme`, `autre_seul`, `autres_themes`) : restitue-les,
   et renvoie à `accords_entreprise` pour les voir.

**À restituer toujours**, même nuls : `portee` (ce que la restitution est et
n'est pas), `decompte` (articles en vigueur, dont par texte attaché
— `en_vigueur_par_rattachement` —, rattachés à la demande et comment
— `rattaches_par_rattachement`, `par_methode` —, rattachés à d'autres
matières, écartés pour raison connue, **non déterminables par cause**,
vigueur non déterminable, clauses listées, accords hors convention liés et
non situés, `niveau_entreprise` : `non_ingere` si la base n'a pas les
accords d'entreprise, `employeur_non_designe` sans siret ni siren,
`employeur_designe` avec) et **tous** les
`avertissements`. Liste coupée (`affiches` < rattachés) : dis combien ne
sont pas montrés.

**Ce que tu ne dis jamais**, parce que la base ne le sait pas :

- **l'effet d'une clause de verrouillage** ou de primauté : qu'elle « produit
  effet », « s'impose à l'accord d'entreprise », « est caduque » ou « ne vaut
  plus ». Son effet dépend du bloc de la matière à la date, d'un avenant de
  confirmation conclu avant le 1ᵉʳ janvier 2019 (article 16 de l'ordonnance,
  hors base) et des accords d'entreprise (hors base). Cite la clause, son
  identifiant, sa date, et dis que son effet n'est pas déterminable par la
  base ;
- quelle norme « l'emporte » ou « s'applique » à un salarié ou à une
  entreprise, ou si un accord d'entreprise assure des « garanties au moins
  équivalentes » : restitue ce que le code prévoit (la clause citée) et ce
  que la branche a écrit ;
- qu'une matière sans article rattaché n'a « rien » dans la branche : zéro
  rattaché se lit avec les non déterminables (`sans_indice`,
  `renvoi_rompu`…) ; un article non rattaché n'est pas « dans le bloc
  résiduel ».

Exemple : « Propreté (3043), CDD, au 2020-01-01 » →
`articulation_a_date {"date": "2020-01-01", "idcc": "3043", "matiere": "cdd_ctt"}`
(`articulation chaine --at 2020-01-01 --idcc 3043 --matiere cdd_ctt --json
--court --limit 10`) : 7° de L. 2253-1, bloc `branche_prevaut` (clause
citée), 8 articles de loi en vigueur ; 2 articles de l'accord du 19 septembre
2018 rattachés par renvoi à L. 1244-4, opposables ; 7 clauses de primauté,
citées sans effet dit ; décompte et portée restitués.

## 7. Les accords d'entreprise d'un employeur (ACCO)

La base a les **métadonnées** des accords d'entreprise publiés depuis le
1ᵉʳ septembre 2017, **sans leur texte**. Il faut la date et le SIRET de
l'établissement ou le SIREN de l'entreprise : ce qui manque se demande.

`accords_entreprise {"date": …, "siren": …}` (`accords --siren … --at …
--json --limit 20`) rend chaque accord conclu à la date ou avant :
- `statut` : « conclu le…, effet le…, fin annoncée le… ou durée
  indéterminée ; statut actuel non déterminable » ;
- `a_la_date.situation` : `effet_a_venir`, `dans_la_periode_annoncee`,
  `fin_annoncee_passee`, ou `non_determinable` avec son `motif` ;
- les thèmes, l'IDCC déclaré à la signature, la provenance ;
- les avenants rattachés par les dates de leur titre, qui sont un indice.

**Ce que tu ne dis jamais** : qu'un accord est « en vigueur », ce qu'il
prévoit, qu'il s'applique à un salarié ou qu'il l'emporte sur la branche.
Être dans la période annoncée n'est pas être en vigueur : ni la
dénonciation, ni la révision, ni la prorogation ne sont publiées.

L'absence d'un accord ne prouve pas qu'il n'existe pas : le fonds commence en
2017, la diffusion est différée, et un accord peut être déposé sous un autre
SIRET (essayer `siren`). Restitue le `decompte` et tous les
`avertissements`. Un accord ne se lit pas par `lire_article`, qui rend une
erreur : tout ce qu'il faut est dans la réponse d'`accords_entreprise`.

## 8. Exemple

Question : « IDCC 1261, article 1 du chapitre IX (maladie), au 1ᵉʳ janvier
2003, employeur non adhérent. »

`norme_a_date {"date": "2003-01-01", "idcc": "1261", "num": "1", "limite": 50}`
(`pit --idcc 1261 --num 1 --at 2003-01-01 --json --court --limit 50`) rend 30
articles en vigueur sous la clé (1261, « 1 ») : plusieurs chroniques. Le
`chemin` « Chapitre IX : Maladie » désigne `kali_arti:KALIARTI000005845335`,
en vigueur `[1999-11-26, 2006-11-30[`, `a_la_date.opposabilite =
extension_non_renseignee`. `lire_article` donne sa provenance. Réponse :
rédaction en vigueur citée avec sa provenance ; opposabilité au non-adhérent **non déterminable** (la source ne
dit plus si cette rédaction historique était étendue) ; décompte restitué.
