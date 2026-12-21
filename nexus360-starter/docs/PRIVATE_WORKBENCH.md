# Mémoire privée, rapports relus et supervision

Livraison locale du 13 décembre 2026, migration additive `0011`, API `0.4.2+ai.workbench.1`.

## Utilisation

Après connexion, le panneau **Mémoire privée** permet de créer un brouillon, de le modifier, de confirmer la version relue, puis de l’archiver ou de le restaurer. **Garder un extrait en mémoire** sur une mission terminée crée également un brouillon : la réponse IA n’est jamais confirmée automatiquement. Toute modification du titre ou du contenu retire la confirmation. Confirmer atteste une relecture humaine, pas la véracité des affirmations.

Le champ facultatif **Mémoire privée · Recherche facultative** d’une nouvelle mission recherche des mots dans les notes confirmées, actives et appartenant au compte. Deux extraits de 350 caractères au maximum sont figés avec leur titre, identifiant et empreinte. Les sources apparaissent dans le détail de la mission avec les repères `[S1]` et `[S2]`. Le modèle reçoit ces données comme un contexte non fiable et doit citer les repères utiles. Une citation peut rester erronée : aucune validation factuelle automatique n’est revendiquée. Un champ vide n’ajoute aucun contexte. Sans résultat confirmé, la mission est refusée explicitement (409).

La demande brute conserve ses limites de 1 200 caractères en collaboration et 6 000 en mode simple. Avec les extraits, l’entrée effective est limitée respectivement à 2 400 et 6 000 caractères ; raccourcir la demande en cas de dépassement. Le contexte Ollama reste 2 048 tokens, ce qui ne garantit pas la conservation de chaque détail d’un long texte. La recherche PostgreSQL utilise `to_tsvector('simple', ...)` et `plainto_tsquery`, sans embeddings, service externe, stemming français ni recherche sémantique. Les tests SQLite emploient une recherche lexicale de repli ; PostgreSQL reste la référence opérationnelle. Huit mots maximum par requête ; les mots d’un caractère sont ignorés.

Une modification ou un archivage ultérieur de la note n’efface pas ses extraits déjà intégrés dans l’historique des missions. Une reprise explicite recopie le contexte original ; elle ne recherche pas une nouvelle version de la note. Les anciennes missions reçoivent uniquement une liste de sources vide : aucun contexte ni contrat n’est attribué rétroactivement.

Sur une mission réussie, **Préparer un rapport** montre le Markdown exact. **Valider et créer ce rapport** crée un document privé ; **Refuser ce rapport** empêche cette création. L’accord porte sur l’identifiant, le compte, l’outil et sa version, la mission, le nom du fichier, l’empreinte du contenu et une expiration à dix minutes. Le serveur vérifie de nouveau le propriétaire, la réussite de la mission et le contenu avant création. Un double accord renvoie le même document, sans seconde création ni second événement d’exécution. Le téléchargement est une pièce jointe `text/plain` avec `nosniff` ; l’application n’interprète ni Markdown ni HTML.

**Supervision du backend** actualise toutes les cinq secondes les mesures disponibles : CPU du processus (100 % = un cœur), RSS, mémoire du cgroup, plafond CPU du conteneur et taille globale de la file. Le relevé est daté et les erreurs signalent d’éventuelles valeurs anciennes. Les valeurs absentes sont indisponibles, jamais remplacées par une estimation. La RAM de Windows et celle du processus Ollama Windows ne sont pas observées. Les mesures de file ne contiennent aucun identifiant ni texte privé.

## Contrats et permissions

- `GET /api/v1/tools/catalog` : registre immuable côté serveur. Un seul outil applicatif : `mission.report`, réservé à l’utilisateur connecté. Tous les profils d’agents ont zéro autorisation d’outil.
- `POST /api/v1/tools/actions` : `tool_key` fermé et `mission_id` UUID ; paramètres supplémentaires refusés. `GET /actions/{id}` est privé. `POST /actions/{id}/approve` ou `/reject` requiert l’empreinte de l’action relue. `GET /artifacts` et `/artifacts/{id}/download` filtrent le propriétaire.
- `GET/POST /api/v1/memory/notes`, `GET/PATCH /notes/{id}`, `POST /notes/{id}/confirm`, `/archive` et `/notes/from-mission`. Les mutations de version requièrent `expected_hash`, les archives un booléen strict. Une modification concurrente du contenu entraîne 409.
- `POST /api/v1/super-agent/missions` accepte seulement une recherche `context_query` bornée, jamais des sources, permissions, outils, chemins ou URL arbitraires. Les sources sont récupérées côté serveur pour le compte authentifié.
- `GET /api/v1/system/resources` exige une session. Toutes les mutations conservent le contrôle CSRF et tous les accès privés restent `no-store`.

Les transactions de mémoire et de rapports utilisent des verrous consultatifs PostgreSQL distincts ; les décisions prennent également un verrou de ligne. L’audit et l’écriture métier sont atomiques. Les événements techniques ne contiennent que des identifiants et états autorisés, aucun titre, prompt, contenu de note, réponse ou document. La simulation de fournisseur est explicitement limitée aux tests automatiques.

## Budgets et limites

100 notes par compte, 500 au total, 120 caractères par titre et 12 000 par contenu. 50 historiques d’actions par compte, 500 au total et 5 accords simultanément en attente par compte. 10 documents et 1 Mo par compte, 100 documents au total ; un rapport est limité à 40 000 caractères et 160 000 octets UTF-8. Les limites sont fixes côté serveur et sérialisées à l’admission. L’archivage conserve les données et consomme encore le quota. Il n’existe pas encore de purge, politique complète de rétention, chiffrement applicatif au repos, mémoire d’équipe, ingestion de fichiers ou recherche vectorielle.

Ce socle d’approbation n’autorise aucun e-mail, paiement, candidature, suppression ou accès au disque. Ajouter un outil doté d’effets externes exigera une nouvelle analyse : portée des permissions, validation exacte, idempotence du fournisseur, crash entre effet et confirmation SQL, rétention et récupération. L’atomicité SQL actuelle ne constitue pas une garantie d’exécution unique d’un service externe.

## Validation reproductible

L’import manuel de documents texte est ajouté par la migration 0012 ; voir [TEXT_DOCUMENTS.md](TEXT_DOCUMENTS.md). La limite historique « sans ingestion de fichiers » ci-dessus décrit la livraison 0011. L’import actuel conserve uniquement du texte UTF-8 normalisé et sa provenance, sans fichier original, PDF ni format bureautique.

`backend/tests/test_private_workbench.py` couvre isolation, CSRF, empreintes, expiration, rejet, idempotence, concurrence PostgreSQL, rollback si l’audit échoue, notes et budgets, contexte privé, mesures et conservation de l’audit pendant la migration. `test_mission_resume.py` vérifie le contexte figé après archivage d’une note. Le test historique de migration compare aussi le schéma obtenu aux modèles et préserve comptes, sessions et espaces sans propriétaire.

```powershell
$env:PYTHONPATH='backend'
# Sans NEXUS_TEST_DATABASE_URL : SQLite. PostgreSQL : instance jetable uniquement.
.\.venv\Scripts\python.exe -m pytest backend/tests -q
node --test frontend/tests/*.test.mjs
npm --prefix frontend run build
```

La recette réelle facultative `backend/tests/manual_ollama_memory.py` exige le PostgreSQL jetable sur `127.0.0.1:55439` et le vrai Ollama local. Elle crée et confirme une note, obtient une réponse citant son repère, approuve puis télécharge le rapport. Aucun secret ni contenu généré n’est imprimé. `output/validation/private_workbench_fixture.py` prépare une recette d’interface séparée, avec un résultat contrôlé explicitement synthétique sur les ports 61881/61882 ; il ne démontre aucune inférence.
