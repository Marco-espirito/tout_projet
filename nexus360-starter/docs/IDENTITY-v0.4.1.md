# NEXUS Identity v0.4.1 — Sessions et résistance aux abus

Livré localement le 25 novembre 2026, branche `codex/identity-v041`. Aucun commit ni push effectué. La copie de travail conserve aussi les changements préexistants de v0.3 et de typographie.

## Comportement

- Les refresh remplacés sont conservés uniquement par empreinte, avec le lien vers leur famille LoginSession.
- Pendant dix secondes après consommation, un deuxième usage reçoit 409 sans cookie ni rotation. Cette grâce protège les courses normales entre onglets. Après la grâce, le rejeu révoque la famille ; ses access JWT et refresh sont refusés. Les autres sessions du compte restent actives.
- Logout sait révoquer une session même si son refresh a déjà été remplacé. Une rotation ne prolonge pas les sept jours de durée absolue.
- Les limites de connexion sont de 30 appels par pair réseau et 10 par compte sur cinq minutes ; inscription de 10 par pair et 5 par compte sur une heure ; refresh de 120 par pair sur une minute. Succès et échecs comptent. Les refus 429 exposent Retry-After sans identifiant.
- Les compteurs SQL sont partagés entre workers, avec clés HMAC et expiration. Le nettoyage par lots libère ses verrous avant l'admission, pour éviter un blocage entre lots concurrents. Une panne de stockage ne désactive pas le contrôle : l'authentification renvoie 503.
- Le navigateur coordonne les renouvellements avec Web Locks, conserve un single-flight par onglet, récupère de façon bornée après 409 et affiche les délais 429. Une session encore ambiguë au démarrage produit un écran de reprise, sans faux message de panne ni reconnexion automatique.

## Vérifications exécutées

| Vérification | Résultat |
| --- | --- |
| Backend SQLite, contraintes FK actives | 35 réussis, 6 ignorés (concurrence PostgreSQL) |
| Backend PostgreSQL 16 isolé, Docker Linux | 41 réussis |
| Frontend Node, séquences de requêtes et Web Locks simulés | 12 réussis |
| TypeScript/Vite | Compilation réussie |
| Images backend et frontend | Construction réussie |
| Migrations historiques jusqu'à 0005 | Préservation des données et absence d'écart modèles/schéma |
| Session créée en schéma v0.3 | Profil et refresh utilisables après migration |
| Courses PostgreSQL | Invitation à usage unique, refresh 200/409, session gagnante valide, logout contre refresh, quotas partagés, nettoyage de lots croisés |
| Navigateur, pile jetable | Inscription/connexion, persistance après rechargement, déconnexion réussies |
| Pile locale réelle après sauvegarde | 0005 head, API version 0.4.1, ready et frontend HTTP 200, interface v0.4.1 connectée à la base |

Les tests de rejeu vérifient la révocation persistée après l'erreur HTTP, le rejet des JWT précédents, l'isolation d'une autre session et l'absence de Set-Cookie sur 409. Les tests de quotas vérifient l'absence de travail Argon2 après 429, le maintien des compteurs après 401/rollback, l'expiration et le refus des faux X-Forwarded-For.

La suite finale garde des avertissements de dépréciation Starlette/httpx et Alembic prepend_sys_path ; aucun échec restant. Les premiers tests ont révélé une évaluation ORM de dates SQLite naïves/conscientes du fuseau, corrigée en laissant la condition d'UPDATE à la base via synchronize_session=False. La revue a aussi corrigé une course du nettoyage de quotas et le traitement du 409 au démarrage frontend.

## Base existante et exploitation

Une sauvegarde PostgreSQL a été créée avant mise à jour dans `backups/nexus-before-v041-20261125-122747.dump`. Son archive est lisible avec pg_restore ; une restauration intégrale n'a pas été testée. Le volume réel est conservé. Les migrations 0004/0005 ajoutent des tables/index, sans effacer les comptes, espaces, organisations ni sessions. Les downgrades refusent d'enlever les protections.

Les tests et le compte navigateur de recette utilisent exclusivement le conteneur PostgreSQL temporaire et ses schémas isolés, jamais le volume réel. Les empreintes de refresh consommées avant la migration ne peuvent pas être reconstituées : elles restent simplement inconnues et refusées.

Les trois conteneurs de recette ont été arrêtés et supprimés automatiquement via --rm ; leur réseau temporaire a été supprimé. Seule la pile locale habituelle reste démarrée.

## Fichiers et commandes

Backend : `app/auth.py`, `app/rate_limit.py`, `app/models.py`, version dans `app/main.py`, option Uvicorn dans `Dockerfile`, migrations `0004_refresh_history.py` et `0005_auth_rate_limits.py`, fixtures `tests/conftest.py`, tests API, sessions et quotas.

Frontend : `src/api.ts`, `src/main.tsx`, `tests/api.test.mjs`. Documentation : README, AGENTS, architecture, base, sécurité, menaces, roadmap, changelog et ADR 0002.

Depuis backend : `..\.venv\Scripts\python.exe -m pytest -q --tb=short`.
Depuis frontend : `node --test tests/api.test.mjs` puis `npm run build`.

PostgreSQL : runner Linux éphémère avec les sources montées en lecture seule et `NEXUS_TEST_DATABASE_URL` visant le conteneur jetable `nexus-v041-test-db`, jamais `.env`. Construction : `docker compose build backend frontend`. Mise à jour locale après sauvegarde : `docker compose up -d --wait --wait-timeout 60 backend frontend` ; contrôle : `docker compose exec -T backend alembic current`.

## Suite et limites

Prochaine étape : v0.4.2 Audit Logs, puis Teams et vérification/récupération des comptes. La v0.4 complète n'est pas terminée.

Les quotas derrière Vite portent sur le pair proxy, avec contrôle individuel supplémentaire par compte. Avant production : proxy de confiance et identité client à définir, plafond global de cardinalité, supervision, MFA, e-mails vérifiés, récupération, rétention des sessions et restauration testée. La grâce de dix secondes est un compromis explicite ; les tests ne couvrent pas tous les ordonnancements réseau ni tous les navigateurs. Aucune nouvelle dépendance n'a été ajoutée.
