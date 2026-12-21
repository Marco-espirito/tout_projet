# Dashboard e-commerce

Application TypeScript composée de trois parties :

- `client/` : administration React/Vite (produits, commandes, stocks, achats, équipe).
- `vente/` : boutique React/Vite.
- `server/` : API Express, Prisma et PostgreSQL ; rôles, sessions JWT, protection CSRF et double authentification.

## Développement

Utiliser Node.js 24, puis installer les dépendances dans chaque dossier :

```sh
npm ci --prefix server
npm ci --prefix client
npm ci --prefix vente
```

Copier `server/.env.example` vers `server/.env`, configurer PostgreSQL et des secrets privés, puis lancer les migrations et créer un administrateur avec des identifiants personnalisés. Lancer `npm run dev` dans chacun des trois dossiers. Les interfaces utilisent par défaut l'API locale sur le port 4000.

## Vercel

Importer ce dépôt à sa racine. `vercel.json` configure l'installation, le build des trois applications et le routage :

- `/`, `/login`, `/admin` : administration.
- `/boutique/` : boutique.
- `/api/*` : fonction Express.

Définir dans Vercel : `DATABASE_URL` (PostgreSQL distant), `JWT_SECRET`, `REFRESH_SECRET` et `NODE_ENV=production`. Les secrets doivent être longs et distincts. L'API utilise le même domaine que les interfaces ; `VITE_API_URL` peut être omis en production. Pour un domaine personnalisé supplémentaire, configurer `CORS_ORIGIN`.

Appliquer les migrations avec `prisma migrate deploy` depuis `server/`, en fournissant l'URL de la base cible dans l'environnement. Créer l'administrateur séparément avec des identifiants privés. Ni les migrations ni le seed ne sont exécutés automatiquement au build.

Le projet Vercel est relié à GitHub : les prochains commits de la branche de production déclenchent un déploiement. Les prévisualisations nécessitent leurs propres variables et une base isolée.

## Vérifications

- `npm run build` : génération Prisma, compilation des trois applications et assemblage dans `dist/`.
- `npm test` : tests d'intégration. Utiliser une base ou un schéma dédié : les tests nettoient leurs tables.
- `npm audit --prefix server --audit-level=high` et les équivalents pour `client` et `vente`.

Les fichiers `.env*`, `.vercel/`, les identifiants locaux et les builds sont exclus de Git.
