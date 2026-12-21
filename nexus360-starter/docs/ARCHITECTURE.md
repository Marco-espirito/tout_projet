# Architecture v0.4.1

Évolution Super Agent : voir [l'audit de reprise](SUPER_AGENT_AUDIT.md) et [l'architecture du module local](SUPER_AGENT_ARCHITECTURE.md). Le monolithe reste conservé. Le journal d'audit v0.4.2 est présent et sa validation a été reprise le 11 décembre 2026.

Monolithe modulaire, une API et une base partagée. Aucun module IA, DATA ou BUSINESS n'est encore implémenté. Ne pas extraire de microservices prématurément.

Le navigateur utilise le proxy Vite `/api` vers `backend:8000`, sur la même origine que les cookies. `main.tsx` gère session et espaces privés ; `Organizations.tsx` gère organisations, invitations et membres. Le client partagé `api.ts` coordonne les renouvellements dans et entre les onglets lorsque Web Locks est disponible.

La typographie utilise Inter 4.1, hébergée dans `frontend/src/assets/fonts/InterVariable.woff2` avec sa licence SIL OFL dans `frontend/public/licenses/Inter-OFL.txt`, copiée dans la compilation. La déclaration `@font-face` couvre les graisses 100 à 900, dont la marque en 750. Vite inclut et versionne le fichier dans les ressources compilées ; aucun fournisseur de polices n'est contacté par le navigateur. `font-display: swap` conserve les textes visibles pendant le chargement, avec `system-ui, sans-serif` en secours. Source : https://rsms.me/inter/font-files/InterVariable.woff2?v=4.1 ; licence : https://raw.githubusercontent.com/rsms/inter/v4.1/LICENSE.txt.

`main.py` assemble l'API, les sondes et les espaces privés. `auth.py` gère Argon2id, JWT HS256 de 15 minutes, sessions de sept jours et refresh opaques stockés par empreinte SHA-256. `organizations.py` applique le RBAC et les transactions ; `models.py` décrit les tables ; `db.py` fournit une session par requête.

Les écritures d'organisation verrouillent sa ligne PostgreSQL avec FOR UPDATE avant de contrôler l'appartenance. Consommation d'invitation et rotation de refresh utilisent des mises à jour conditionnelles atomiques. L'isolation est applicative, sans PostgreSQL RLS.

Les erreurs de validation omettent les données soumises. Les réponses API portent Cache-Control: no-store. Les prochains modules Teams et Audit auront des routes, schémas et services dédiés ; les succès d'audit devront partager la transaction métier.

## Sessions et quotas v0.4.1

Une ligne LoginSession représente une famille de refresh. `consumed_refresh_tokens` conserve uniquement les empreintes consommées et leur date. L'API résout l'identifiant de famille puis verrouille sa ligne par ID avant de relire l'état : une rotation concurrente ne rend pas la session introuvable. Une ancienne empreinte est refusée en 409 pendant dix secondes, sans cookie ni nouvelle rotation. Après ce délai, son rejeu révoque la famille et rend ses JWT et refresh inutilisables. Les autres sessions restent actives. Le logout reconnaît également les empreintes historiques.

`rate_limit.py` fournit des admissions atomiques par upsert PostgreSQL/SQLite, partagées entre processus. Les clés HMAC distinguent opération, pair réseau et compte normalisé sans conserver ces identifiants en clair. Nettoyage des compteurs expirés et admission ont des transactions distinctes ; les admissions sont commitées avant le travail Argon2 pour persister même après une erreur de connexion. La base indisponible provoque un refus 503.

Le frontend a un client partagé `api.ts` avec single-flight dans l'onglet et Web Locks entre onglets de même origine. Après attente du verrou, `/auth/me` évite une rotation devenue inutile. Le 409 provoque une reprise bornée de la requête initiale ; les erreurs 429 affichent le délai Retry-After. Une expiration définitive vide le compte et démonte Organisations.
