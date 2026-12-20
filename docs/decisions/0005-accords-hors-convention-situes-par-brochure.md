# 0005 — Accords hors convention : situés par brochure, listés à part, sans IDCC attribué

- Date : 2026-12-02
- Statut : acceptée

## Contexte

44 466 articles (14,4 %) n'ont pas d'IDCC, et `pit --idcc` ne les voit pas.
Mesure de DATA-05 (`python -m juris.cookbook.rattachement`, base du
1ᵉʳ décembre 2026) :

- tous relèvent d'un conteneur que la source déclare `NATURE=TI`. Les 974
  conteneurs sans IDCC sont `TI`, les 420 autres sont `IDCC` : ce n'est pas
  un défaut d'ingestion ;
- 113 d'entre eux appartiennent à un texte que la source range *aussi* dans
  les « Textes Attachés » d'une convention (13 textes, dont un sous deux
  IDCC). Le même mécanisme touche 12 613 articles qui ont déjà un IDCC : leur
  texte est listé sous une autre convention (131 IDCC), que `--idcc` ne
  voit pas ;
- les conteneurs portent des numéros de brochure JO (`NUMS_BROCH`), que
  l'étage 1 n'ingère pas. Une brochure partagée avec une convention situe
  52,2 % des articles TI (médiane 1 IDCC, p90 6, max 51). Les activités
  (`ACTS_PRO`, libellés identiques) n'ajoutent que 2 329 articles ;
- 94 conteneurs TI sont d'anciennes conventions. Au 1ᵉʳ janvier 1990,
  `--idcc 2120` voit 9 articles en vigueur ; la convention des banques de
  1975, TI et de même brochure, en a 305 ;
- en vigueur au 2 décembre 2026 : 782 accords TI. Par IDCC concerné, ceux
  qui partagent sa brochure : médiane 3, p90 13, max 30.

## Décision

1. **Aucun IDCC n'est attribué** à un article d'un conteneur TI, même quand
   une convention liste aussi son texte. La source le range hors convention.
   Un IDCC unique ne représente pas un rattachement multiple, et
   l'attribuer aux 113 seulement traiterait autrement les 12 613 autres.
2. L'étage 1 ingère `NATURE` et `NUMS_BROCH` des conteneurs. `ACTS_PRO`
   n'est pas utilisé pour rattacher.
3. `pit --idcc X` restitue **à part**, au niveau de l'accord, les accords TI
   en vigueur à la date qui partagent une brochure avec X, en disant que le
   lien vient de la brochure. Il **décompte** les accords TI en vigueur non
   situés (sans brochure, ou brochure d'aucune convention), dont les accords
   nationaux interprofessionnels. Ces accords ne sont jamais mêlés aux
   articles de la convention : la brochure est un regroupement éditorial du
   Journal officiel, pas un critère d'application. Un accord ainsi listé est
   à examiner, pas présumé applicable.
4. Le rattachement multiple (un texte sous plusieurs conventions, ou un
   accord sous plusieurs brochures) relève de la généralisation de `Scope`
   (DATA-02).

## Conséquences

- La base est à rebâtir, ou ses conteneurs à rejouer, après la modification
  de l'étage 1.
- Une brochure portée par plusieurs conventions (32 sur 315) fait apparaître
  l'accord sous chacune.
- Un accord national interprofessionnel n'apparaît que dans le décompte. Le
  rattacher à toutes les branches demanderait de lire son champ
  d'application dans le texte : la mesure à faire d'abord est déterministe.
- `pit` ne voit toujours pas les 12 613 articles listés sous une seconde
  convention tant que `Scope` n'accepte qu'un IDCC.
