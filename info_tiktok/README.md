# GeoFlash AI

Plateforme de veille et de production éditoriale : RSS/Atom → stockage → déduplication → embeddings et regroupement → analyse sourcée → script → voix → montage vertical → validation humaine → publication officielle → métriques disponibles.

Le backend, le dashboard React et les adaptateurs sont implémentés. Les services externes restent conditionnés aux clés, comptes et autorisations réels. Aucun mock n’est activé en production. Le détail de chaque point du cahier des charges figure dans [docs/requirements.md](docs/requirements.md).

Le test local Docker a réussi ; accès, identifiants et vérifications sont décrits dans [docs/docker-local-test.md](docs/docker-local-test.md).

## Installation et lancement

Prérequis : Docker Desktop en mode Linux, Docker Compose v2. Depuis le dossier du projet :

Si un aperçu de développement occupe déjà les ports 5173 et 8000, arrêter ses serveurs avant de lancer Compose. L'aperçu QA de cette livraison utilise une base SQLite séparée, des articles RSS réels et un compte de test ; il ne remplace pas PostgreSQL, Redis ou les intégrations externes de production.

```powershell
python scripts/configure.py
docker compose up --build -d
docker compose exec backend python -m app.cli create-admin admin@example.com
docker compose exec backend python -m app.cli import-sources sources.example.json --organization-id 1
docker compose exec backend python -m app.cli collect
```

`configure.py` crée `.env` à partir de l’exemple et génère JWT_SECRET et ENCRYPTION_KEY sans les afficher ni écraser les valeurs existantes. Python est seulement nécessaire pour ce script ; alternativement copier `.env.example` et renseigner ces deux secrets. La création de l’administrateur demande un mot de passe d’au moins 12 caractères sans l’afficher. Adapter l’identifiant d’organisation à celui affiché par la commande. Chaque appel de `create-admin` crée une nouvelle organisation ; le premier récupère les anciennes données sans propriétaire.

- Dashboard : <http://localhost:5173>
- Documentation API : <http://localhost:8000/docs>
- Disponibilité PostgreSQL : <http://localhost:8000/health/ready>

Les migrations s’exécutent avant les services applicatifs. Les ports sont liés à localhost. PostgreSQL et Redis n’exposent pas de port sur l’hôte. Le frontend utilise Nginx pour transmettre les requêtes `/api` et WebSocket.

Les services sont : frontend, backend, postgres, redis, worker, scheduler, migrate. Les médias sont dans un volume partagé par le backend et le worker. FFmpeg et les polices sont inclus dans l’image backend.

## Configuration

`.env` est ignoré par Git ; ne jamais le publier. Les clés n’apparaissent pas dans l’interface ni les logs applicatifs.

| Variable | Fonction |
| --- | --- |
| DATABASE_URL | URL SQLAlchemy PostgreSQL avec le pilote `postgresql+psycopg` |
| POSTGRES_DB / POSTGRES_USER / POSTGRES_PASSWORD | Initialisation de PostgreSQL, cohérente avec DATABASE_URL |
| REDIS_URL | Broker, verrous, limites de requêtes en production, notifications WebSocket |
| JWT_SECRET | Secret aléatoire d’au moins 32 caractères |
| ENCRYPTION_KEY | Clé Fernet, stable, pour chiffrer les credentials des chaînes |
| OPENAI_API_KEY | Embeddings et JSON structuré ; aussi voix si TTS_API_KEY est vide |
| AI_PROVIDER | `openai` ou `gemini` ; sélection du fournisseur pour analyse, scripts et clustering |
| GEMINI_API_KEY | Clé Google AI Studio, transmise uniquement côté serveur dans un header |
| GEMINI_TTS_MODEL / GEMINI_TTS_VOICE | Voix Google AI Studio : `gemini-3.8-flash-lite-tts` / `Kore`, WAV validé puis converti en MP3 via FFmpeg |
| GEMINI_MODEL / GEMINI_EMBEDDING_MODEL | `gemini-3.5-flash` / `gemini-embedding-001` ; configurables |
| AI_MODEL / EMBEDDING_MODEL | Modèles configurables ; defaults dans `.env.example` |
| AUTO_ANALYZE | `true` pour analyser automatiquement les nouveaux événements collectés |
| AUTO_GENERATE_VIDEO / AUTO_VIDEO_MIN_IMPORTANCE | Préparer une vidéo des événements vérifiés dépassant le seuil ; toujours sans approbation automatique |
| AUTO_VISUALS | Rechercher des images Commons sous licence lors du rendu si aucun asset n’est disponible |
| PUBLIC_MEDIA_URL | Base publique HTTPS de l’API, terminant par `/api`, pour servir à Instagram le fichier approuvé avec un lien signé expirant |
| COLLECTION_INTERVAL_SECONDS | 300 par défaut ; 60 minimum |
| HTTP_TIMEOUT_SECONDS / HTTP_RETRIES | Timeout et tentatives sur opérations sûres |
| TTS_PROVIDER | `openai`, `elevenlabs` ou `gemini` |
| TTS_API_KEY / TTS_MODEL / TTS_VOICE | Fournisseur et voix ; ElevenLabs exige aussi ELEVENLABS_VOICE_ID |
| TIKTOK_CLIENT_ID / TIKTOK_CLIENT_SECRET | Client key et secret de l’application TikTok |
| TIKTOK_REDIRECT_URI | Callback HTTPS enregistré dans TikTok ; `/api/auth/tiktok/callback` |
| ALLOWED_MEDIA_HOSTS | Tableau JSON de domaines autorisés pour les téléchargements manuels |
| MEDIA_STORAGE_PATH | `/app/storage` dans Docker |
| FFMPEG_PATH / FFPROBE_PATH | Binaries dans Docker ; chemins configurables hors Docker |
| APP_ENV | `production` exige Redis pour les limites ; développement utilise une limite locale par processus |
| CORS_ORIGINS | Tableau JSON d’origines exactes ; vide lorsque frontend et API partagent le proxy |

Après modification, recréer les services avec `docker compose up -d`. Modifier les variables d’initialisation PostgreSQL ne change pas les identifiants d’un volume existant. Changer ENCRYPTION_KEY rend illisibles les tokens déjà stockés ; sauvegarder cette clé avec la base.

Google AI Studio est configuré localement dans le `.env` ignoré. Le 30 septembre 2026, une génération JSON validée par Pydantic et un embedding de 3072 dimensions ont réussi avec l’API réelle. Gemini 2.5 Flash est refusé par Google pour ce compte ; Gemini 3.8 Flash a renvoyé une erreur 503 ; le modèle configuré Gemini 3.5 Flash a réussi. Ces tests techniques ne valident pas une actualité. Le TTS Gemini a également été testé : voix française réelle et rendu vidéo complet réussis. Le fournisseur de voix reste configurable séparément.

Hors Docker, les paramètres lisent le `.env` racine puis celui du répertoire courant, avec priorité aux variables d’environnement. Depuis `backend`, `python -m scripts.verify_gemini` relance deux petits appels réels et peut consommer du quota. Les embeddings portent une identité de fournisseur distincte pour éviter de comparer les espaces vectoriels OpenAI et Gemini.

## Parcours éditorial

1. Importer les sources ou les ajouter dans Sources. Leur fiabilité reste non évaluée (`null`) tant qu’un administrateur ne l’a pas renseignée. Configurer le groupe d’indépendance lorsque plusieurs médias reprennent une même agence.
2. Lancer la collecte. Beat collecte ensuite toutes les cinq minutes. Les dates manquantes restent inconnues et les articles sont nettoyés. L’URL par source et le hash sont protégés par des contraintes SQL.
3. Analyser un événement, ou activer AUTO_ANALYZE. Les embeddings sont comparés par cosinus dans une fenêtre de 48 heures, à un seuil configurable. Les regroupements respectent les organisations. Un événement fusionné garde un lien vers sa cible.
4. Consulter faits corroborés, déclarations officielles, accusations, estimations, opinions, contestations et inconnues. Les références sont validées et une corroboration exige deux groupes indépendants. Un sujet sensible exige davantage de sources. Les scores sont des indices heuristiques, pas des probabilités calibrées ni une garantie de vérité.
5. Générer un script FR/EN de 30, 60 ou 90 secondes. Trois hooks sont conservés. Les chiffres absents des extraits sont rejetés. L’éditeur crée une nouvelle version et préserve les scripts des vidéos existantes.
6. Générer la vidéo. La voix réelle vient du TTS configuré. Sans clé, le job échoue explicitement. Les cartes éditoriales, sous-titres SRT, fondus, logo textuel, miniature, format 1080 × 1920, 30 FPS, H.264 et AAC sont produits par Pillow et FFmpeg.
7. Vérifier la vidéo entière, le script, les sources et les droits. Approuver conserve l’utilisateur, l’heure et le hash de la vidéo et de ses métadonnées. La publication vérifie à nouveau ce hash. Aucune tâche ne donne automatiquement cette approbation.
8. Sélectionner une chaîne connectée et une visibilité, puis publier. Un résultat incertain doit être réconcilié par synchronisation avant toute nouvelle tentative. Aucun retry automatique ne peut créer un doublon de publication.

Les prompts sont versionnés dans `backend/app/ai/prompts/` et surchargeables depuis Paramètres. Les textes des articles sont traités comme des données non fiables. La revue humaine reste indispensable : les vérifications de structure et de provenance ne démontrent pas logiquement chaque affirmation.

### Sources et collecte

Les exemples BBC, France 24 et RFI ont été testés en lecture réelle. L’import est transactionnel et idempotent par nom et organisation. Une source absente du fichier reste en base. Désactiver avec `active: false`. Sources configurables : RSS/Atom, API JSON avec mapping, HTML avec sélecteurs et Playwright optionnel. Un RSS disponible est toujours prioritaire.

`adapter_config` pour API : `items_path`, `fields`, `api_key_env`. Les credentials sont lus depuis une variable serveur préfixée `GEOFLASH_SOURCE_`, jamais stockés dans ce JSON. Pour HTML : `scraping_authorized: true`, `item_selector`, `title_selector`, `link_selector`. `browser: true` sélectionne Playwright, qui exige l’installation séparée du paquet et de Chromium. L’opérateur doit vérifier les conditions d’accès et robots du site. Aucune intégration Reuters/AP/AFP n’utilise de faux accès : ajouter le contrat API légal et sa configuration lorsqu’ils sont disponibles.

### Visuels et cartes

La recherche de visuels utilise Wikimedia Commons et conserve les métadonnées de licence et d’attribution. Elle ne récupère que les images possédant une licence reconnue. Les téléchargements manuels exigent un domaine whitelisted, HTTPS, une licence et une attribution. Les redirections et adresses privées sont refusées. Les cartes utilisent les frontières Natural Earth du domaine public :

```powershell
docker compose exec backend python -m scripts.download_maps
```

Les cartes montrent des pays et des frontières indicatives à échelle mondiale ; elles ne prétendent pas représenter un front militaire ou une frontière locale précise. Les archives vidéo autorisées sont recadrées au format vertical, bouclées si nécessaire et montées avec une surcouche éditoriale indiquant « illustration / archives ». Les images et cartes utilisent des fondus. Le plan des scènes règle leur durée, ajustée à la durée réelle de la voix. Musique facultative : asset `audio` sous licence, mixé à faible volume avec la voix. Les assets utilisés ajoutent leurs crédits à la description avant validation. Les sous-titres ont un timing estimé à partir du script et de la durée audio ; l’alignement mot à mot est une amélioration future.

### Publication et analytics

TikTok : connexion OAuth avec state à usage unique, tokens chiffrés, refresh avant expiration, récupération Creator Info, choix explicite de visibilité, Direct Post FILE_UPLOAD et interrogation du statut. L’adaptateur transfère les petits fichiers en un bloc et les plus gros en chunks séquentiels, avec regroupement des octets restants selon le protocole officiel. Les métriques publiques disponibles sont vues, likes, commentaires et partages ; durée de visionnage et complétion restent `null` si elles ne sont pas accessibles.

Une application TikTok autorisée, le scope video.publish, l’autorisation du compte et un callback HTTPS sont nécessaires. Les clients non audités ont des restrictions de visibilité imposées par TikTok. Aucun audit ou permission n’est simulé.

YouTube : adaptateur d’upload resumable officiel avec token OAuth configuré. Instagram : container Reels puis publication après traitement à la synchronisation. PUBLIC_MEDIA_URL fournit un lien HTTPS signé, expirant après une heure, vers le fichier approuvé ; son empreinte est contrôlée avant chaque lecture. X : upload v2 initialize/append/finalize, attente bornée du traitement puis création du post. Les connexions OAuth de ces trois plateformes ne sont pas automatisées ; fournir des tokens valides depuis Paramètres ou `PUT /api/channels/{id}/credentials` par un administrateur. Les versions/API, contrats et permissions de chaque plateforme doivent être vérifiés lors de leur activation.

Analytics compare les hooks, durées, catégories et heures (Europe/Paris) à partir des métriques reçues. Les médianes sont masquées sous trois observations. Ce sont des résultats descriptifs, sans promesse causale ni optimisation de l’actualité.

## API et sécurité

Toutes les routes de données exigent un JWT. `POST /api/auth/login` et le callback OAuth sont les exceptions ; `/health` reste public. Les utilisateurs sont isolés par organisation. Les administrateurs gèrent les sources, les paramètres, les utilisateurs et les credentials. Les editors peuvent analyser, préparer et valider leurs contenus.

```text
POST /api/auth/login
GET  /api/auth/me
GET  /api/news
GET  /api/events
GET  /api/events/{id}
POST /api/events/{id}/analyze
POST /api/events/{id}/generate-script
POST /api/events/{id}/generate-video
GET  /api/events/{id}/scripts
PATCH /api/scripts/{id}
POST /api/events/{id}/visuals
POST /api/events/{id}/map
GET/POST /api/events/{id}/assets
GET  /api/videos
GET  /api/videos/{id}
GET  /api/videos/{id}/file
POST /api/videos/{id}/approve
POST /api/videos/{id}/reject
POST /api/videos/{id}/publish
GET  /api/videos/{id}/analytics
GET  /api/publications
POST /api/publications/{id}/sync
POST /api/publications/{id}/analytics
GET/POST /api/sources
PATCH /api/sources/{id}
GET/PUT /api/settings
GET/POST /api/channels
PUT /api/channels/{id}/credentials
GET/POST /api/users
GET /api/subscription
GET /api/notifications
```

Les anciennes routes `/news`, `/events`, `/sources` restent des aliases authentifiés. Un ticket WebSocket à usage unique, valable 30 secondes, évite de placer le JWT dans une URL. Redis relaye les notifications des workers. Un polling HTTP prend le relais si la connexion temps réel échoue.

Rate limiting : limite générale configurable et dix tentatives de login par minute/IP. Argon2 pour les mots de passe, JWT signé avec expiration, validation Pydantic, vérification des rôles et des organisations, contrôle des chemins de médias, CORS explicite. Ne pas exposer directement cette configuration de développement sur Internet : déployer derrière HTTPS, sauvegarder les volumes et secrets et configurer le reverse proxy. Les modèles organizations/users/channels/subscriptions et quotas sont fournis ; facturation, paiement et onboarding SaaS restent hors du noyau local.

## Architecture

```text
backend/app/
  api/           Routes, sessions, administration, WebSocket
  core/          Configuration, sécurité, limites, HTTP, logs
  models/        Actualités, éditorial, médias, comptes, analytics
  schemas/       Contrats REST et validations
  repositories/  Déduplication et accès typés
  scrapers/      RSS, API JSON, HTML, Playwright optionnel
  ai/prompts/    Contrats JSON, fournisseur IA, prompts
  services/      Clustering, analyse, scoring, scripts, jobs, droits
  audio/         Interfaces OpenAI et ElevenLabs
  video/         Cartes, visuels, SRT, rendu FFmpeg, hashes
  publication/   Interfaces TikTok, YouTube, Instagram et X
  workers/       Collecte, analyse, rendu, publication
backend/migrations/ Historique Alembic
backend/tests/      Unitaires, intégration et navigateur QA
frontend/src/       React, TypeScript, Vite, Tailwind
scripts/            Configuration locale des secrets
storage/            Fichiers hors Docker ; volume media_data en Docker
```

## Commandes Docker

```powershell
docker compose ps
docker compose logs -f backend worker scheduler
docker compose exec backend alembic current
docker compose exec backend python -m app.cli collect
docker compose exec backend python -m scripts.check_feeds
docker compose exec postgres psql -U geoflash -d geoflash
docker compose stop
docker compose down
```

`down` conserve les volumes. `down -v` les efface, y compris médias et articles ; réserver à une remise à zéro volontaire. Sauvegarder avant toute migration. Le downgrade vers le MVP perd les données des nouvelles tables ; des noms de sources répétés dans plusieurs organisations doivent être consolidés avant ce retour.

## Tests

```powershell
docker compose exec backend pytest -q
docker compose exec backend ruff check app tests migrations scripts
docker compose exec backend black --check app tests migrations scripts
docker compose exec backend mypy app
```

Hors Docker avec Python 3.12 et Node 22+ :

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
cd backend
..\.venv\Scripts\python.exe -m pytest -q --basetemp=.test-tmp-local
..\.venv\Scripts\python.exe -m ruff check app tests migrations scripts
..\.venv\Scripts\python.exe -m black --check app tests migrations scripts
..\.venv\Scripts\python.exe -m mypy app
cd ../frontend
pnpm install --frozen-lockfile
pnpm run build
pnpm test
```

Intégration PostgreSQL : définir TEST_DATABASE_URL vers une base de test disposant du droit CREATE SCHEMA. Le test utilise un schéma temporaire et vérifie deux insertions concurrentes, migrations et downgrade. Rendu réel : définir TEST_FFMPEG_PATH, puis `pytest -q -m ffmpeg`. Sans ces variables, les deux tests sont explicitement ignorés. Les tests IA/TikTok sont des doubles identifiés ; ils ne consomment pas de crédits et ne publient rien.

## Vérifications et limites de cette livraison

La compilation TypeScript/Vite et les trois tests frontend ont réussi. Les 66 tests backend ont réussi dans Docker avec FFmpeg et PostgreSQL activés. Black, Ruff et mypy passent. Les tests backend couvrent nettoyage, collecte, clustering, corroboration, scores, script, droits, JWT, rôles, organisations, versions, approbation, upload TikTok simulé et migrations. Un MP4 réel de test a été rendu et décodé avec FFmpeg : 1080 × 1920, H.264, AAC, 30 FPS. Connexion, dashboard et ajout de source ont été vérifiés dans le navigateur avec une base QA isolée ; une collecte réelle BBC y a enregistré des articles.

Docker, PostgreSQL et Redis ne sont pas disponibles sur la machine de réalisation : le démarrage Compose, les workers distribués et le test PostgreSQL restent à exécuter sur une machine équipée. Les clés IA/TTS et les comptes sociaux sont absents : aucun appel IA/TTS payant ni publication externe n’a été réalisé. La durée cible d’une vidéo est indicative ; le fichier suit la durée réellement mesurée de la voix. Le délai global de quelques minutes n’est pas encore mesuré sur la pile de production.

## Références techniques

- [OpenAI — structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs)
- [OpenAI — text to speech](https://developers.openai.com/api/docs/guides/text-to-speech)
- [TikTok — Direct Post et permissions](https://developers.tiktok.com/docs/en/content-posting-api-get-started)
- [TikTok — statut de publication](https://developers.tiktok.com/docs/en/content-posting-api-reference-get-video-status)
- [YouTube — upload officiel](https://developers.google.com/youtube/v3/docs/videos/insert)
- [Natural Earth — domaine public](https://www.naturalearthdata.com/about/terms-of-use/)
- [MediaWiki — métadonnées et licences](https://www.mediawiki.org/wiki/API:Imageinfo)

- [X — upload média v2 officiel](https://docs.x.com/x-api/media/quickstart/media-upload-chunked)
