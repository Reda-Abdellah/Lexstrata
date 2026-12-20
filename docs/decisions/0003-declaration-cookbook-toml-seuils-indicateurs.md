# 0003 — Déclaration de cookbook en TOML, lue par build ; seuils rapportés, pas appliqués

- Date : 2026-12-02
- Statut : acceptée

## Contexte

`cookbooks/kali_idcc_v1/kali_idcc_v1.yaml` déclarait des étages et des seuils
qu'aucun code ne lisait : le parseur se choisissait dans un dictionnaire de
`run.py`, les étages 2 et 3 y étaient appelés en dur. Les seuils annoncés
(« une régression en dessous est un échec de build ») n'étaient donc ni tenus
ni vérifiés. Mesure sur le fonds complet, le 2 décembre 2026 :

| Seuil déclaré | Mesure |
|---|---|
| articles étendus datés ≥ 85 % | 81,93 % (123 874 / 151 201) |
| chroniques sans chevauchement | 1 980 chroniques sur 19 565 multi-rédactions, 2 220 paires |
| anomalies consignées | non défini ; 0 chevauchement consigné comme tel |

DATA-02 (LEGI) a besoin d'un cookbook par fonds.

## Décision

- **Format TOML**, lu par `tomllib` (bibliothèque standard depuis Python
  3.11). `pyyaml` aurait été une dépendance pour du confort ; il n'est pas
  installé dans `.venv`. Le YAML passait en TOML sans perte.
- **Schéma fermé** (`juris/cookbook/declaration.py`, pydantic,
  `extra="forbid"`) : une clé que le code ne lit pas, une métrique inconnue ou
  un `call` introuvable sont refusés au chargement. Le descriptif (source,
  licence, archives ingérées) va dans le `README.md` du cookbook, les
  justifications en commentaires.
- **`build` exécute la déclaration** : le parseur et les étages appliqués à la
  base sont désignés par `module:attribut` ; `build --fond <f>` cherche
  l'unique déclaration de ce fonds sous `cookbooks/`.
- **Un seuil non tenu est un indicateur**, rapporté en fin de build avec la
  valeur mesurée (`seuils` dans la sortie) ; il ne fait pas échouer le build.
  Un seuil fixé d'avance peut être arbitraire : la décision se prend sur les
  chiffres.
- **Le seuil de 85 % est gardé** et la base déclarée hors seuil, raison
  écrite : l'écart vient des 3 510 textes étendus publiés sans libellé
  d'extension, que KALI seul ne peut dater.
- **« Anomalies consignées » devient mesurable** : part des chevauchements de
  chronique qui portent une anomalie `chevauchement…` (cible 100 %, mesuré
  0 %). La consignation par l'étage 3 est une tâche à part (DATA-06).

## Conséquences

- Ajouter un fonds = écrire une déclaration ; `run.py` n'a plus de table de
  parseurs.
- La sortie de `build` change : la clé `extension` devient
  `datation_opposabilite` (nom de l'étage déclaré) ; `seuils` et `cookbook`
  (version, chemin, SHA-256 de la déclaration) s'ajoutent.
- Les trois seuils de `kali_idcc_v1` sont rapportés non tenus à chaque build
  tant que la source ou l'étage 3 ne changent pas. C'est voulu.
- Un build qui doit échouer sur un seuil (cron, CI) demandera une option
  explicite, à décider le jour où le besoin existe.
