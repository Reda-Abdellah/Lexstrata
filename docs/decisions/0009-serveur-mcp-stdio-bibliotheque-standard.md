# 0009 — Serveur MCP : transport stdio en bibliothèque standard, réponses bornées pour le client

- Date : 2026-12-06
- Statut : acceptée (Reda, 2026-12-07, validée en bloc avec les décisions proposées 0007 à 0025)
- Proposée à l'origine, prise en autonomie par l'agent d'ACCES-02 (vague 2,
  décision 0006) ; à valider par Reda. Numéro 0009 : 0008 est réservé à
  DATA-10.

## Contexte

ACCES-02 expose la base à tout client MCP par un serveur en lecture seule,
adaptateur mince sur `Lecture` (décision 0007). La tâche prévoyait le paquet
`mcp` en extra optionnel, « pour ne pas réécrire le protocole ». Mesuré avant
de choisir, le 6 décembre 2026 :

**Le paquet `mcp`** (2.3.0) s'installe (réseau disponible ; essai à blanc
puis installation dans un répertoire jetable, pas dans le venv partagé) :

- 23 paquets ajoutés à un venv qui en compte 11, aucun mis à jour :
  `cryptography`, `cffi`, `starlette`, `uvicorn`, `sse-starlette`,
  `httpx2`, `httpcore2`, `opentelemetry-api`, `PyJWT`, `jsonschema`,
  `rpds-py`, … ; 33 Mo hors pydantic. Presque tout sert HTTP et
  l'authentification, dont un serveur stdio n'a pas l'usage ;
- démarrage jusqu'à la réponse à `initialize` : **759 ms** pour un serveur
  SDK d'un seul outil (import de `mcp.server` : 600 à 940 ms), contre
  **22 ms** pour un serveur témoin en bibliothèque standard. Le serveur juris
  complet répond en 211 à 270 ms (import de `Lecture`, schémas).

**Ce que Claude Code parle**, journalisé par un serveur témoin (Claude Code
2.1.334) : `server/discover` d'abord (révision 2026-07-28, sans état) ;
sur l'erreur -32601, `initialize` en révision 2025-11-25, puis
`notifications/initialized`, `tools/list` et `tools/call`. C'est tout. Ce
sous-ensemble tient en 123 lignes de code (`juris/serve/stdio.py`, ligne de
commande et instructions comprises).

**Ce que Claude Code fait des réponses**, mesuré de même :

- il ne passe au modèle que `structuredContent` quand il est présent, pas le
  bloc texte : pas de double coût ;
- un `outputSchema` de 64 Ko ne change pas les jetons d'entrée (7 827
  contre 7 816) : il n'est pas envoyé au modèle ;
- les `instructions` du serveur vont dans le prompt système ;
- **taille** : sur des réponses juris réelles, 46 869 caractères sont lus ;
  50 234 sont déposés dans un fichier dont le modèle ne voit qu'un aperçu de
  2 Ko ; dès 53 624, refus (« exceeds maximum allowed tokens »). Sans outil
  de fichiers, le modèle ne lit ni l'un ni l'autre ; dans les essais, il a
  tenté `jq` par Bash, qu'il n'avait pas. Une réponse `norme_a_date` sous
  l'IDCC 1090 avec `limite` 50 pèse 108 Ko en vue courte (50 rédactions
  retenues et 50 non déterminables).

## Décision

1. **Transport stdio en bibliothèque standard**, sans le paquet `mcp` :
   JSON-RPC 2.0, une ligne par message ; `initialize` (révisions
   2024-11-05 à 2025-11-25), `ping`, `tools/list`, `tools/call` ;
   notifications ignorées ; toute autre méthode, `server/discover` compris,
   -32601. La dépendance éviterait environ 80 lignes en ajoutant 23
   paquets : par la règle de `CLAUDE.md`, c'est du confort.
2. **Le contrat est séparé du transport.** `juris/serve/outils.py` porte
   les six outils (arguments pydantic aux noms des paramètres de `Lecture`,
   descriptions, schémas, appel) ; `juris/serve/stdio.py`, le protocole.
   Passer au SDK, c'est remplacer le second seul.
3. **Mêmes réponses que la ligne de commande.** `structuredContent` et le
   bloc texte sont le JSON de `juris.py … --json`, à l'octet près (testé
   pour `pit`, `recherche`, `lire`, `timeline`). `outputSchema` est le
   schéma pydantic de la sortie ; les champs que la vue courte retire n'y
   sont pas requis. Les erreurs d'outil sont des résultats `isError` portant
   `{"erreur", "type"}`, comme `--json` les écrit.
4. **Vue courte par défaut** pour les outils qui listent (la ligne de
   commande la demande par `--court`) ; `limite` au plus 50.
5. **Réponse bornée** : au-delà de 48 000 caractères de JSON compact (ce
   que Claude Code transmet), l'outil ne l'envoie pas et rend
   `ReponseTropLongue`, avec le décompte et la façon de resserrer ;
   `--taille-max` règle le seuil pour un autre client. Jamais de réponse
   tronquée ou déposée hors de vue.
6. **Chaque sortie porte son décompte.** `etat_de_la_base` rend
   `EtatDeLaBase` : `EtatBase` plus le décompte de toute la base à une date
   (par défaut celle de la dernière archive), en mode opposable à toute la
   branche, par `norme_a_date(limite=0)` : 1 à 3 s de plus. C'est la seule
   différence avec `stats --json`.
7. Outils annotés en lecture seule (`readOnlyHint`, `idempotentHint`,
   `openWorldHint: false`) ; les instructions du serveur résument le
   protocole du skill (trois informations, décompte, citation, non
   déterminable, pas de conseil juridique).

## Conséquences

- Essai par `claude -p` (Sonnet, effort `medium`, abonnement claude.ai,
  sans clé d'API) sur les 12 questions du banc et les 2 questions libres
  d'ACCES-01, même skill et même base, deux passages : **même issue et même
  rédaction par les outils et par la ligne de commande, 14 sur 14 aux deux
  passages** ; 9 puis 10 justes sur 12 de chaque côté (entre les deux, la
  règle de l'intervalle inversé a été précisée dans le skill ; restent
  S1-014, ACCES-03, et S3-004, DATA-07). Par les outils : aucune commande
  refusée (12 puis 15 par la ligne de commande : `python -c`, variables du
  shell), aucune réponse déposée hors de vue (une par la ligne de commande),
  durée médiane 13 à 15 s contre 17,5 à 18 s. Les définitions
  d'outils et les instructions coûtent 2 892 jetons d'entrée de plus par
  requête (en cache après la première).
- Rien à installer : le serveur tourne dans le venv tel quel, et ses tests
  (client stdio en sous-processus, sans réseau) passent partout.
- Le serveur ne parle pas la révision 2026-07-28 (sans état, par
  `server/discover`) : Claude Code retombe sur la poignée de main. Si un
  client l'exige sans repli, passer au SDK : `pip install mcp`, réécrire
  `stdio.py` ; `outils.py` et les tests de contrat restent.
- Le seuil de 48 000 caractères suit Claude Code 2.1.334 ; si le client
  change, il se remesure comme ici : un serveur témoin rend des réponses
  juris réelles de tailles croissantes, et l'on lit dans la transcription
  `stream-json` lesquelles le modèle a reçues.
- `EtatDeLaBase` est un ajout côté serveur, faute de pouvoir toucher
  `sorties.py` pendant la vague 2 : à reprendre dans `Lecture` et `EtatBase`
  (ACCES-03), pour que la ligne de commande dise la même chose.
- Revenir en arrière : supprimer `juris/serve/`, `.mcp.json`, l'entrée
  `juris-mcp` de `pyproject.toml` et la table d'outils du skill.
