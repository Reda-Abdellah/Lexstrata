# 0031 — ACCO en base : métadonnées seules, un nœud par accord au niveau « entreprise », jamais « en vigueur »

- Date : 2026-12-07
- Statut : acceptée (Reda, 2026-12-20) ; base avec ACCO à promouvoir (ACCES-05)
- Proposée à l'origine (DATA-12 ; prise en autonomie la nuit du 7 décembre, à valider par Reda)
- Tâche : DATA-12 (option B du relevé DATA-09, validée par Reda le 2026-12-07)
- Complète : [0010](0010-scope-v2-rattachements-types-niveau.md) (le niveau `entreprise` et le
  rattachement `entreprise`, réservés), [0027](0027-suppressions-de-la-source-appliquees-au-rejeu.md)
  (suppressions de la source), [0028](0028-base-de-reference-promue.md) (la promotion d'une
  base reste une décision de Reda).

## Contexte

Le fonds ACCO publie, pour chaque accord d'entreprise conclu depuis le
2017-09-01, un XML de métadonnées et un document bureautique (§7 de
[`03`](../03_sources_donnees.md)). Reda a retenu l'option B : les
métadonnées seules. Le XML ne porte aucun état, aucune dénonciation, aucune
révision, aucun lien de version ; le document bureautique porte le texte, et
ses propriétés nomment leurs auteurs (91,6 % des fichiers de 2026). Il
fallait décider comment un accord entre dans une base faite pour des
articles datés de la loi et de la branche, sans que rien de la branche ne
change, et sans jamais rien affirmer que la source ne dit pas.

## Décision

1. **Un fonds, une déclaration.** `Fond.ACCO`, cookbook `acco_meta_v1`
   (`juris.py build --fond acco`) : étage 1 `stage1_acco:AccoParser`, étage 5
   `stage5_avenants_acco:rattacher_avenants`, deux seuils. Pas d'étage 2, 3,
   4 ni 6 : ni extension, ni chronique, ni renvoi, ni conteneur.
2. **Lecture des archives.** Une archive ACCO se lit entière (registre du
   miroir) ou par son **préfixe XML** (`prefixes.json`) : l'instantané de
   63,3 Go n'est jamais téléchargé, ses 404 355 XML tiennent dans ses
   69,8 premiers Mo. La lecture s'arrête au premier fichier bureautique
   (préfixe) ou les saute sans les ouvrir (archive entière) ; aucun document
   n'est jamais rendu au parseur, ni son texte ni ses propriétés. La
   provenance désigne l'archive **publiée** et le XML, au SHA-256 du fichier,
   identique quel que soit le support lu.
3. **Un nœud par accord**, `acco_text:ACCOTEXT…`, nature `texte`, niveau
   `entreprise`, **sans texte** (`text` et `text_hash` nuls), état `INCONNU`
   (la source n'en publie pas : « en vigueur » est inaccessible par
   construction, `LegalState.is_in_force` est faux). Validité
   `[DATE_EFFET, DATE_FIN[` telle que publiée, sentinelle normalisée en
   `None` (fin : durée indéterminée ; effet : non daté, consigné).
4. **Champ d'application : l'entreprise, jamais la branche.** Le rattachement
   principal est `entreprise` (SIRET de dépôt, et l'IDCC que l'accord
   déclare **au jour de sa signature**, origine `META_ACCO/SIRET,
   META_ACCO/CODE_IDCC`). `nodes.idcc` reste nul : un accord d'entreprise
   n'est pas un texte de la convention, et aucune requête de branche (`pit
   --idcc`, articulation, étages KALI) ne doit le voir.
5. **Métadonnées dans une table à part**, `accords_entreprise`, une ligne par
   nœud, écrite avec lui (même fichier, même provenance) par `NormNode.accord`
   (`AccordEntreprise`, pydantic) : nature, numéro, SIRET et sa clé, raison
   sociale, APE, IDCC brut et normalisé, unité et signataires (codes bruts,
   non documentés), syndicats, thèmes, six dates, conformité de la
   publication, nom du fichier bureautique (un pointeur, jamais lu). Une
   republication qui change une métadonnée ou le titre est journalisée
   `meta_changed` (empreinte), une republication identique non.
6. **Incohérences consignées, jamais corrigées** (`stage1_acco.ANOMALIES`) :
   `validite_inversee`, `fin_egale_effet`, `annee_aberrante`,
   `depot_avant_signature`, `diffusion_avant_signature`,
   `signature_avant_fonds`, `effet_sentinelle`, `date_illisible`,
   `siret_cle_invalide`, `siret_absent`. Une date aberrante (`0020-12-31`)
   reste telle quelle dans `accords_entreprise` ; un intervalle inversé voit
   sa fin neutralisée dans la validité, comme partout dans la base.
7. **Avenants rattachés par le titre** (étage 5), règle du relevé DATA-09
   (`acco_releve.rattacher`, versionnée `titre:v1`), recalculée sur toute la
   base à chaque build, écart seul écrit : table `acco_avenants`, une ligne
   par avenant, la base trouvée ou `NULL`, l'issue (méthode du lien ou motif
   de son absence) et la règle. Le lien est un indice lu dans la source, pas
   un lien qu'elle publie ; il n'entre pas dans `edges`.
8. **Suppressions de la source** (décision 0027) étendues à ACCO : la ligne
   qui nomme le XML d'un accord le retire de `nodes` (ligne gardée dans
   `suppressions`, `deleted` au journal) ; celle qui nomme son document est
   consignée `document`, sans effet. La ligne de métadonnées du retiré reste
   dans `accords_entreprise`, invisible : toute lecture joint `nodes`.
9. **Restitution sans « en vigueur »** (`juris/query/acco.py`,
   `juris.py accords`) : statut « conclu le…, effet le…, fin annoncée le…
   (ou durée indéterminée) ; statut actuel non déterminable » ; situation à
   la date sur les seules dates publiées (`effet_a_venir`,
   `dans_la_periode_annoncee`, `fin_annoncee_passee`, ou `non_determinable`
   motivé) ; décompte obligatoire ; avertissements sur la couverture (fonds
   depuis 2017, diffusion différée : l'absence d'un accord ne prouve pas son
   inexistence), l'établissement de dépôt, la rétroactivité, la prorogation
   possible d'une fin annoncée. Module neuf, contrat à part
   (`VERSION_SORTIES_ACCO` 1.0) : les sorties de `pit` et de `Lecture` ne
   changent pas.
10. **Version de schéma inchangée** (v1.1.0) : ajouts sur un fonds neuf,
    aucun nœud KALI ou LEGI ne change ; la monter récrirait la provenance de
    chacun au prochain rejeu forcé et le contrat figé des sorties.

## Conséquences

Mesuré sur `agents/nuit.sqlite`, copie de la référence (§2.11 de
[`02`](../02_these_et_architecture.md)) : 408 036 accords en 3 min 47 s,
+0,76 Go (l'estimation de DATA-09, 0,2 à 0,3 Go, était trop basse : la
provenance par nœud, convention de la base, pèse 456 octets) ; KALI et LEGI
identiques table par table ; second rejeu : rien d'écrit ; les étages KALI
et LEGI, rejoués sur la base qui a ACCO, n'écrivent rien non plus. Avenants
rattachés : 9 053 sur 61 018, la mesure de DATA-09 à l'unité.

- **ACCO n'est que dans `nuit.sqlite`.** La référence `derived/juris.sqlite`
  n'a pas changé ; la promouvoir est une décision de Reda (0028). Les
  chiffres de `README.md`, qui décrivent la référence, ne changent pas.
- Le serveur MCP et le skill ne servent pas ACCO (pas d'outil ajouté) : un
  outil n'aurait rien à lire tant que la référence n'a pas ACCO.
- L'articulation (DATA-11) dit toujours `niveau_entreprise: non_ingere` ;
  relier la chaîne loi → branche → entreprise est une suite, après promotion.
- Retour arrière : retirer `cookbooks/acco_meta_v1/` ; sur une base, supprimer
  les nœuds `fond = 'acco'`, leurs lignes de journal et d'archives, et les
  deux tables ACCO. Aucune autre table n'est touchée.
- Ouvert : ce que veulent dire les codes d'unité et de signataires (DTD non
  lue) ; si la fin annoncée est comprise (le jour même est rendu non
  déterminable) ; le texte d'un sous-ensemble (option C), hors de cette
  décision.
