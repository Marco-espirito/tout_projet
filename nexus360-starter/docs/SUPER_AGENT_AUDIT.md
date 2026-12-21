# Audit de reprise Super Agent — 11 décembre 2026

## Atelier JavaScript — 18 décembre 2026

Branche locale `codex/sandbox-locale`, API `0.4.2+ai.lab.1`, migration additive 0015. [Utilisation et limites](decisions/0017-atelier-javascript.md). Changements dans compose.yaml, sandbox/{Dockerfile,runner.py}, backend/app/{lab,lab_model,models,main,audit,transaction_guard,super_agent/worker}.py, migration 0015_lab, tests/{test_api,test_lab,manual_lab}.py, frontend/src/{CodeLab.tsx,SuperAgent.tsx,style.css}, README, ROADMAP, SECURITY et cette documentation. Modifications locales de la recherche conservées.

Suites Docker `python -m pytest -q tests` avant les derniers ajustements du contrat Developer et des validations. SQLite 277 réussites et 13 ignorés, PostgreSQL 16 jetable 289 réussites et un ignoré. Fournisseurs contrôlés. Après ajustements, `python -m pytest -q tests/test_lab.py tests/test_super_agent.py` sur PostgreSQL jetable, 63 réussites. Frontend `node --test tests/*.test.mjs` 92 réussites et `npm run build` réussi. Parcours graphique non testé.

Recette explicite `python -m pytest -q tests/manual_lab.py` sur la base jetable lab_recipe avec socket de test monté en lecture seule et Ollama local accessible via host.docker.internal. Deux réussites avec données fictives. Correction d’une fonction avec Ollama et exécution réelle. Contrôles de boucle infinie, allocation excessive, état entre cas, absence de process, require et fetch, sorties invalides et retour à un calcul normal. Une première réponse libre contenait de la prose, d’où le contrat structuré. Le moteur classe NaN comme erreur générique dans cette recette.

Déploiement local après contrôle des missions et sauvegarde `pg_dump -Fc` hors Git. Catalogue lu avec `pg_restore --list`, sans restauration. `docker compose up -d --no-deps --wait backend frontend`, `alembic current` 0015, connexion IPC réussie, site et disponibilité API 200, prévisualisation anonyme 401. Ressources jetables retirées. Aucun push.

## Web multisite et comparaison factuelle — 18 décembre 2026

Version locale `0.4.2+ai.research.2`, branche codex/web-fact-check, schéma 0014. [Utilisation et limites](decisions/0016-web-verification.md). Changements dans memory/web.py et service.py, super_agent/facts.py, routes.py, worker.py, main.py, Research.tsx et SuperAgent.tsx.

Suites ciblées Docker `python -m pytest -q` sur test_web_facts, test_research, test_super_agent, test_private_workbench, test_memory_passages, test_text_documents et test_api. PostgreSQL jetable 141 réussites. SQLite 137 réussites et quatre ignorés. Les réponses automatiques sont simulées, notamment le désaccord de deux sources. Frontend `node --test tests/*.test.mjs` 92 réussites et `npm run build` réussi.

Recette API manual_web_facts sur une base jetable distincte. Recherche Bing réelle avec huit hôtes et import d’une page hors Wikipédia. Essai séparé avec Ollama et une note fictive, appui pour la valeur attendue et contradiction pour la valeur modifiée. Aucune mesure de fiabilité générale. Interface compilée, parcours graphique non testé. Après relance de la construction backend suite à une erreur d’export Docker, `docker compose up -d --no-deps --wait backend frontend` réussi. Site et API ready 200, recherche anonyme 401. Aucun push.


## Recherche et documents — 17 décembre 2026

Version locale `0.4.2+ai.research.1`, migration 0014. [Périmètre et limites](decisions/0015-recherche-documents.md). Fichiers principaux dans `backend/app/memory/research.py`, modèles et routes mémoire, service de contexte, contrat de mission, main.py, migration 0014, parser/, compose.yaml, frontend/src/Research.tsx, citations.ts, MemoryPanel, SuperAgent et son client. Tests dans test_research.py, manual_research.py, test_api.py et super-agent.test.mjs.

Windows bloquait le chargement natif de ormsgpack. Les suites ont tourné dans Docker Linux avec `python -m pytest -p no:cacheprovider --disable-warnings -q tests`. SQLite 259 réussites et 12 ignorés, PostgreSQL 16 jetable 270 réussites et 1 ignoré. Fournisseurs contrôlés dans les tests automatiques. Après correction de l’import de type des provenances, `node --test tests/*.test.mjs` a réussi les 92 tests. `npm run build` et construction des images Compose réussies.

Recette séparée `python -m pytest tests/manual_research.py` sur base jetable research_recipe, réseau du parseur et image de test avec ReportLab, Pillow, python-docx, python-pptx, openpyxl et odfpy. Les dix formats de recette ont produit le marqueur attendu, y compris les deux pages d’un PDF mixte texte et image. Le premier essai Web et Ollama a dépassé le délai de lecture. La relance ciblée `-k web` a réussi en 40,64 s avec une recherche publique, une page importée et confirmée, une URL conservée et un repère [S1] dans la réponse. Cette vérification API ne couvre pas la navigation graphique ni la justesse factuelle du résumé.

Sauvegarde PostgreSQL ignorée par Git et catalogue vérifié avant `docker compose up -d --no-deps --wait --wait-timeout 90 backend frontend`. Restauration intégrale de cette sauvegarde non exécutée. `alembic current` indique 0014 head, site et API ready 200, recherche anonyme 401. Travail local uniquement.


## Outils proposés et livraison idempotente — 14 décembre 2026

Le registre associe chaque outil à sa commande, aux profils autorisés et à un contrat de proposition. Deux parcours sont installés localement. Le premier prépare le rapport privé. Le second permet une copie dans un volume d’archive indépendant avec une deuxième décision du propriétaire. La livraison approuvée conserve sa clé lors d’une reprise. L’annulation d’une demande de rapport est auditée. L’archive distingue aussi les états annulé et refusé. Implémentation, fichiers et limites du destinataire dans [ADR 0014](decisions/0014-archive-local.md).

La recette `pytest backend/tests/manual_ollama_proposal.py -k archive` utilise le modèle Ollama local et un PostgreSQL jetable. Le test confirme la proposition réelle puis effectue les deux approbations par API et vérifie le reçu du destinataire. Les autres générations des tests automatiques sont synthétiques. Le test de perte d’accusé exécute le processus destinataire, interrompt le retour après écriture et vérifie une seule copie après reprise. Les tests couvrent aussi profil interdit, commande absente ou différente, empreinte incorrecte, accès par un autre compte, expiration, annulation et refus.

Migration additive 0013 appliquée après sauvegarde PostgreSQL au format personnalisé (46 944 octets, catalogue contrôlé, restauration de cette archive non exécutée). API et site locaux accessibles, catalogue anonyme refusé, volume d’archive accessible en écriture au backend. Version API `0.4.2+ai.tools.2`. Commandes de validation : `pytest backend/tests` sur SQLite et PostgreSQL jetable, `node --test tests/*.test.mjs`, `npm run build` et construction des images Compose. Aucun push.


Suites exécutées pendant la livraison : 247 réussites SQLite (12 ignorés), 263 PostgreSQL (1 ignoré), 91 frontend. Après les dernières modifications de l’audit et de l’annulation, suites ciblées archive/audit sur les deux moteurs : 21 réussites et 1 ignoré sur chacun. Compilation TypeScript/Vite finale réussie.

## Proposition de rapport — 14 décembre 2026

En mode simple, le propriétaire peut commencer sa mission par `/rapport`. Le Super Agent peut alors proposer un aperçu privé. Les étapes de collaboration et les autres profils restent textuels. Le centre de supervision présente le document à approuver. Le contrat et les limites de reprise sont décrits dans [ADR 0013](decisions/0013-agent-report-proposal.md).

Changements dans le worker, les propositions et le service de rapports, le formulaire de mission et les tests. Vérifications avec `pytest backend/tests/test_super_agent.py backend/tests/test_private_workbench.py -q` sur PostgreSQL jetable (72 réussites), puis test supplémentaire d’une proposition injectée hors commande (une réussite). Compilation avec `npm run build`. Recette avec `pytest backend/tests/manual_ollama_proposal.py -q` sur PostgreSQL jetable et Ollama local. Les premiers essais ont produit du texte sans aperçu. Le dernier essai avec schéma et réponse courte a produit une proposition en attente. Aucun schéma de base modifié.

## Historique privé paginé — 13 décembre 2026

Livraison locale sur `codex/tools-memory-supervision`, sans commit ni push. Historique filtrable par état, profil, mode et date de création, pages de 25 et accès au détail existant sans nouvelle génération. Le navigateur conserve au plus 500 résumés ; les filtres de dates permettent d'affiner. L'API sélectionne uniquement les métadonnées et 120 caractères de demande, sans réponses, sources ou étapes. Les états sont datés par page, sans instantané global ni actualisation automatique de toute la liste.

Curseurs HMAC liés au propriétaire, aux filtres et au domaine de pagination ; authentification et propriété revérifiées à chaque page. Factorisation commune conservant exactement le format et la clé dérivée des curseurs d'audit historiques, vérifiés par un vecteur indépendant. Réponses tardives ignorées, anciennes données retirées en cas de perte d'accès. Ancien endpoint de missions compatible ; préchargement de résultats intégraux désactivé pour la nouvelle interface. Aucun outil, permission ou accès externe ajouté.

Vérifications exécutées : **238 tests SQLite réussis / 12 ignorés**, **249 PostgreSQL 16 jetable réussis / 1 ignoré**, **91 frontend réussis**, compilation TypeScript/Vite et images Docker réussies. Couverture : ordre stable à dates égales, insertion entre pages, filtres et dates UTC, curseurs altérés et inter-comptes, isolation entre membres d'une organisation, compatibilité audit, confidentialité des résumés et limites du client. Commandes dans [CHANGELOG.md](CHANGELOG.md). Avertissements Alembic/Starlette existants, aucune protection désactivée.

Recette navigateur sur pile jetable avec worker désactivé : 37 missions synthétiques sur deux pages, ancien détail ouvert, neuf échecs Developer puis trois après filtre de date, liste vide en mode Collaboration, focus confirmé sur le détail. Script `output/validation/mission_history_fixture.py`. **Aucune inférence réelle revendiquée pour cette livraison**, aucune fixture ajoutée à la base existante.

Sauvegarde pré-mise à jour `backups/nexus-before-history-20261213-66d6be06.dump`, **42 949 octets**, catalogue contrôlé avec `pg_restore --list`, ignorée par Git. Restauration intégrale de cette archive non exécutée. Aucune mission active avant `docker compose up -d --no-deps --wait --wait-timeout 60 backend frontend`. Contrôles après mise à jour : site et API ready 200, historique anonyme 401, version `0.4.2+ai.history.1`, schéma **0012 head**, aucune migration nouvelle. Volume PostgreSQL et comptes conservés.

Fichiers principaux : `backend/app/{page_cursor.py,audit.py,main.py,super_agent/history.py}`, `frontend/src/{missionHistoryClient.ts,MissionHistory.tsx,SuperAgent.tsx,superAgentClient.ts}` et tests associés. Documentation [MISSION_HISTORY.md](MISSION_HISTORY.md), ADR 0012, README, ROADMAP, AGENTS, sécurité et architecture actualisés.

## Centre de supervision et de validation — 13 décembre 2026

Développement local sur `codex/tools-memory-supervision`, sans commit ni push. Nouveau relevé personnel des missions/rapports/brouillons/documents, daté, actualisé toutes les quinze secondes lorsque l’onglet est visible. Dix missions à suivre, actives avant les échecs, avec navigation vers le panneau Super Agent existant. Liste légère des accords par état, expiration dérivée sans mutation et examen commun avec les missions : détail rechargé, aperçu exact, validation/refus existants et téléchargement privé.

Les résumés SQL/JSON ne contiennent ni prompts, réponses, sources, aperçus de rapports ni empreintes d’accord. Authentification et propriétaire sont vérifiés indépendamment des organisations et rôles partagés. Filtres et limites sont fermés, anciennes requêtes annulées/ignorées au changement de filtre ou de compte. Les écritures restent dans les services d’approbation existants : CSRF, empreinte, expiration, source, idempotence et audit atomique préservés. Ce relevé ne constitue pas un système de notifications persistantes/non lues ; les échecs historiques restent affichés et les lectures multiples ne sont pas un instantané transactionnel global.

API `0.4.2+ai.supervision.1`, **aucune migration**, schéma **0012 head**. Aucun modèle, dépendance, permission d’agent, accès au disque ou notification externe ajouté. Une collision préexistante de clés React entre modules du compte a été découverte à la recette puis corrigée avec des clés distinctes conservant le rattachement au compte. Le dernier contrôle navigateur ne présente plus cet avertissement.

Vérifications exécutées : **223 tests SQLite réussis / 12 ignorés**, **234 PostgreSQL 16 jetable réussis / 1 ignoré**, **80 frontend réussis**, compilation TypeScript/Vite et construction des images Docker réussies. Les tests incluent authentification, isolation entre comptes et membres d’une même organisation, états/bornes, expiration virtuelle sans changement SQL, priorité des missions actives, résumés sans contenu, lectures sans événement d’audit, compteurs après approbation et retrait des anciens relevés combinés en cas de perte d’accès/changement de filtre. Les contrôles de migration et de préservation restent dans les suites complètes. Avertissements Alembic/Starlette existants, aucune protection désactivée.

Recette navigateur sur Vite/API/PostgreSQL jetables : prévisualisation exacte puis validation, passage des compteurs de un accord à valider à un rapport créé, téléchargement réel du Markdown, accord expiré non validable, ouverture de sa mission et préparation/refus d’un nouvel accord dans le composant partagé. Filtre Créés revérifié après correction de la collision React, sans nouvel avertissement de clé. Les missions de `output/validation/supervision_fixture.py` sont explicitement synthétiques et le worker de recette désactivé : **aucune inférence réelle revendiquée pour cette livraison d’interface**.

Sauvegarde pré-mise à jour `backups/nexus-before-supervision-20261213-c96dc2df.dump`, **42 205 octets**, archive contrôlée avec `pg_restore --list` et ignorée par Git. Restauration intégrale de cette nouvelle archive non exécutée. Aucune mission active avant `docker compose up -d --no-deps --wait --wait-timeout 60 backend frontend`. Comptes et volume PostgreSQL conservés ; aucune fixture ajoutée à la base réelle.

Fichiers principaux : `backend/app/supervision.py`, liste d’accords dans `tools/routes.py`, import/version API, `frontend/src/{SupervisionCenter.tsx,AgentWorkspace.tsx,ReportApproval.tsx,MissionReport.tsx,SuperAgent.tsx,main.tsx,usePrivateClient.ts}`, tests de supervision et du client privé. Documentation [SUPERVISION_CENTER.md](SUPERVISION_CENTER.md), ADR 0011, README, ROADMAP, AGENTS, sécurité et architecture actualisés.

## Passages lexicaux localisés — 13 décembre 2026

Développement local sur `codex/tools-memory-supervision`, sans commit ni push. La recherche sélectionne un passage proche des mots demandés, y compris vers la fin d’un document, au lieu de prendre systématiquement le début. Fenêtre déterministe favorisant les mots distincts, fréquence plafonnée puis première position ; extrait littéral de 350 caractères maximum, deux sources au plus. Aperçu et contexte partagent le sélecteur. Positions Unicode, longueur totale et version sont figées dans les nouvelles missions ; les snapshots historiques restent inchangés et les reprises conservent leurs passages d’origine. L’éditeur retire les positions d’aperçu si la version change.

API `0.4.2+ai.passages.1`, **aucune migration nouvelle**, schéma toujours **0012 head**. Aucun modèle, service, outil d’agent, accès au disque ou dépendance supplémentaire. Propriétaire, confirmation, archivage, empreintes, CSRF, quotas et budgets existants conservés. Une sélection lexicale reste une heuristique, pas une recherche sémantique ou une vérification factuelle.

Vérifications exécutées : **218 tests SQLite réussis / 12 ignorés**, **229 PostgreSQL 16 jetable réussis / 1 ignoré**, **78 frontend réussis**, compilation TypeScript/Vite et images Docker réussies. Couverture : correspondance tardive, Unicode et tranche exacte, bruit répétitif, égalités, fallback du titre, taille des passages et du contexte, isolation, snapshots anciens sans positions et reprise après archivage d’une note contenant un passage tardif. Avertissements Alembic/Starlette existants, aucune protection désactivée. Les tests automatiques de fournisseur restent synthétiques.

Recette réelle `manual_ollama_memory.py` cas `late_document` : information au-delà des premiers 350 caractères d’un document importé, passage tardif vérifié, réponse réelle Ollama avec code attendu et citation [S1], rapport approuvé et téléchargement vérifié en **22,84 secondes**. Ni prompt, réponse, source ni identifiant de connexion imprimé. Cela démontre ce cas, pas une fiabilité générale du modèle.

Recette navigateur distincte sur pile jetable : recherche d’un mot de fin de document, aperçu et source de mission affichant caractères 2 478 à 2 827 sur 2 827 ; après édition, note revenue en brouillon et anciennes positions d’aperçu retirées, mission précédente conservant son passage figé. La mission de recette est explicitement synthétique, sans inférence. Script `output/validation/passage_fixture.py`.

Sauvegarde pré-mise à jour `backups/nexus-before-passages-20261213-cd1e4b85.dump`, **41 997 octets**, archive contrôlée avec `pg_restore --list` et ignorée par Git. Restauration intégrale de cette nouvelle archive non exécutée. Aucune mission active avant redémarrage ; `docker compose up -d --no-deps --wait --wait-timeout 60 backend frontend`. Contrôle local : site/API ready 200, OpenAPI à la bonne version, module frontend 200 et recherche anonyme 401. Comptes existants et volume conservés ; aucune fixture ajoutée à la base réelle.

Fichiers principaux : `backend/app/memory/{passages,service,routes}.py`, contrat de sources et version API, `frontend/src/{sourcePassage.ts,superAgentClient.ts,SuperAgent.tsx,MemoryPanel.tsx}`, tests de passages/reprise et recette manuelle. Documentation [MEMORY_PASSAGES.md](MEMORY_PASSAGES.md), ADR 0010, README, ROADMAP, AGENTS et documentation technique actualisés.

## Import privé de documents texte — 13 décembre 2026

Reprise locale sur `codex/tools-memory-supervision`, sans commit ni push. Import manuel .txt/.md UTF-8 dans la mémoire, 48 000 octets/12 000 caractères maximum, double validation navigateur/serveur. Brouillon obligatoire, origine document, nom source et empreinte du texte normalisé ; provenance conservée pendant une édition qui retire la confirmation. Aucun fichier original stocké, chemin serveur ouvert ou outil accordé au modèle. Sources de mission privées et figées avec provenance supplémentaire ; anciens snapshots conservés. Migration additive 0012, API `0.4.2+ai.documents.1`.

Validation exécutée : **205 tests SQLite réussis / 12 ignorés**, **216 PostgreSQL 16 jetable réussis / 1 ignoré**, **75 tests frontend réussis**, compilation TypeScript/Vite et construction des images Docker réussies. Couverture : formats/chemins/binaire/Unicode/budgets, confirmation, édition et contexte, isolation entre comptes, CSRF, migration avec note ancienne confirmée préservée et comparaison du schéma aux modèles. Les réponses automatiques du fournisseur restent contrôlées. Avertissements Alembic/Starlette existants ; aucune protection désactivée.

Un premier cas de test Unicode invalide échouait dans l’encodage du client HTTP : le test envoie désormais du JSON échappé et vérifie réellement le refus serveur. La recette Ollama initiale a révélé une confusion entre nom source et fichier à ouvrir. Le contexte précise maintenant que les extraits figurent déjà dans le message ; cela ne change pas les permissions. Nouvel essai réel réussi : code documentaire attendu, citation [S1], rapport approuvé et téléchargement vérifié en **14,42 secondes**. Les assertions manuelles n’impriment plus le contenu en cas d’échec. La fiabilité générale et les citations restent à vérifier humainement.

Recette navigateur sur Vite/API/PG jetables : fichier UTF-8 synthétique sélectionné via le sélecteur, import en brouillon, provenance affichée et confirmation constatée. Script `output/validation/text_document_fixture.py`. Aucun compte ni document de recette ajouté à la base existante.

Sauvegarde pré-migration `backups/nexus-before-documents-20261213.dump`, **41 449 octets**, archive contrôlée avec `pg_restore --list` et ignorée par Git. Cette nouvelle archive n’a pas fait l’objet d’une restauration intégrale ; l’essai de restauration de la précédente livraison reste documenté ci-dessous. Aucune mission active avant redémarrage. `docker compose up -d --no-deps --wait --wait-timeout 60 backend frontend`, Alembic **0012 head**, comptes existants conservés, aucune note historique attribuée à un document.

Fichiers et commandes sont détaillés dans le changelog et [TEXT_DOCUMENTS.md](TEXT_DOCUMENTS.md), avec ADR 0009. PDF/bureautique/OCR, fragments de longs documents, RAG sémantique, rétention/purge et chiffrement au repos restent à développer. La CI reste locale et non publiée, conformément à la demande de ne rien pousser.

## Mémoire privée, rapports approuvés et mesures — 13 décembre 2026

Branche `codex/tools-memory-supervision`, modifications locales antérieures conservées. API `0.4.2+ai.workbench.1`, migration additive `0011`. Trois modules intégrés sans dépendance supplémentaire : outils applicatifs réservés à l’humain (`mission.report`), notes privées confirmées et mesures du processus/cgroup backend. Les profils Super Agent/Developer/Quality Control restent textuels et sans outil.

Les rapports ont une prévisualisation exacte, une empreinte liée à la version et aux paramètres, une expiration de dix minutes, une approbation/rejet et une création SQL idempotente avec audit atomique. Téléchargement privé en pièce jointe texte, budgets de stockage et revalidation de la source. Les notes commencent en brouillon ; une modification retire leur confirmation. La recherche lexicale utilise uniquement les notes confirmées, actives et du propriétaire. Deux extraits bornés sont figés avec leur provenance dans la mission, puis conservés lors d’une reprise. Les mesures réelles sont datées ; la RAM Windows et Ollama n’est pas revendiquée.

Validation backend : suite complète SQLite **185 réussis / 12 ignorés**, puis test additionnel de reprise avec note archivée **1 réussi**. Suite complète PostgreSQL 16 jetable finale **197 réussis / 1 ignoré**. Les premiers passages avaient révélé un timestamp obligatoire manquant dans la nouvelle fixture SQL du test de migration ; la fixture a été corrigée, puis ce test et les suites ont été relancés. Aucun contrôle de sécurité n’a été retiré. Les avertissements Alembic/Starlette existants subsistent. Les réponses de fournisseur automatiques sont synthétiques et identifiées comme telles.

Validation frontend : **66 tests réussis**, compilation TypeScript/Vite réussie ; contrôle navigateur sur Vite/API/PostgreSQL jetables : sélectionner une mission contrôlée, prévisualiser et approuver son rapport, enregistrer un extrait en brouillon, relire et confirmer sa version. Le moniteur y affiche des mesures réelles du conteneur. Cette recette visuelle est distincte de l’inférence réelle. Le contrôle visuel a conduit à élargir les champs de titre et espacer les commandes.

Essai réel `manual_ollama_memory.py` : vrai Ollama local `qwen2.5:3b`, note confirmée retrouvée, réponse contenant le code de recette et la citation `[S1]`, rapport approuvé et téléchargement identique à sa prévisualisation. Mission et rapport terminés en **25,30 secondes**. Ni prompt, réponse, source, cookie, mot de passe ni secret imprimé. Cet essai ne démontre ni vérification factuelle générale ni recherche sémantique.

Sauvegarde pré-migration `backups/nexus-before-private-workbench-20261213-183bc9fd.dump`, **33 006 octets**, ignorée par Git. Archive contrôlée puis restaurée intégralement avec `pg_restore --exit-on-error --no-owner --no-acl` dans un PostgreSQL jetable sans réseau publié. Révision 0010 et nombres de comptes/espaces/missions/audit identiques à la source ; migration de cette copie vers 0011 avec conservation des nombres. Les droits SQL d’un autre déploiement et un plan de reprise de production ne sont pas validés par cet essai.

Documentation : [PRIVATE_WORKBENCH.md](PRIVATE_WORKBENCH.md), ADR 0008, README, ROADMAP, AGENTS, architecture IA, base et sécurité actualisés. Aucune activation d’outil des agents, recherche Internet, sandbox, mémoire d’équipe, embedding, intégration métier ou automatisation n’est déclarée livrée. Rétention/purge et chiffrement au repos restent à définir. Aucun commit ni push.

Mise à jour locale vérifiée après sauvegarde : `docker compose up -d --no-deps --wait --wait-timeout 60 backend frontend`, Alembic `0011 (head)`, API ready et site 200, OpenAPI à la bonne version, modules frontend servis en 200, accès anonyme notes/catalogue/mesures refusé en 401. Nombres de comptes/espaces/missions/audit préservés, aucune note/action de recette dans la base existante. Fournisseur réel vu depuis le conteneur : `ready`, worker activé, modèle `qwen2.5:3b`. Le volume PostgreSQL existant est conservé.

Une CI est également préparée : `.github/workflows/ci.yml`, Python 3.12/Node 22, PostgreSQL 16 jetable, suites SQLite/PostgreSQL, frontend et build. Droits en lecture, aucun secret projet, actions officielles figées sur SHA vérifiés. YAML et `actionlint` validés localement. Le fichier n’a pas été poussé ; aucune exécution GitHub n’est revendiquée. Voir [CI.md](CI.md).

Vérifications supplémentaires dans les images Linux du projet : **186 tests SQLite réussis / 12 ignorés**, **197 PostgreSQL réussis / 1 ignoré**, **66 frontend réussis** et build réussi. Le premier passage SQLite Linux a détecté une hypothèse temporelle dans un ancien test SSE : le heartbeat commentaire d’un snapshot déjà livré pouvait apparaître avant l’événement de réauthentification. La fixture force désormais ce cas, exige un commentaire exact sans donnée privée puis la perte d’accès/réauthentification et la fermeture du flux. Aucun changement de code SSE ni suppression de contrôle. Suite SQLite complète relancée avec succès ; suite SSE ciblée également vérifiée après cette correction.

La suite SSE ciblée finale donne 13 réussis/1 ignoré sous SQLite et 14 réussis sous PostgreSQL. Conteneurs PostgreSQL de test/restauration, API/frontend de recette et réseau jetable retirés ; le conteneur n8n existant n’a pas été modifié. Contrôle HTTP final : site et API ready accessibles. Les fichiers restent locaux sur la branche dédiée, sans commit ni push.

## Reprise contrôlée — 12 décembre 2026

La reprise d’une collaboration interrompue crée une continuation privée unique en conservant la source. Un préfixe confirmé est validé contre le contrat serveur et réutilisé sans nouvel appel au modèle ; seule une étape non confirmée peut être régénérée. Deux reprises par chaîne, quotas existants, délai par tentative et budget de correction conservé bornent cette récupération. La migration additive 0010 ajoute filiation, profondeur, empreinte du contrat et provenance des étapes copiées. Les historiques sans empreinte restent lisibles et ne sont pas déclarés reprenables rétroactivement.

Vérifications complètes : **167 tests SQLite réussis / 11 ignorés**, **177 PostgreSQL réussis / 1 ignoré**, **59 tests frontend réussis** et compilation TypeScript/Vite réussie. Couverture : points d’interruption du worker, reprise complète sans fournisseur, budget de correction déjà consommé, profondeur, quota, CSRF, propriétaire, contrat modifié, audit atomique, demandes concurrentes et préservation de missions/étapes/espaces sans propriétaire lors de la migration. Les avertissements Alembic existants restent présents. Les réponses de fournisseur automatiques sont contrôlées ; elles sont distinctes de l’essai réel ci-dessous.

Essai réel sur Ollama/qwen2.5:3b et PostgreSQL 16 jetable : interruption contrôlée de la tâche du worker après **deux générations réelles confirmées**, puis reprise réussie avec **deux étapes réutilisées et trois nouveaux appels réels**. La continuation a terminé en **72,39 secondes**, le parcours source + continuation en **117,91 secondes**. La demande répétée a retrouvé la même continuation et les étapes de la source sont restées identiques. Le script `backend/tests/manual_ollama_resume.py` utilise FastAPI TestClient et le vrai fournisseur HTTP local ; il ne constitue pas un parcours navigateur exécutant ces générations.

Recette navigateur distincte sur Vite/API Docker et base jetables : source avec quatre résultats explicitement contrôlés, clic sur Reprendre, continuation 1/2, quatre étapes marquées Réutilisée, résultat et zéro token nouveau, puis retour à la source encore en échec. Aucun appel de modèle n’est revendiqué pour cette recette d’interface ; la récupération entièrement en cache fonctionne même avec Ollama indisponible. L’onglet de recette a été fermé, sans utiliser un compte réel.

Sauvegarde avant application : `backups/nexus-before-mission-resume-20261212-a4c795e8.dump` (32 295 octets), table des matières contrôlée avec `pg_restore --list` et fichier ignoré par Git. Restauration intégrale non exécutée. Aucune mission active avant redémarrage. API ready HTTP 200, version `0.4.2+ai.resume.1`, OpenAPI avec route de reprise, module frontend actualisé et reprise anonyme refusée en 401 ; services Compose sains, `0010 (head)`, dépendances Linux cohérentes selon pip check. Les services de recette ont été arrêtés et leur réseau retiré. Le volume existant et ses données sont conservés ; aucune donnée de recette n’y a été écrite.

Le checkpoint est une reprise par étapes SQL vérifiées, pas un checkpointer natif LangGraph ni une garantie d’unicité physique de l’inférence. Contrats, restrictions historiques, provenance et limites : [MISSION_RESUME.md](MISSION_RESUME.md), décision [0007](decisions/0007-verified-step-recovery.md). Outils, RAG, sandbox et intégrations métier restent à développer. Travail sur `codex/mission-checkpoint-resume`, sans commit ni push, modifications locales précédentes préservées.

## Suivi SSE privé — 12 décembre 2026

Le suivi des missions actives utilise un flux SSE authentifié, avec revalidation d’accès pendant le flux, reprise depuis l’état confirmé, fermeture aux états terminaux et repli explicite sur le polling. Les notifications ne contiennent ni prompts, ni consignes, ni réponses. Aucun changement de schéma ni nouvelle dépendance : la migration reste 0009. Le renouvellement réseau ne reprend pas une inférence interrompue ; les checkpoints restent à développer.

Vérifications complètes : **145 tests SQLite réussis / 10 ignorés**, **154 tests PostgreSQL réussis / 1 ignoré**, **56 tests frontend réussis** et compilation TypeScript/Vite réussie. Après déplacement des lectures SQL hors de la boucle asynchrone et ajout du délai PostgreSQL local de deux secondes par instruction, la suite SSE a été réexécutée : **13 réussis / 1 ignoré sur SQLite**, **14 réussis sur PostgreSQL**. Les avertissements Alembic existants restent présents. La génération OpenAPI a révélé une incompatibilité de signature de réponse, corrigée et couverte par un test ; le type `text/event-stream` est déclaré correctement.

Recette réelle de transport à travers Vite, API Docker et PostgreSQL 16 jetables : premier événement reçu en **0,063 seconde** lors du dernier essai (0,078 seconde au premier), quatre changements contrôlés, reprise par révision et fermeture après révocation confirmés. Le script `output/validation/mission_events_smoke.py` pilote des états SQL contrôlés, sans appeler ni simuler un modèle comme une exécution réelle. La validation Ollama de la collaboration reste celle de la livraison précédente, distincte de ce test de transport.

La recette navigateur, sur la pile jetable et un compte de test, a confirmé « Suivi en direct connecté », passage de la mission en cours et apparition d’une étape sans rechargement. Après révocation de sa famille de sessions, retour à la connexion avec message de session expirée et retrait du contenu privé. Le test n’a utilisé aucun compte réel. L’onglet de recette a été fermé.

Sauvegarde avant déploiement : `backups/nexus-before-mission-events-20261212-f313a3bd.dump` (32 276 octets), archive contrôlée avec `pg_restore --list` et ignorée par Git ; restauration intégrale non exécutée. Aucune mission n’était active juste avant le redémarrage. API version `0.4.2+ai.events.1`, ready HTTP 200, OpenAPI et nouveau module frontend accessibles, GET de flux anonyme refusé en 401 ; services Compose sains et révision 0009 head. Les services de recette jetables sont arrêtés et leur réseau retiré. Le volume existant et ses données sont conservés ; aucune donnée de recette n’y a été écrite.

Les limites par processus, les délais de connexion SQL existants, les transitions regroupées et la reprise par état plutôt que par journal exhaustif sont détaillés dans [MISSION_EVENTS.md](MISSION_EVENTS.md), avec la décision [0006](decisions/0006-private-sse-invalidation.md). Travail local sur `codex/mission-live-events`, sans commit ni push, modifications précédentes conservées.

## Collaboration locale — première livraison de la phase 2 — 12 décembre 2026

Le module dispose désormais d’un mode optionnel de collaboration LangGraph réel, conservant le mode simple et les protections Identity. Trois profils partagent le même modèle, avec un plan JSON strict, une ou deux sous-tâches Developer dépendantes, une relecture Quality Control, une seule correction éventuelle et une synthèse Super Agent. Plan, consignes, résultats, états et dates sont conservés dans les étapes privées. La migration additive 0009 conserve les missions historiques en mode simple.

L’essai manuel sur PostgreSQL 16 jetable et vrai Ollama/qwen2.5:3b a réussi : **137,36 secondes**, cinq étapes réussies (plan, traitement t1, traitement t2, relecture, synthèse), 2 360 tokens d’entrée cumulés et 586 tokens de sortie. Il utilise le vrai worker `run_once`, le vrai fournisseur HTTP local et FastAPI TestClient avec schéma isolé ; il ne constitue pas un parcours navigateur ni un test de worker Docker en arrière-plan. Aucun texte généré ni identifiant de connexion n’est imprimé par cet essai.

Les premiers essais ont révélé un plan invalide, puis un dépassement du délai global de 180 secondes avec les budgets initiaux. La validation est restée stricte. La consigne de plan a été précisée, les budgets sont désormais spécifiques aux étapes (256/128/128/160/160 tokens selon le rôle), et le même modèle reste chargé au plus 30 secondes entre générations, puis est déchargé à la synthèse. Le délai global reste 180 secondes ; une demande plus complexe peut encore échouer ou être refusée par la relecture. Aucune reprise automatique de graphe ou boucle illimitée n’a été ajoutée.

Validation finale du code : **132 tests SQLite réussis / 9 ignorés**, **140 tests PostgreSQL réussis / 1 ignoré**, **38 tests frontend réussis** et compilation TypeScript/Vite réussie. `pip check` réussit sur Windows et dans l’image Linux. Les tests automatiques de fournisseur sont contrôlés, distincts de l’essai réel ci-dessus ; les avertissements Alembic restants ne sont pas présentés comme résolus.

La sauvegarde `backups/nexus-before-orchestration-20261212-ceeb7e7a.dump` (28 447 octets), ignorée par Git, a été contrôlée avec `pg_restore --list` avant déploiement. La restauration intégrale reste non testée. Aucune mission n’était active juste avant le redémarrage. Services sains, API HTTP 200, version `0.4.2+ai.orchestration.1`, migration `0009 (head)` et nouveau module frontend servi. Le PostgreSQL de recette a été arrêté après validation, sans toucher au volume existant.

Le navigateur connecté a confirmé le nouveau panneau, Ollama prêt, la session existante conservée, le mode Collaboration sélectionnable, le profil Super Agent verrouillé et le champ limité à 1 200 caractères. Aucun formulaire de mission n’a été soumis sur la base existante pour la recette ; le parcours complet avec résultats reste validé sur PostgreSQL jetable, pas par ce contrôle navigateur.

Contrats, limites et commandes : [SUPER_AGENT_ORCHESTRATION.md](SUPER_AGENT_ORCHESTRATION.md), décision [0005](decisions/0005-bounded-text-orchestration.md). SSE et reprise à un checkpoint restent à développer. La collaboration reste textuelle, sans accès aux fichiers, Internet, shell ou actions externes. Le code est conservé sur `codex/super-agent-orchestration`, sans commit ni push, en préservant les travaux locaux précédents.

## Validation finale — 12 décembre 2026

Le socle de la première phase est implémenté : fournisseur local, trois profils textuels, missions privées, file SQL bornée, verrou d'inférence, annulation coopérative et interface. Résultats réels : 103 tests SQLite réussis / 8 ignorés, 110 tests PostgreSQL réussis / 1 ignoré (test SQLite uniquement), 33 tests frontend réussis et compilation Vite réussie. Des avertissements de dépréciation restent présents.

Un essai complet sur une API et un PostgreSQL jetables a créé une mission authentifiée, traitée par le vrai worker et le vrai modèle qwen2.5:3b. Résultat : succeeded, NEXUS_MISSION_OK, 202 tokens d'entrée et 7 de sortie, en 16,34 secondes. Aucun fournisseur simulé n'a servi à cet essai. Les premiers essais ont signalé Ollama indisponible avant son démarrage ; le service est ensuite devenu accessible. Ce parcours a été vérifié par API ; aucune recette visuelle complète du nouveau panneau n'est revendiquée.

Une sauvegarde avant mise à jour est conservée dans `backups/nexus-before-super-agent-20261212-041312.dump`. Son archive a été contrôlée avec pg_restore --list ; la restauration intégrale reste à tester. Les conteneurs de recette ont été arrêtés et leur réseau supprimé. La base réelle n'a reçu aucune donnée de recette.

Commandes de validation : pytest complet dans backend ; `node --test tests/*.test.mjs` et `npm run build` dans frontend ; runner Linux PostgreSQL isolé ; `docker compose build backend frontend`. Le script de recette manuelle est `output/validation/super_agent_smoke.py`, réservé à l'API jetable sur le port 61881. Aucun commit ni push effectué.

## État réel constaté

Le dépôt existant est un monolithe modulaire React 19/TypeScript/Vite/CSS, FastAPI/SQLAlchemy/Alembic et PostgreSQL 16. Il fournit comptes, sessions, rotation des refresh, contrôle du rejeu, quotas SQL, espaces privés, organisations, invitations et RBAC. La typographie Inter est intégrée localement.

Les journaux d'audit v0.4.2 sont présents dans le code : migration 0006, événements à métadonnées bornées, identifiant de corrélation serveur, lecture personnelle et par organisation, filtres et pagination signée. Des gardes SQL empêchent les modifications ordinaires. La validation précédente avait été interrompue par une limite de l'approbation automatique ; elle ne constituait pas une livraison PostgreSQL complète.

Validation relancée au début de cette reprise, avant le module IA : 56 tests backend SQLite réussis, 7 tests spécifiques PostgreSQL ignorés ; 20 tests frontend réussis ; compilation TypeScript/Vite réussie. Les avertissements restants concernent Starlette/httpx et Alembic. Les validations PostgreSQL, migration réelle et navigateur de la nouvelle livraison seront rapportées séparément.

Au début de cet audit, aucun fournisseur IA, mission, worker, registre d'agents, LangGraph, mémoire vectorielle, RAG, sandbox, SSE ou approbation d'outil n'existe dans le code. Les six cartes d'écosystème sont des fonctionnalités à venir.

## Git et dette technique

Tous les développements locaux depuis Identity v0.2 restent non commités. Les branches locales pointent sur `0ee1b1f`, tandis que main pointe sur `0b94525`. La lecture distante a confirmé seulement main et feature/nexus-identity à ces mêmes commits. Ne pas confondre présence des fichiers locaux et publication sur GitHub.

La reprise se poursuit sur `codex/super-agent-foundation`, en préservant les modifications. Aucun push n'est autorisé sur main.

Les dépendances Python et images de base ne sont pas verrouillées ; le frontend possède un lockfile. Aucune CI n'est présente. Des routes existantes sont compactes et mêlent encore opérations métier et HTTP. Le nouveau module IA sera séparé, sans imposer une refonte générale. Les détails d'organisation présentent un risque de réponse tardive lors du changement de sélection ; les nouveaux composants devront utiliser annulation et contrôle de génération des requêtes.

## Ressources et services observés

- RAM physique : 16 835 264 512 octets, environ 15,7 Gio ; 12 processeurs logiques.
- Graphique : Intel Iris Xe ; la mémoire déclarée par Windows n'est pas une garantie de GPU dédié ou de prise en charge Ollama.
- Mémoire libre au premier relevé : environ 1,66 Gio. Cette mesure est instantanée, pas un budget garanti.
- Docker Desktop : 12 CPU logiques et limite mémoire visible d'environ 7,6 Gio. Cette limite n'est pas une mesure de RAM libre sur l'hôte.
- Ollama installé et API locale accessible ; modèles déjà présents : qwen2.5:3b (environ 1,9 Go sur disque) et deepseek-r1:latest (environ 5,2 Go). Aucun modèle chargé au relevé ollama ps.
- Un conteneur n8n existant consomme environ 540 Mio ; il n'est pas modifié par cette mission.
- Les conteneurs NEXUS sont arrêtés au début de la reprise ; le volume PostgreSQL existe et doit être conservé.

Décision : utiliser Qwen 2.5 3B déjà installé, une seule inférence, contexte et génération bornés et déchargement du modèle après traitement. La taille sur disque ne suffit pas à prédire la consommation RAM ni la latence. Les performances devront être mesurées sur un appel réel ; aucun téléchargement ni achat n'est nécessaire pour ce premier essai.

## Architecture cible progressive

Conserver Identity, audit et PostgreSQL. Ajouter un module `super_agent` pour fournisseur, registre, schémas, routes, missions et worker. Un profil d'agent est une configuration logique, pas une copie de modèle. Trois profils textuels partagent le même modèle ; aucun n'a d'outil externe.

Une file SQL bornée évite Redis pour cette étape. Un verrou PostgreSQL conservé pendant l'inférence assure un seul calcul dans l'application, même si plusieurs workers sont démarrés. Les missions sont privées par propriétaire. Le worker emploie ses propres sessions SQLAlchemy et traite interruptions, délais et annulations sans laisser croire qu'un résultat a été produit.

L'URL Ollama et le modèle sont configurés côté serveur. Les requêtes refusent les fournisseurs arbitraires, les redirections et les modèles distants/cloud. Le navigateur n'accède pas directement à Ollama et ne reçoit aucune clé. HTTP local entre conteneur et Ollama hôte via host.docker.internal, sans exposer publiquement le daemon.

L'interface initiale montre un diagnostic réel, la demande, le profil textuel, la file, l'historique et le résultat. Un polling borné remplace temporairement SSE. LangGraph sera ajouté avec une véritable délégation et un graphe utile en phase 2. Tailwind, pgvector, Qdrant, Redis et nouveaux services n'apportent pas de capacité nécessaire à cette première mission.

## Sécurité et limites à conserver visibles

Les prompts et résultats sont privés et restent des données non fiables. Aucun shell, fichier utilisateur, navigateur, e-mail, paiement ou candidature ne peut être déclenché. Les profils ne peuvent modifier leurs permissions. Avant d'ajouter un outil, il faudra un contrôle serveur indépendant du modèle et une approbation humaine pour les effets sensibles.

Les lacunes existantes restent ouvertes : e-mails non vérifiés, récupération/MFA et RLS absents, quotas réseau agrégés derrière Vite, rétention et restauration intégrale non validées. Le propriétaire SQL peut désactiver les gardes d'audit : elles ne constituent pas une preuve d'inviolabilité face à un administrateur de base.

L'annulation doit être qualifiée de coopérative : fermer une requête ou ignorer sa réponse n'est pas une preuve d'arrêt immédiat du calcul dans Ollama. Les futures métriques devront distinguer hôte Windows, conteneurs et modèle chargé.

## Priorités

P0 : terminer la validation audit/PostgreSQL, diagnostic Ollama, première mission réelle, isolation, file et limites, interface et documentation. P1 : orchestration LangGraph et outils sous supervision. P2 : mémoire/RAG et intégrations. P3 : fiabilité, sécurité de production et commercialisation. Le suivi détaillé est dans `ROADMAP.md`.

Sources techniques consultées : [API Ollama](https://docs.ollama.com/api/introduction), [génération et limites](https://docs.ollama.com/api/generate), [FAQ locale](https://docs.ollama.com/faq), [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview). Les valeurs de matériel et les résultats de tests proviennent des vérifications locales ci-dessus.
