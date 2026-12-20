# 0002 — Backlog versionné dans docs/tasks, décisions dans docs/decisions

- Date : 2026-12-02
- Statut : acceptée

## Contexte

Les mesures vivaient dans `docs/02`, le travail restant dans des cases à
cocher de la feuille de route, et les raisons des choix dans le texte de l'un
ou de l'autre. Lancer des tâches dans plusieurs sessions en parallèle demande
qu'une session neuve trouve seule ce qui est ouvert, dans quel ordre, et ce
que chaque tâche modifie.

## Décision

- `docs/tasks/` : un fichier par tâche ou épopée, frontmatter validé,
  `INDEX.md` généré par `make index`, `archive/` pour ce qui est fermé.
  Version allégée du schéma d'origine : pas de jalons, pas de registre
  d'expériences, générateur en bibliothèque standard.
- `docs/decisions/` : une décision par fichier, numérotée.
- La feuille de route décrit l'orientation et pointe vers les épopées ; elle
  ne duplique pas les listes de tâches.
- `CLAUDE.md` donne l'ordre de lecture ; `docs/README.md` la carte de la
  documentation.

## Conséquences

- « Où en est-on » se lit dans `docs/tasks/INDEX.md`.
- Une tâche se lance dans une session neuve par `/start-task <ID>`.
- Les mesures restent dans `docs/02` ; un registre de mesures séparé ne se
  justifiera que si leur nombre rend `02` illisible.
