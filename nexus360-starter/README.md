# NEXUS 360 — Super Agent local et collaboration

Dans **Super Agent → Atelier JavaScript**, essayez la fonction de démonstration ou ouvrez une copie locale d’un fichier JS. Modifiez le code, préparez les tests JSON, puis cliquez sur **Examiner avant exécution**. Relisez le code et les cas avant d’autoriser le test. Le service Docker `sandbox` doit être lancé. [Guide, limites et confidentialité](docs/decisions/0017-atelier-javascript.md).

Dans Mémoire privée, choisir **Web multisite · Bing**, importer les pages puis confirmer les fragments utiles. Dans Super Agent en mode simple, choisir **Vérifier une affirmation** et préciser les mots-clés des fragments à comparer. [Guide et limites](docs/decisions/0016-web-verification.md).


Dans **Mémoire privée**, recherchez des articles Wikipédia FR/EN ou extrayez le texte de documents locaux. Confirmez les fragments utiles puis saisissez leurs mots-clés dans la mission. [Formats et contrôle des citations](docs/decisions/0015-recherche-documents.md).


En mode simple, le Super Agent peut proposer la création d’un rapport avec `/rapport` ou son archivage local avec `/archive`. Les aperçus et les décisions sont disponibles dans la supervision. [Guide des outils et des accords](docs/decisions/0014-archive-local.md).


Plateforme locale React/TypeScript/Vite + FastAPI/SQLAlchemy/PostgreSQL 16, avec Identity, organisations, audit et un module de missions textuelles utilisant Ollama. Le plan du projet est dans [ROADMAP.md](ROADMAP.md), l'état de reprise dans [l'audit Super Agent](docs/SUPER_AGENT_AUDIT.md).

## Démarrage (Windows PowerShell)
1. Démarrer Docker Desktop (moteur Linux) et Ollama sur Windows. Vérifier `ollama list`. Le modèle initial est `qwen2.5:3b` ; le télécharger une seule fois avec `ollama pull qwen2.5:3b` s'il est absent. Aucun téléchargement n'est déclenché par le site.
2. Ouvrir PowerShell dans ce dossier.
3. Exécuter :

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
# Configurer POSTGRES_PASSWORD et un NEXUS_JWT_SECRET aléatoire d'au moins 32 caractères.
# Conserver les valeurs du .env existant ; ne jamais publier ses secrets.
# Les valeurs par défaut Compose relient le backend à Ollama sur Windows.
docker compose config --quiet
docker compose up --build -d
docker compose ps
```

- Interface : http://localhost:5173
- Documentation API : http://localhost:8000/docs
- Santé DB : http://localhost:8000/api/v1/health/ready

Se connecter puis ouvrir le panneau **Super Agent**. Son diagnostic vérifie Ollama et le modèle local. Choisir un profil textuel, saisir une demande courte et lancer une mission. Son état et son résultat sont conservés dans l'historique privé du compte. Une panne Ollama n'empêche pas l'utilisation des espaces et organisations.

Configuration facultative côté serveur : `NEXUS_OLLAMA_URL` (par défaut `http://host.docker.internal:11434` dans Docker), `NEXUS_OLLAMA_MODEL` (`qwen2.5:3b`) et `NEXUS_AI_WORKER_ENABLED` (`true` dans Compose). Pour exécuter FastAPI directement sur Windows, utiliser l'URL `http://127.0.0.1:11434` et activer explicitement le worker. Le diagnostic et les missions exigent une session authentifiée.

Les profils Super Agent, Developer et Quality Control partagent **un seul modèle et une seule requête d'inférence NEXUS à la fois**. La file accepte au maximum cinq missions actives/en attente par compte, vingt au total. Contexte 2 048 tokens, génération 384 tokens et délai total 180 secondes. Les limites Docker backend/frontend ne limitent pas la mémoire du processus Ollama Windows.

Le mode **Collaboration** exécute un graphe LangGraph réel : plan validé, une ou deux sous-tâches Developer, relecture Quality Control, une seule correction éventuelle et synthèse. Choisir ce mode dans le panneau Super Agent ; la demande est limitée à 1 200 caractères, la mission à sept générations et 180 secondes au total. Les étapes privées sont consultables pendant et après l’exécution. Voir [le fonctionnement et les limites](docs/SUPER_AGENT_ORCHESTRATION.md).

Le suivi d’une mission active utilise un flux privé avec reconnexion et un repli périodique explicite si le flux est indisponible. Les étapes changent sans rechargement de page ; une perte d’accès coupe le suivi. La reconnexion récupère l’état courant, sans reprendre à lui seul le calcul interrompu ; cette reprise exige l’action explicite décrite ci-dessous. Voir [le suivi en direct](docs/MISSION_EVENTS.md).

Pour une nouvelle collaboration interrompue avec des étapes terminées et un contrat compatible, **Reprendre depuis les étapes terminées** crée une continuation privée et réutilise ces résultats. L’historique d’origine est conservé, les étapes réutilisées sont marquées et deux reprises au maximum sont autorisées. Les anciens enregistrements sans contrat vérifiable restent lisibles ; ils ne sont pas attribués rétroactivement à ce mécanisme. Voir [la reprise et ses limites](docs/MISSION_RESUME.md).

Le panneau **Mémoire privée** conserve vos notes et extraits de réponses en brouillon. Relisez puis confirmez une version pour la rendre disponible au champ facultatif de recherche mémoire d’une mission. Deux extraits privés au maximum sont figés avec leurs repères et leur provenance ; la recherche utilise les mots, sans embeddings. Une modification retire la confirmation. Sur une mission réussie, **Préparer un rapport** montre le Markdown exact, puis une validation explicite permet sa création et son téléchargement. La **Supervision du backend** mesure le processus et son cgroup, sans prétendre mesurer la RAM Windows ou Ollama. Voir [les contrats, budgets et limites](docs/PRIVATE_WORKBENCH.md).

Ces profils produisent du texte et restent sans outil. Les rapports sont des actions de l’utilisateur dans l’application. L’accès au dépôt, l’exécution de code, la recherche Internet, le RAG sémantique et l’envoi de messages ne sont pas disponibles. Une réponse du modèle n’est pas une preuve d’action ou de vérification effectuée. L’annulation est coopérative ; elle ne garantit pas l’arrêt instantané du calcul dans Ollama.

Les migrations s'exécutent au démarrage du backend. Les données PostgreSQL sont conservées dans un volume Docker. Arrêt : `docker compose down` (sans `-v` pour conserver les données). Diagnostic : `docker compose logs --tail=100 backend frontend db`.

L’import manuel de fichiers **.txt/.md UTF-8** est disponible dans la mémoire privée. Le texte entre en brouillon, avec son nom source et son empreinte ; confirmez la version relue pour l’utiliser comme contexte. Limites : 48 000 octets, 12 000 caractères et deux extraits bornés par mission. PDF et formats bureautiques restent à développer. Voir [les documents texte privés](docs/TEXT_DOCUMENTS.md).

La recherche mémoire sélectionne maintenant des **passages proches des mots recherchés**, avec leur position exacte, même en fin de document. Les nouvelles missions figent ces passages ; les historiques restent inchangés. Voir [le fonctionnement et ses limites](docs/MEMORY_PASSAGES.md).

Le panneau **Mon centre de supervision** rassemble vos missions à suivre, brouillons et rapports. Les accords sont filtrables par état, puis consultables avant validation/refus ; les documents créés y sont téléchargeables et leur mission d’origine reste accessible. Les relevés sont privés et datés, actualisés toutes les quinze secondes lorsque l’onglet est visible. Voir [le centre et ses limites](docs/SUPERVISION_CENTER.md). Il n’envoie pas de notifications et ne marque pas les événements comme lus.

L’**Historique privé des missions** propose maintenant des filtres d’état, profil, mode et dates, avec chargement par pages et ouverture des anciennes exécutions. La liste ne précharge plus les réponses complètes. Voir [le parcours, les limites et la confidentialité](docs/MISSION_HISTORY.md).

## Mot de passe oublié — accès local

Depuis un terminal interactif ouvert dans le dossier du projet :

```powershell
docker compose exec backend python -m app.reset_password
```

Saisir l’adresse du compte, puis deux fois le nouveau mot de passe (12 à 128 caractères). La saisie du mot de passe est masquée ; ne pas le placer dans une commande, un fichier ou la conversation. Répéter pour chaque compte à récupérer, puis utiliser **Se connecter** sur le site. Les données restent associées au compte existant.

Cette commande est réservée à l’opérateur ayant déjà accès local à Docker et à la base. Elle révoque toutes les sessions du compte et écrit un événement d’audit sans adresse ni mot de passe. Ce n’est pas une récupération publique par e-mail. Voir [la procédure et ses limites](docs/PASSWORD_RECOVERY.md).

## Tests backend
Dans `backend`, avec Python et un environnement virtuel activé :

```sh
pip install -r requirements-dev.txt
python -m pytest -q
```

Les tests utilisent SQLite et ne nécessitent pas PostgreSQL. Ils ne remplacent pas un test d'intégration PostgreSQL.

## Git
Le dépôt est déjà initialisé. Utiliser une branche dédiée et vérifier les fichiers avant ajout ; ne pas pousser directement sur main. `.env` et les sauvegardes sont ignorés.

## État vérifié et suite

Le socle comprend authentification, espaces privés, organisations, invitations, RBAC, quotas et détection du rejeu des refresh. Le journal d'audit v0.4.2 a été repris et validé avant l'intégration IA. La première phase Super Agent ajoute diagnostics locaux, profils textuels, missions privées, file SQL bornée et worker partagé. Voir [l'architecture IA](docs/SUPER_AGENT_ARCHITECTURE.md), [l'architecture existante](docs/ARCHITECTURE.md), [la base](docs/DATABASE.md), [la sécurité](docs/SECURITY.md) et [les résultats de reprise](docs/SUPER_AGENT_AUDIT.md).

Les tests SQLite activent les clés étrangères et désactivent le worker réel. Les tests de fournisseur utilisent explicitement des réponses contrôlées ; ils ne sont pas présentés comme une inférence réelle. Pour PostgreSQL, définir `NEXUS_TEST_DATABASE_URL` vers une instance jetable avant pytest : chaque test crée puis supprime son propre schéma `nexus_test_<uuid>`. Ne jamais utiliser la base existante. Les tests propres à PostgreSQL sont ignorés sous SQLite et inversement. Si Windows bloque le pilote psycopg, exécuter ces tests sous Docker Linux sans désactiver les protections Windows.

Dans `frontend` : `npm ci --no-audit --no-fund`, `node --test tests/*.test.mjs`, puis `npm run build`. Les tests réutilisent le compilateur TypeScript existant sans nouvelle dépendance. Le Dockerfile utilise également npm ci et le fichier de verrouillage.

Une [CI GitHub Actions](docs/CI.md) est préparée dans `.github/workflows/ci.yml` : suites SQLite/PostgreSQL jetable, tests frontend et compilation. Les actions sont figées sur des SHA complets et le jeton limité en lecture. Elle ne s’exécutera sur GitHub qu’après publication du fichier avec le code ; aucun succès distant n’est revendiqué.

**Développement local uniquement.** E-mails vérifiés, récupération publique, MFA, équipes, rétention, chiffrement au repos des données sensibles et validation de production restent à compléter. Une restauration complète de la sauvegarde pré-migration 0011 a été testée dans un conteneur PostgreSQL sans réseau publié ; cela ne constitue pas un plan de reprise de production. Les autres clients Ollama peuvent consommer des ressources en dehors du verrou NEXUS. Les divisions affichées restent des emplacements réservés. Aucun fournisseur payant obligatoire n’a été ajouté.
