# Quiz app

## Développement avec Docker Compose

Depuis la racine du projet (le dossier contenant `compose.yml`) :

```powershell
docker compose up -d --build
docker compose ps
docker compose logs -f api
```

L'API répond à `GET http://localhost:3000/` avec `Hello World!`.
Le frontend `web` ne fait pas partie de cette stack.

Compose construit l'API depuis `./api` et lance PostgreSQL 17. Les deux
services rejoignent le réseau `quiz` ; l'API contacte la base avec le nom
de service `db`, sur le port interne 5432. Un réseau personnalisé n'est
pas indispensable : sans déclaration explicite, Compose crée un réseau
par défaut pour ses services.

Le healthcheck PostgreSQL et `depends_on: condition: service_healthy`
font attendre l'API jusqu'à ce que la base accepte les connexions.
Les identifiants `quiz` / `quiz_dev` sont destinés à cet exercice local.
La configuration TypeORM crée et synchronise les tables au démarrage.
Les anciennes données SQLite ne sont pas transférées dans PostgreSQL.

Le volume nommé `postgres_data` conserve les données PostgreSQL après
recréation des conteneurs. Le montage `./api/src:/app/src` permet de modifier
le code local ; nodemon utilise le polling pour détecter les modifications
avec Docker Desktop sous Windows. Les dépendances restent dans l'image.
Après une modification de `package.json` ou `yarn.lock`, reconstruire l'API.

```powershell
docker network ls
docker compose exec db psql -U quiz -d quiz
docker compose stop
docker compose start
```

Pour retirer les conteneurs et le réseau tout en gardant les données :

```powershell
docker compose down
```

`docker compose down -v` supprime aussi les volumes et les données de la base.
