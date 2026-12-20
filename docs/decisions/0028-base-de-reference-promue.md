# 0028 — La base d'intégration du 7 décembre devient la base de référence

- Date : 2026-12-07
- Statut : acceptée (décision de Reda)

## Contexte

La base de référence, `derived/juris.sqlite` (sha256 `f6917534…`, 1,6 Go),
était figée au 2 décembre : KALI seul, avec les chiffres d'EVAL-01. Tout ce
qui a été intégré depuis (LEGI social et fiscal, `NOTA`, rattachements,
renvois, articulation, suppressions de la source) ne vit que dans la base
d'intégration, `derived/agents/integration.sqlite`. Le serveur MCP
(`.mcp.json`), la CLI et le skill lisent la référence par défaut : ils
servaient une base sans aucun code, alors que les bancs v2, de
l'articulation et fiscal ont été mesurés sur la base d'intégration.

## Décision

- `derived/juris.sqlite` est désormais une copie de la base d'intégration au
  7 décembre, 13 h 30 : sha256 `d2f2ff3aa6f76b1d…`, 3 409 215 488 octets
  (KALI, LEGI social et fiscal, DATA-17 compris).
- Avant la copie, la base d'intégration a été rejouée sans `--force` sur le
  code du commit `712b32c` : KALI (6 min 53 s) puis LEGI (1 min 20 s). Le
  fichier n'a pas changé (même empreinte, même date de modification).
- L'ancienne référence est gardée, intacte, sous
  `derived/juris_2026-12-02.sqlite` (sha256 `f6917534…`) : c'est la base
  des chiffres d'EVAL-01 qui ont été mesurés sur la référence.
- Aucun chemin par défaut ne change : `.mcp.json`, `scripts/juris.py`, le
  serveur et le skill lisent toujours `derived/juris.sqlite`.

## Conséquences

- La référence reste figée, comme le veut la décision 0006 : les agents
  travaillent sur des copies, et la base d'intégration continue d'évoluer
  sous `agents/`. Une nouvelle promotion suit la même méthode : rejeu sans
  changement, copie, empreinte vérifiée.
- Un banc qui lit la référence par défaut (`bench --db`) lit désormais la
  nouvelle base. Pour rejouer EVAL-01 à l'identique, il faut passer
  `--db …/derived/juris_2026-12-02.sqlite`.
- Revenir en arrière : renommer `juris_2026-12-02.sqlite` en `juris.sqlite`.
- Place : 3,4 Go de plus sur `/home` (252 Go libres au 7 décembre).
