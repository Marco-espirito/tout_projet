# Roadmap technique

Depuis la reprise du 11 décembre 2026, la vision Super Agent est suivie dans [ROADMAP.md à la racine](../ROADMAP.md). Les travaux Identity ci-dessous restent conservés ; la première phase IA réutilise leur socle, sans prétendre terminer Teams ou la récupération de compte.

## Validation v0.3

Code local vérifié sur SQLite, PostgreSQL 16, Docker et parcours navigateur ciblé. Migration du volume réel, restauration et recette exhaustive des rôles dans le navigateur restent distinctes. Relire puis commiter la v0.3 locale sur une branche dédiée avant publication Git, sans push automatique sur main.

## 0.4.1 — Sessions et résistance aux abus

Réalisé et mis en service localement le 25 novembre 2026 : [livraison et résultats](IDENTITY-v0.4.1.md). Migrations additives 0004/0005, rejeu avec grâce explicite, quotas PostgreSQL partagés et coordination frontend. La récupération n'étant pas encore exposée, ses quotas seront ajoutés en 0.4.4. La prochaine étape est 0.4.2 Audit Logs.

Ajouter famille/historique des refresh avec empreintes consommées et révocation transactionnelle lors d'un rejeu. Définir les courses légitimes entre onglets pour éviter les révocations surprises. Tester PostgreSQL : rejeu, expiration, logout et concurrence.

Limiter inscription, connexion et récupération par IP et identifiant normalisé ; expiration, réponse 429 et Retry-After. Décision appliquée : stockage partagé en base, nettoyage borné par lot, aucune dépendance Redis. Le plafond global de cardinalité et la politique d'IP par client derrière un proxy restent à définir avant production. Ne pas faire confiance à X-Forwarded-For sans proxy configuré.

Critères : limites testées, erreurs sans secrets, politique documentée pour plusieurs workers et onglets.

## 0.4.2 — Audit Logs

Migration additive `audit_events` : id, date UTC, acteur nullable, organisation nullable, action, résultat, corrélation et liste bornée de métadonnées non sensibles. Couvrir connexion/échec, organisation, invitation, rôle, retrait, espace et administration.

Succès dans la transaction métier ; stratégie distincte pour les échecs. Aucun endpoint de modification/suppression. Lecture owner/admin limitée au tenant, filtres, pagination stable à curseur. Séparer événements globaux d'authentification et événements consultables par une organisation. Définir droits SQL et rétention avant de promettre l'immutabilité.

Critères : isolation, pagination, absence de secrets et cohérence lors d'un rollback testées.

## 0.4.3 — Teams

Tables `teams` et `team_memberships`, organisation explicite et contrainte composite lorsque possible pour empêcher l'appartenance croisée. Owner/admin gèrent les équipes ; responsable limité aux permissions explicites de son équipe, sans élévation organisationnelle.

Routes `/organizations/{org_id}/teams`, services transactionnels, CRUD, ajout/retrait, responsable. Définir les cascades et le sort du responsable retiré de l'organisation. Reporter l'association des espaces aux équipes jusqu'à un besoin concret.

Critères : matrice des rôles, IDOR, révocation, concurrence, audit associé et interface React vérifiés.

## 0.4.4 — Invitations et propriété des comptes

Lister/annuler les invitations sans exposer les jetons stockés. Vérification e-mail et récupération par jetons aléatoires, empreintes, durée courte et usage atomique unique. Réponses de récupération neutres et limitées, révocation des sessions après récupération. Définir transport e-mail local et prestataire avant production.

Critères : preuve de possession de l'adresse avant acceptation, expiration/rejeu/annulation et non-énumération par les réponses de récupération testés.

## Ensuite

v0.5 administration ; v0.6 fournisseurs IA/Ollama ; v0.7 premier agent ; v0.8 orchestration ; v0.9 marketplace ; v1.0 MVP NEXUS AI. DATA, SECURITY, BUSINESS, AFRICA et ONE selon les besoins. Pas de Kafka, Spark, Kubernetes ou microservices sans justification mesurée.
