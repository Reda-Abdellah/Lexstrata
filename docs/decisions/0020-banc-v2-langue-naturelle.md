# 0020 — Banc v2 : questions rédigées par gabarits, contrat de réponse commun, (d) par le serveur MCP et le skill

- Date : 2026-12-07
- Statut : acceptée (Reda, 2026-12-07, validée en bloc avec les décisions proposées 0007 à 0025)
- Proposée à l'origine, prise en autonomie par l'agent d'EVAL-02 (vague du
  2026-12-07) ; à valider par Reda.

## Contexte

Le banc v1 pose 200 questions structurées (§1 à §5 de
[`06`](../06_banc_point_in_time.md)). EVAL-02 mesure la chaîne complète sur
des questions en langue naturelle, même vérité, avec trois conditions : LLM
seul (a), RAG naïf (b), LLM avec les six outils MCP et le skill (d). Quatre
choix engagent la lecture des chiffres ; les mesures qui les fondent sont au
§9 de `06`.

## Décision

1. **Questions rédigées par gabarits déterministes**, pas reformulées par un
   modèle. Règle de `CLAUDE.md` : la version déterministe d'abord. Elle
   couvre ce que demande la tâche (date et adhésion parfois données
   indirectement, article désigné par son sujet) : 200 questions sur 200
   passent la relecture, 145 désignent l'article par son titre ou sa
   section. Une reformulation par un modèle serait plus variée, mais non
   reproductible, et chaque question devrait être revérifiée contre la
   vérité. La variété lexicale reste la limite du banc.
2. **L'unicité d'une désignation par le sujet se vérifie dans le corpus
   relu du banc** (`corpus_xml`), jamais dans la base évaluée : la vérité
   reste indépendante. Un sujet qui désigne, dans le même texte et à la même
   date, un autre article en vigueur ou de vigueur indécidable n'est pas
   retenu ; la question passe alors par le numéro.
3. **(d) = `claude -p` avec le seul serveur `juris` et le skill joint au
   prompt système.** `--mcp-config` (serveur du dépôt par `PYTHONPATH`, base
   d'intégration ouverte en lecture seule), `--strict-mcp-config`,
   `--tools ""` (aucun outil intégré), `--allowedTools` limité aux six
   outils, `--setting-sources ""`, répertoire vide. Le skill est joint entre
   balises `<protocole>` : l'outil `Skill` est un outil intégré, absent avec
   `--tools ""`, et les skills du projet ne se chargent pas sans réglages.
   L'empreinte du skill figure dans chaque réponse.
4. **Un contrat de réponse commun aux trois conditions** (issues du v1, plus
   `precision_requise` et une `provenance` structurée), et, pour (a) et (b),
   une seconde passe avec le prompt et le schéma du v1 tels quels, seule
   comparable au v1. Mesuré au pilote, sur 10 questions, pour le modèle
   seul : sur la forme structurée du v1, 5 affirmations avec le contrat du
   v1, aucune avec le contrat v2 ; sur les questions rédigées, 4 sans la
   provenance, 1 sans la précision, aucune avec les deux. Le contrat change
   la réponse : les deux passes se publient.
5. **Ménager l'allocation du compte** : pilote de 10 questions par
   condition, puis passes complètes l'une après l'autre ; au plus deux
   invocations en parallèle ; plafond indicatif de 1,50 $ par question pour
   (d) (sept fois le maximum du pilote) ; arrêt propre sur la limite
   d'usage, reprise par `--out`.

## Conséquences

- Résultats du 7 décembre 2026, sur les 200 questions, sous le contrat v2 :
  (d) 188 justes, 5 affirmations fausses ; (b) 87 et 29 ; (a) 37 et 6, avec
  153 abstentions à tort sur 160. (c), la base seule sur la forme
  structurée, fait 194 et 1. Toutes les pertes de (d) par rapport à (c) sauf
  une viennent d'une désignation par une section, le plus souvent de
  deuxième niveau ou plus, que la base ne garde pas (§9.5 de `06`).
- Coût des cinq passes : 17,8 M jetons d'entrée (13,0 M en cache),
  0,81 M de sortie, 28,94 $ au tarif public, sans API facturée ; (d) seul,
  14,6 M et 15,51 $. Limite d'usage non atteinte.
- Pas de condition (c) sur les questions rédigées : un analyseur
  déterministe inverserait les gabarits, ce qui ne mesurerait rien. La
  référence de (d) est (c) sur les questions structurées, même base.
- Le banc v2 dépend du skill et du serveur tels qu'ils sont au moment de la
  passe ; leurs empreintes sont consignées (§9.3 de `06`).
- Revenir en arrière : supprimer `juris/eval/banc_nl.py`,
  `tests/test_banc_nl.py` et `JURIS_DATA_ROOT/eval/pit_v2/` ; le v1 n'en
  dépend pas.
