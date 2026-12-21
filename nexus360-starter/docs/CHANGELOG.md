# Changelog

## Historique privé paginé des missions — 2026-12-13

- Nouvel endpoint `GET /super-agent/history` : filtres fermés d’état/profil/mode, dates UTC, pages de 1 à 50, ordre création/UUID décroissant, curseurs signés liés au compte/filtres. Résumés limités à 120 caractères de demande, sans sélection des réponses/sources/étapes. Session et propriétaire vérifiés à chaque page, même entre membres d’une organisation.
- Signature factorisée dans `backend/app/page_cursor.py` avec domaine propre aux missions. Ancien format, clé dérivée et comportements des curseurs d’audit préservés et vérifiés par un vecteur indépendant. Audit et ancien endpoint de missions restent compatibles.
- `MissionHistory` et son contrôleur : filtres appliqués explicitement, chargement de 25 lignes par page, limite navigateur 500, dates pour affiner, déduplication, abandon des réponses tardives, retrait à la perte d’accès, arrêt sur curseur invalide/incohérent. Détail et focus sur sélection, sans génération automatique. Les états de liste restent datés par page ; suivi direct du détail inchangé.
- `SuperAgent` réutilise le détail existant et recharge le parcours après les actions pertinentes. La nouvelle interface désactive le préchargement historique de résultats intégraux du contrôleur, sans modifier son comportement par défaut pour les anciens consommateurs.
- Fichiers : `backend/app/{page_cursor.py,audit.py,main.py,super_agent/history.py}`, `frontend/src/{missionHistoryClient.ts,MissionHistory.tsx,SuperAgent.tsx,superAgentClient.ts}`, tests de pagination/audit/client et recette `output/validation/mission_history_fixture.py`. API `0.4.2+ai.history.1`, migration toujours 0012.
- Commandes : `PYTHONPATH=backend python -m pytest backend/tests -q` (238 réussis/12 ignorés SQLite), même suite sur PostgreSQL 16 jetable via `NEXUS_TEST_DATABASE_URL` (249/1), `node --test tests/*.test.mjs` (91 réussis), `npm run build`, `docker compose build backend frontend`. Couverture : égalités de dates, insertion entre pages, filtres/dates, curseurs altérés/changement de compte/domaine, compatibilité audit, confidentialité, pertes d’accès, limites mémoire et préchargement léger.
- Recette navigateur jetable : 37 missions synthétiques sur deux pages, ancien détail ouvert, neuf échecs Developer puis trois après filtre de date, résultat vide pour Collaboration et focus sur le détail. Aucun calcul réel revendiqué ; aucune fixture sur la base existante. Aucune dépendance ni permission nouvelle, aucun commit ni push.
- Documentation `MISSION_HISTORY.md`, ADR 0012, README, ROADMAP, AGENTS, sécurité et architecture actualisés.

## Centre de supervision et de validation — 2026-12-13

- Nouveau `backend/app/supervision.py` : relevé personnel typé, compteurs de missions/rapports/brouillons/documents, dix missions à suivre avec priorité aux actives. Nouvelle liste légère `GET /tools/actions` : filtres fermés, limites et expiration dérivée sans mutation. Aucun contenu ni empreinte d’accord sélectionné dans les résumés SQL.
- `SupervisionCenter` et `AgentWorkspace` : relevé daté, actualisation visible 15 secondes, filtres, navigation vers la mission existante. `ReportApproval` partagé avec `MissionReport` : détail rechargé, aperçu exact, validation/refus, expiration et téléchargement. Protections et services serveur d’approbation conservés.
- Les clients privés peuvent être liés au filtre pour annuler et ignorer ses anciennes requêtes. Les composants restent liés au compte. Collision préexistante de clés React entre modules du compte corrigée par des clés distinctes ; vérification navigateur finale sans nouvel avertissement de clé.
- API `0.4.2+ai.supervision.1`, migration toujours 0012, aucune nouvelle dépendance, permission d’agent ou capacité de modèle. Ce centre est un relevé calculé ; notifications persistantes/acquittables et rappels restent à développer.
- Commandes : `PYTHONPATH=backend python -m pytest backend/tests -q` (223 réussis/12 ignorés SQLite), même suite avec `NEXUS_TEST_DATABASE_URL` vers PostgreSQL 16 jetable (234/1), `node --test tests/*.test.mjs` (80 réussis), `npm run build`, `docker compose build backend frontend`. Couverture : isolation y compris organisation commune, filtres/bornes, expiration, compteurs après approbation, résumés sans contenu, lectures sans audit/écriture et réponses privées tardives.
- Recette navigateur jetable via `output/validation/supervision_fixture.py` : relevé, prévisualisation puis validation, compteurs actualisés, téléchargement réel du Markdown, accord expiré non validable, ouverture de sa mission et préparation/refus d’un nouvel accord. Missions explicitement synthétiques et worker désactivé ; aucune inférence réelle revendiquée pour cette livraison d’interface.
- Documentation `SUPERVISION_CENTER.md`, ADR 0011, README, ROADMAP, AGENTS, sécurité et architecture actualisés. Aucun commit ni push.

## Passages lexicaux avec positions — 2026-12-13

- Sélecteur partagé aperçu/contexte : passage de 350 caractères maximum proche des mots recherchés, priorité aux mots distincts, fréquence bornée et position déterministe. Aucun embeddings, nouveau modèle ou outil d’agent.
- Métadonnées de position Unicode et version figées dans le JSON privé existant des sources. Historiques sans positions lisibles sans attribution ; reprise conservant ses extraits après modification/archivage. Positions d’aperçu retirées à l’édition d’une note, recalcul par recherche explicite.
- Fichiers : `backend/app/memory/{passages,service,routes}.py`, `backend/app/super_agent/routes.py`, version API, `frontend/src/{sourcePassage.ts,SuperAgent.tsx,superAgentClient.ts,MemoryPanel.tsx}`, tests backend/frontend, reprise et recette réelle mémoire étendus. API `0.4.2+ai.passages.1`, migration toujours 0012.
- Commandes : `PYTHONPATH=backend python -m pytest backend/tests -q` (SQLite : 218 réussis/12 ignorés), même suite avec `NEXUS_TEST_DATABASE_URL` vers PostgreSQL 16 jetable (229/1), `node --test tests/*.test.mjs` (78 réussis), `npm run build`, `docker compose build backend frontend`.
- Essai réel du cas `late_document` : code retrouvé hors du début du document, citation [S1], rapport et téléchargement vérifiés en 22,84 s. Recette navigateur séparée à mission synthétique : aperçu/source localisés et conservation après édition.
- Site mis à jour après sauvegarde ; API/site 200, lecture anonyme 401, comptes et données conservés. Détails et limites dans `MEMORY_PASSAGES.md`, l’audit et ADR 0010. Aucun commit ni push.

## Import privé de documents texte — 2026-12-13

- Import humain .txt/.md UTF-8 borné à 48 000 octets et 12 000 caractères : contrôle navigateur avant lecture, Unicode strict, validation serveur, refus des chemins/extensions/binaire et paramètres supplémentaires. Création d’un brouillon privé réutilisant quotas, confirmation et audit atomique.
- Migration additive 0012 : origine document, nom source et empreinte du texte normalisé, contrainte de provenance. Notes et confirmations anciennes préservées, comparaison du schéma aux modèles. API `0.4.2+ai.documents.1`. Aucun original stocké ni outil accordé au modèle.
- Interface de sélection/import, provenance consultable, confirmation requise, sources visibles dans les missions ; lecture interrompue au changement de compte. Les notes éditées conservent leur origine en retirant leur confirmation. Création/édition refusent également les caractères binaires et Unicode invalides.
- Fichiers : `backend/app/memory/{documents,models,routes,service}.py`, migration 0012, contrat de source/API, `frontend/src/{textDocument.ts,MemoryPanel.tsx,SuperAgent.tsx,superAgentClient.ts}`, tests de documents backend/frontend et recette manuelle mémoire paramétrée. Documentation `TEXT_DOCUMENTS.md`, ADR 0009, README, ROADMAP, AGENTS, sécurité, architecture et base actualisés.
- Tests exécutés : suite SQLite 205 réussis/12 ignorés ; PostgreSQL 16 jetable 216 réussis/1 ignoré ; frontend 75 réussis et compilation TypeScript/Vite réussie ; images Docker construites. Un premier test d’Unicode invalide échouait dans l’encodage du client HTTP : corrigé pour envoyer du JSON échappé et vérifier effectivement le serveur.
- Recette réelle avec Ollama : le premier essai a montré une confusion entre nom de document et accès au disque. Présentation clarifiée pour indiquer que les extraits figurent déjà dans la demande ; nouvel essai réussi avec code attendu, citation [S1], rapport approuvé et téléchargement vérifié en 14,42 s. Cela ne garantit pas la fiabilité générale du modèle. La recette n’imprime plus une réponse sur échec d’assertion.
- Recette navigateur séparée sur pile jetable : sélection d’un vrai fichier synthétique, import en brouillon, provenance et confirmation constatées. Pas de données de recette sur la base existante. Aucune dépendance nouvelle, aucun commit ni push. PDF, bureautique, indexation par fragments et RAG sémantique restent à développer.

## Mémoire privée, rapports relus et supervision — 2026-12-13

- CI préparée dans `.github/workflows/ci.yml` : suites SQLite/PostgreSQL jetable, frontend et build ; actions officielles figées sur SHA, jeton en lecture, aucun secret projet ni déploiement. YAML et `actionlint` validés, exécution GitHub non réalisée faute de publication. Procédure et limites dans `CI.md`.
- Vérification Linux des commandes : 186 tests SQLite/12 ignorés, 197 PostgreSQL/1 ignoré, 66 frontend et build réussis. Une hypothèse temporelle du test SSE d’expiration a été remplacée par une vérification déterministe du heartbeat sans donnée privée, puis de la réauthentification et de la fermeture. Le code SSE reste inchangé ; détails dans l’audit.

- Module `backend/app/tools/` : registre humain fermé, accord sur paramètres exacts/version/expiration, rejet, génération privée SQL et téléchargement Markdown borné. Aucun outil accordé aux profils IA. Décision unique sous verrou PostgreSQL, audit atomique, contrôles CSRF et propriétaire conservés.
- Module `backend/app/memory/` : notes privées en brouillon, confirmation d’empreinte, édition retirant la confirmation, archivage/restauration, import d’extrait de mission. Recherche lexicale bornée de deux notes confirmées avec provenance figée ; contexte inchangé lors d’une reprise.
- Module `backend/app/monitoring.py` : CPU/RSS processus, mémoire/plafonds cgroup et file globale, relevé daté et valeurs absentes explicites. Aucune estimation de RAM Windows/Ollama.
- Migration `0011_private_tools_memory.py`, modèles et actions d’audit, contrat de mission typé, admission de contexte et copie lors des continuations. API `0.4.2+ai.workbench.1`. Migrations historiques conservées, données existantes et gardes d’audit vérifiées.
- Interface `MissionReport`, `MemoryPanel`, `ResourceMonitor`, contrôleur privé annulant les réponses tardives ; formulaire mémoire des missions, sources visibles, libellés d’audit et styles adaptés. Fichiers principaux : `frontend/src/{privateClient.ts,usePrivateClient.ts,MissionReport.tsx,MemoryPanel.tsx,ResourceMonitor.tsx,SuperAgent.tsx,superAgentClient.ts,main.tsx,style.css,audit.ts}`.
- Tests : `test_private_workbench.py`, test de reprise contextualisée, `manual_ollama_memory.py`, tests `private-client.test.mjs` et contrat frontend. Suite SQLite 185 réussis/12 ignorés puis test additionnel 1 réussi ; suite finale PostgreSQL jetable 197 réussis/1 ignoré ; 66 tests frontend et compilation réussis. Une fixture de migration sans date obligatoire a été corrigée après les premiers passages, sans modification des protections.
- Recette Ollama réelle : source confirmée et citation `[S1]`, mission réussie et rapport téléchargé vérifié en 25,30 s. Recette navigateur séparée à résultat contrôlé, décrite dans `output/validation/private_workbench_fixture.py`.
- `docker compose build backend frontend`, `pip check` Linux sans conflit, contrôle d’archive puis restauration complète de la sauvegarde pré-0011 dans un PostgreSQL sans réseau publié, migration de cette copie avec préservation des nombres de comptes/espaces/missions/audit. Détails et limites dans `SUPER_AGENT_AUDIT.md` et `PRIVATE_WORKBENCH.md`.
- Documentation et ADR 0008 actualisés. Aucun service payant ni dépendance nouvelle, aucun commit ni push. Les outils externes, sandbox, RAG sémantique et purge ne sont pas livrés.
- Site local mis à jour après sauvegarde : Alembic 0011 head, API/site 200, nouveaux endpoints anonymes 401 et modules frontend 200 ; Ollama ready/worker activé. Comptes et données existantes conservés, aucune fixture injectée dans la base réelle.

## Reprise explicite depuis les étapes vérifiées — 2026-12-12

- Route propriétaire/CSRF `POST /missions/{id}/resume` : continuation privée unique par source, réponse 201 ou 200 si déjà créée, admission sous verrou avec quotas et audit atomique. Aucune permission, modèle, consigne ou donnée de checkpoint ne peut être fournie par le client.
- Préfixe de résultats confirmés revalidé par le graphe fixe, copie privée avec provenance et contrat serveur ; pas de nouveau modèle appelé pour les étapes réutilisées. Deux reprises maximum, une seule correction qualité conservée, aucun redémarrage automatique. La source et ses étapes restent inchangées.
- Empreinte de workflow/profils/schémas/budgets pour les nouvelles collaborations. Les missions historiques sans empreinte restent consultables et les anciennes files exécutables, sans attribution rétroactive de compatibilité. Migration additive 0010 sans recréation de la table parent SQLite, préservation des étapes et espaces sans propriétaire vérifiée.
- Interface : bouton de reprise, badge de profondeur, étapes Réutilisée, lien vers l’origine, compteurs concernant seulement les nouveaux appels, chargement immédiat du détail et suivi SSE conservé. Protection contre double-clic et réponse tardive après démontage.
- Fichiers principaux : `backend/app/super_agent/{checkpoint,service,worker,models,routes}.py`, migration `0010_mission_resume.py`, version de `backend/app/main.py`, `frontend/src/{SuperAgent.tsx,superAgentClient.ts}`, tests de reprise/backend/frontend et recette manuelle réelle. Documentation `MISSION_RESUME.md`, ADR 0007, AGENTS, README, ROADMAP, architecture, base, sécurité et audit actualisés.
- Commandes exécutées : `PYTHONPATH=backend python -m pytest backend/tests -q` sans URL PG de test (167 réussis, 11 ignorés SQLite), même suite avec PostgreSQL 16 jetable via `NEXUS_TEST_DATABASE_URL` (177 réussis, 1 ignoré), `npm run build`, `node --test tests/*.test.mjs` (59 réussis). Les premières vérifications ont conduit à conserver des identifiants de provenance opaques plutôt qu’une recréation SQLite de la table parent. Les interruptions de test annulent réellement la tâche du worker.
- Essai réel `pytest backend/tests/manual_ollama_resume.py -q -s` : deux générations Ollama confirmées avant interruption contrôlée, deux étapes réutilisées et trois appels réels nouveaux ; continuation réussie en 72,39 s, parcours total 117,91 s. Source préservée et demande répétée idempotente. Aucun prompt, contenu généré ou identifiant de connexion imprimé.
- Recette navigateur jetable via `output/validation/mission_resume_browser_fixture.py` : quatre étapes contrôlées, continuation 1/2 réussie sans fournisseur, étapes Réutilisée et retour à la source en échec. Cette recette d’interface est distincte de l’inférence réelle et ne la simule pas comme opérationnelle.
- Déploiement : sauvegarde `backups/nexus-before-mission-resume-20261212-a4c795e8.dump` (32 295 octets), archive contrôlée avec `pg_restore --list` mais restauration intégrale non testée ; `docker compose build backend frontend`, `docker compose up -d --no-deps --wait --wait-timeout 60 backend frontend`, `alembic current` = 0010 head. API ready 200 et version `0.4.2+ai.resume.1`, OpenAPI et nouveau formulaire vérifiés, reprise anonyme 401, pip check Linux réussi. Aucune mission active avant redémarrage ; aucune donnée de recette ajoutée à la base existante. Services jetables et réseau de recette retirés, sauvegarde ignorée par Git.
- Aucun checkpointer natif, reprise token par token, outil externe, RAG ou intégration métier ajouté. Une génération non confirmée peut être redemandée. Aucun commit ni push.

## Suivi privé SSE et repli — 2026-12-12

- Route `/missions/{id}/events` : vérification propriétaire avant réponse et revalidation de session/expiration/révocation pendant le flux. Métadonnées uniquement, révision SHA-256, reprise par état courant, heartbeat, rotation de connexion et fermeture terminale. Pas de journal exhaustif de transitions ni de streaming de tokens.
- Limites serveur : deux flux par compte, huit par processus, aucune connexion SQL retenue entre lectures. Lectures déportées dans un thread, timeout local PostgreSQL de deux secondes par instruction, retour générique sans détails SQL en cas de panne. Libération des places même sur échec ASGI.
- Client : réponse Fetch authentifiée partagée avec les protections Identity existantes, parsing UTF-8/CRLF borné, Last-Event-ID sans token en URL, déduplication, reconnexion bornée et arrêt à la perte d’accès/démontage/changement de sélection. Repli périodique explicite avec espacement des erreurs et Retry-After. Une mission n’est jamais relancée par son mécanisme de suivi.
- Correction de la génération OpenAPI liée au type de réponse personnalisé, testée ; version API `0.4.2+ai.events.1`. Aucun changement de schéma, migration toujours 0009, aucune dépendance nouvelle.
- Fichiers principaux : `backend/app/super_agent/events.py`, `routes.py`, `backend/app/main.py`, `frontend/src/{api.ts,missionEvents.ts,superAgentClient.ts,SuperAgent.tsx}`, `backend/tests/test_mission_events.py`, tests frontend API/mission/events, recettes `output/validation/mission_events_smoke.py` et `mission_events_browser_fixture.py`. AGENTS, README, ROADMAP, architecture, sécurité et audit actualisés ; documentation `MISSION_EVENTS.md` et ADR 0006.
- Commandes exécutées : `PYTHONPATH=backend python -m pytest backend/tests -q` sans URL PG de test (145 réussis, 10 ignorés SQLite), même suite sur PostgreSQL 16 jetable via `NEXUS_TEST_DATABASE_URL` (154 réussis, 1 ignoré). Après dernière optimisation des lectures, `pytest backend/tests/test_mission_events.py -q` : 13 réussis / 1 ignoré SQLite et 14 réussis PG. `npm run build`, `node --test tests/*.test.mjs` : compilation réussie et 56 tests frontend réussis.
- Recette HTTP réelle via Vite/API/PG jetables : premier événement 0,063 s lors du dernier essai, quatre changements contrôlés, reprise et révocation confirmées. Recette navigateur jetable : suivi connecté, étape apparue sans rechargement, retrait des données privées après révocation. Les états du worker sont des fixtures SQL, aucun appel Ollama n’est revendiqué pour cette livraison de transport.
- Déploiement : sauvegarde `backups/nexus-before-mission-events-20261212-f313a3bd.dump` (32 276 octets), `pg_restore --list` contrôlé, restauration intégrale non exécutée ; `docker compose build backend frontend`, `docker compose up -d --no-deps --wait --wait-timeout 60 backend frontend`, `alembic current` = 0009 head. API ready 200, OpenAPI valide, nouveau module frontend 200 et flux anonyme 401. Services sains ; aucune mission active avant redémarrage et aucune donnée de recette ajoutée à la base existante. Recette Docker arrêtée, réseau retiré, sauvegarde ignorée par Git.
- Reprise à un checkpoint, outils, RAG et intégrations métier restent à développer. Aucun commit ni push.

## Collaboration textuelle LangGraph — 2026-12-12

- Mode optionnel Collaboration : plan JSON strict, une ou deux sous-tâches Developer avec dépendances, relecture Quality Control, une seule correction et synthèse Super Agent. Mode simple existant conservé.
- Graphe serveur fixe, profils et outils non modifiables par le modèle, sept générations maximum, budgets de sortie par étape, contexte borné et délai global de 180 secondes. Une seule inférence NEXUS, modèle conservé au plus 30 secondes entre générations puis déchargement demandé à la synthèse. Traces LangSmith explicitement désactivées.
- Migration additive 0009 : les missions historiques restent en mode simple ; consignes, résultats, états et dates des étapes privées sont persistés. Plans invalides, refus qualité, dépassement de budget, annulations et étapes abandonnées produisent un état explicite.
- Interface : sélecteur de mode, limite de demande adaptée, étapes consultables, polling et protection contre les réponses tardives/pertes d’accès. Une relecture par modèle n’est pas présentée comme une preuve de vérité ou de test exécuté.
- Fichiers principaux : `backend/app/super_agent/{orchestration,worker,provider,models,routes,service,registry}.py`, migration `0009_mission_orchestration.py`, `backend/requirements.txt`, version dans `backend/app/main.py`, `frontend/src/{SuperAgent.tsx,superAgentClient.ts,main.tsx,style.css}`, tests et documents associés. ADR 0005, README, ROADMAP, architecture, sécurité et audit actualisés.
- Commandes exécutées : `PYTHONPATH=backend python -m pytest backend/tests -q` (132 réussis, 9 ignorés sur SQLite), même suite sur PostgreSQL 16 jetable via `NEXUS_TEST_DATABASE_URL` (140 réussis, 1 ignoré), `npm run build`, `node --test tests/*.test.mjs` (38 réussis), `python -m pip check` sur Windows et dans le backend Linux. Les suites finales sont passées après interruption de deux exécutions concurrentes pour isoler la mesure réelle de ressources ; ces exécutions interrompues ne sont pas comptées comme validations.
- Essai réel distinct : `pytest backend/tests/manual_ollama_orchestration.py -q -s` sur schéma PostgreSQL jetable et vrai Ollama/qwen2.5:3b. Cinq étapes réussies, 137,36 secondes, 2 360 tokens d’entrée cumulés / 586 de sortie. Premiers essais : plan invalide puis délai dépassé ; validation maintenue et budgets ajustés. Le test utilise FastAPI TestClient et le vrai `run_once`, sans simuler le fournisseur, sans parcours complet dans un navigateur.
- Déploiement local : sauvegarde `backups/nexus-before-orchestration-20261212-ceeb7e7a.dump`, archive contrôlée avec `pg_restore --list` mais restauration intégrale non exécutée ; `docker compose build backend frontend`, `docker compose up -d --no-deps --wait --wait-timeout 60 backend frontend`, `alembic current` = 0009 head. API HTTP 200 et version `0.4.2+ai.orchestration.1` vérifiées. Base de recette jetable arrêtée. Aucune donnée de recette créée dans la base existante.
- Navigateur : session utilisateur existante préservée, Ollama prêt, mode Collaboration sélectionné, profil imposé et champ de 1 200 caractères vérifiés. Aucune mission soumise sur le compte réel pour la recette. Reprise à un checkpoint, SSE, outils, RAG et intégrations métier restent à développer. Aucun commit ni push.

## Récupération locale des mots de passe — 2026-12-12

- Ajout de `backend/app/reset_password.py`, commande opérateur interactive avec saisie masquée et confirmation, sans route HTTP ni mot de passe en argument. Aucun mot de passe de compte existant n’a été changé par la livraison.
- Hash Argon2id, révocation de toutes les sessions du seul compte ciblé et événement sans secret dans une transaction. `backend/app/auth.py` verrouille le compte pendant la vérification/connexion pour sérialiser la récupération concurrente.
- Migration additive `0008_local_password_recovery.py`, action autorisée dans `audit_models.py`, libellé dans `frontend/src/audit.ts`. Historique de migrations intact ; données utilisateurs inchangées à la migration.
- Tests : `PYTHONPATH=backend python -m pytest backend/tests -q` sans URL PostgreSQL de test : 113 réussis, 9 ignorés (SQLite) ; même suite avec `NEXUS_TEST_DATABASE_URL` pointant sur PostgreSQL 16 jetable : 120 réussis, 1 ignoré avant ajout du dernier test CLI ; suite récupération finale PostgreSQL : 10 réussis. Ces tests vérifient isolation des comptes, sessions et refresh invalidés, ancien mot de passe refusé, données conservées, rollback sur échec d’audit, saisie non interactive/mauvaise confirmation et course connexion/récupération. Aucun fournisseur IA réel appelé pour cette modification.
- `npm run build`, `node --test tests/*.test.mjs` : compilation réussie et 33 tests frontend réussis. Images reconstruites ; `docker compose up -d --no-deps --wait --wait-timeout 60 backend frontend`, puis `alembic current` : 0008 head, services sains.
- Sauvegarde avant application : `backups/nexus-before-password-recovery-20261212-50624227.dump` (28 120 octets), table des matières vérifiée avec `pg_restore --list` ; restauration intégrale non exécutée. Sauvegarde ignorée par Git. PostgreSQL de recette jetable arrêté après vérifications ; aucune donnée de recette dans la base existante.
- Procédure : `docs/PASSWORD_RECOVERY.md`, README, SECURITY, DATABASE et décision 0004. Récupération publique par e-mail toujours absente.

## Inscription — retour utilisateur — 2026-12-12

- Diagnostic local en transaction PostgreSQL en lecture seule : l’adresse signalée correspond déjà à un compte. Aucun compte modifié, aucun identifiant sensible enregistré dans ce document.
- `frontend/src/main.tsx` : message de refus d’inscription proposant la connexion, erreurs placées dans le panneau et associées au formulaire pour l’accessibilité ; précision des erreurs de validation. Le changement de mode conserve l’adresse et vide le mot de passe. Réponses serveur et protections inchangées.
- `backend/tests/test_api.py` : régression vérifiant qu’une inscription en double avec un autre mot de passe ne connecte pas le demandeur et préserve les identifiants existants.
- Vérifications exécutées : `python -m pytest backend/tests/test_api.py -q` avec `PYTHONPATH=backend` et sans `NEXUS_TEST_DATABASE_URL` (SQLite en mémoire : 18 réussis, 2 réservés à PostgreSQL ignorés) ; `npm run build` ; `node --test tests/*.test.mjs` (33 réussis). Aucun nouveau test PostgreSQL ni parcours navigateur authentifié pour cette modification d’interface.
- Mise à jour locale : `docker compose build frontend`, `docker compose up -d --no-deps frontend`. Page HTTP 200 et formulaire corrigé confirmé dans le module servi. Aucun changement de schéma ni écriture de recette dans la base existante.

## Super Agent — socle local — 2026-12-12

- Module IA local Ollama, profils textuels partagés, missions privées persistantes, file bornée et un seul flux d'inférence NEXUS via verrou PostgreSQL.
- Annulation coopérative, budgets, gestion des erreurs et reprise des missions interrompues ; aucun outil externe ni autonomie simulée.
- Migration additive 0007 et conservation des protections d'audit. Validation complète du journal v0.4.2 reprise.
- Interface de mission, diagnostic, historique et résultat ; correction d'une collision de noms TypeScript sous Windows.
- 103 tests SQLite réussis, 110 PostgreSQL et 33 frontend ; compilation réussie. Mission réelle isolée réussie en 16,34 secondes.
- Audit, architecture cible, AGENTS, README, ROADMAP et ADR 0003 actualisés. LangGraph, outils, RAG et intégrations restent planifiés.

## Identity v0.4.1 — 2026-11-25

- Historique SHA-256 des refresh consommés, famille verrouillée par ID, grâce de dix secondes sans réémission de cookies puis révocation sur rejeu. Logout avec token historique ; expiration absolue conservée.
- Quotas PostgreSQL/SQLite partagés pour inscription, connexion et refresh, HMAC des identifiants, nettoyage borné en transaction séparée, 429/Retry-After et refus 503 si stockage indisponible. Uvicorn ignore les proxy headers.
- Client frontend partagé, coordination Web Locks, reprise bornée des conflits, messages 429 et état de renouvellement explicite au démarrage.
- Migrations additives 0004/0005, sessions v0.3 préservées et vérifiées fonctionnellement après migration.
- Résultats : 35 tests SQLite réussis, 6 réservés à PostgreSQL ; 41 tests PostgreSQL réussis ; 12 tests frontend réussis ; compilation et images Docker réussies. Parcours navigateur inscription/connexion, rechargement authentifié et déconnexion validé sur une pile jetable.
- Sauvegarde locale `backups/nexus-before-v041-20261125-122747.dump` contrôlée avant application réelle des migrations vers 0005. Site local mis à jour ; API ready et version 0.4.1 vérifiées. Aucune donnée de recette ajoutée à la base existante.

## Redémarrage local — 2026-11-25

- Volume existant `nexus360-starter_nexus_db` conservé ; révision initiale déjà `0003`, puis confirmée `0003 (head)` après démarrage.
- Sauvegarde PostgreSQL créée avant lancement du backend : `backups/nexus-before-start-20261125-120450.dump`. Archive contrôlée avec `pg_restore --list` sans afficher son contenu ; restauration complète non testée.
- Images backend/frontend reconstruites ; trois services Compose démarrés. API ready, page frontend et fichier Inter répondent en HTTP 200.
- Interface vérifiée sur http://localhost:5173 : API/base connectées, face Inter chargée et utilisée par les titres. Aucun compte ni donnée de recette créé dans la base existante.
- Commandes principales : `docker compose start db`, `docker compose build backend frontend`, `docker compose up -d --wait --wait-timeout 60 backend frontend`, `docker compose exec -T backend alembic current`.

## Typographie — 2026-11-25

- Application du choix Inter aux titres, textes et formulaires : police variable officielle 4.1 désormais incluse dans le frontend, au lieu de dépendre de son installation sur le poste.
- Chargement local par Vite avec `font-display: swap`, graisses 100 à 900 et licence SIL OFL conservée avec la police ; aucune dépendance npm ajoutée.
- Vérification : `npm run build` réussie, fichier WOFF2 servi en HTTP 200, face Inter déclarée 100–900 et chargement vérifié dans le navigateur sur la compilation. Titres, marque, textes, champs et boutons héritent d'Inter. Le contrôle visuel a été effectué sur le frontend seul, sans backend.

## Audit v0.3 — 2026-11-25

- Confirmation de la v0.3 locale non commitée et des branches distantes.
- Suppression des valeurs soumises dans les erreurs de validation et ajout de no-store sur l'API.
- Clés étrangères SQLite activées ; mode de tests PostgreSQL isolé.
- Tests des migrations, préservation des données, cohérence modèles/schéma, expiration, permissions et deux courses transactionnelles.
- Sauvegardes exclues de Git, lockfile frontend et npm ci dans Docker.
- README actualisé, AGENTS et mémoire technique créés.

Le sous-sprint sécurité v0.4.1 est réalisé ; Audit Logs, Teams et récupération restent planifiés dans ROADMAP.md.
