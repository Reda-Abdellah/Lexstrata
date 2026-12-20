# 0013 — Fenêtres consignées : non déterminables à la date ; la règle R2 en option

- Date : 2026-12-06
- Statut : acceptée (Reda, 2026-12-07, validée en bloc avec les décisions proposées 0007 à 0025)
- Proposée à l'origine, prise en autonomie par l'agent d'ACCES-03 (vague 2,
  décision 0006) ; à valider par Reda. Numéro provisoire : à renuméroter à
  l'intégration si une autre décision l'a pris.

## Contexte

L'étage 3 consigne sur les deux rédactions de chaque paire consécutive non
raccordée d'une chronique `trou:<début>/<fin>:<voisine>` et
`chevauchement:<début>/<fin>:<voisine>` (DATA-06) ; l'étage 1, les bornes
inversées `validite_inversee:<début>><fin>`. `pit` ne les lisait pas : à
une date dans un trou ou entre des bornes inversées, il répondait « aucune
rédaction en vigueur » (8 des 10 affirmations fausses de (c) au banc v1) ;
dans un chevauchement, il rendait une ou deux rédactions sans le dire.
Mesures au §3.4 de [`02`](../02_these_et_architecture.md), banc au §5 de
[`06`](../06_banc_point_in_time.md).

## Décision

1. **Une fenêtre consignée qui couvre la date rend la rédaction non
   déterminable**, avec un motif distinct : `trou_dans_la_chronique`,
   `chevauchement`, `validite_inversee`. Les rédactions ne sont ni
   supprimées ni corrigées : elles passent de la liste à
   `undetermined()` / `non_determinables`, anomalie et voisine comprises.
2. **Un chevauchement sort des retenus, dans les deux modes.** Plutôt que de
   rester listé avec un signalement : 174 des 2 220 paires ont leurs deux
   rédactions sous des numéros différents, et sous l'un d'eux `pit` en
   rendait une seule, sans rien dire. L'invariant de la décision 0004 tient :
   sous `require_extension`, tout article en vigueur est retenu, écarté pour
   raison connue, ou non déterminable ; sans elle, retenu ou non déterminable
   pour chevauchement. Le validateur de `Decompte` l'exige.
3. **Un trou se compte une fois** (par paire) ; la rédaction rendue est celle
   qui le précède si les filtres la désignent. Trou et bornes inversées
   portent sur des articles hors vigueur selon leur intervalle : comptés à
   part, comme `validite_indeterminee`.
4. **La règle R2 n'est pas appliquée par défaut.** Clore une rédaction
   sortie de vigueur sans date de fin par l'entrée en vigueur de la suivante
   ne vaut, d'après ce que la source date, que pour `REMPLACE` (89,2 % de
   fins égales au début suivant, 4,2 % de chevauchements masqués) et
   `MODIFIE` (92,6 %, 1,5 %) ; pas pour `ABROGE`, `PERIME`, `DENONCE`
   (15,6 à 36,1 %). Option `close_by_successor` (`--close-by-successor`,
   `clore_par_remplacante`), restreinte à `REMPLACE` et `MODIFIE`, comme
   l'extension héritée (décision 0004) qui est plus sûre (99,4 %) et pas
   davantage appliquée par défaut.
5. **Les écarts d'un historique se lisent dans l'étage 3**, sur la chronique
   entière, quand la base les porte ; recalculés sur la vue (IDCC, numéro)
   sinon. Ordre des rédactions : début, puis identifiant, comme l'étage 3.
6. **Fonds KALI par défaut** dans `pit` (`fond`, `--fond`, `tous` pour
   lever le filtre), depuis que LEGI partage la base (DATA-08).

## Conséquences

- Banc v1, condition (c) : 185 → 193 réponses justes, 10 → 2 affirmations
  fausses, aucune réponse juste devenue fausse ; 194 avec R2.
- Contrat de sortie 1.1 (ajouts seulement) : motifs `trou_dans_la_chronique`,
  `chevauchement`, `validite_inversee` présents à zéro compris dans
  `non_determinables` ; sans opposabilité, `retenus` peut être inférieur à
  `en_vigueur` ; `ALaDate.motif`, `Filtres.fond`,
  `Filtres.fenetres_consignees`, `Filtres.clore_par_remplacante`,
  `Base.fenetres_consignees`, `Ecart.redactions`, `Ecart.fenetre`,
  `Entonnoir.apres_fonds`, `EtatBase.decompte`, `EtatBase.avertissements`.
- Une base dont l'étage 3 n'a pas été rejoué rend les réponses d'avant et le
  dit (`base.fenetres_consignees: false`, avertissement) ; `build` sans
  `--force` suffit (16 s).
- Coût : nul sous un IDCC ; +0,4 à +0,8 s sur le fonds entier sans filtre.
- Limites publiées : chevauchements à fin ouverte non consignés (380
  chroniques aujourd'hui, dont 350 couples `VIGUEUR_ETEN` /
  `VIGUEUR_NON_ETEN`), signalés par un avertissement mais listés ; trou
  couvert par une rédaction non consécutive, où la base s'abstient.
- Revenir en arrière : `PointInTime(read_anomalies=False)`,
  `Lecture(fenetres_consignees=False)`, `--ignore-anomalies` ; vérifié sur le
  banc, la passe est identique octet pour octet à celle d'avant. Appliquer
  R2 par défaut : changer la valeur par défaut de `close_by_successor`.
