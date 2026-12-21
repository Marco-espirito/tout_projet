# ADR 0002 — Familles de refresh et quotas partagés

Date : 2026-11-25. Statut : appliqué pour v0.4.1.

## Contexte

La v0.3 rejetait un refresh remplacé sans conserver son lien avec la session. Il était impossible de révoquer sa famille après un rejeu ou de déconnecter via ce jeton historique. Les contrôles Argon2 n'avaient pas de limite d'admission.

## Décision

LoginSession reste la famille. Conserver les empreintes consommées jusqu'à son expiration absolue ; verrouiller la famille par ID et relire l'état avant rotation/révocation. Committer la révocation avant de produire le refus HTTP. Aucun token clair supplémentaire n'est stocké.

Pendant dix secondes après consommation, un ancien token produit 409 sans cookie et sans prolongation. Ensuite, son rejeu révoque la famille. La grâce est notre compromis pour les courses légitimes : elle n'est pas une garantie imposée par le standard. Le frontend combine Web Locks, vérification de session après verrou et reprises bornées.

Conserver les quotas dans PostgreSQL plutôt que d'ajouter Redis : cette application a déjà une base transactionnelle, et des compteurs mémoire seraient distincts entre workers. Upserts atomiques, clés HMAC séparées par usage, expiration, nettoyage borné et transaction d'admission indépendante du résultat d'authentification. Committer le nettoyage avant l'admission évite un cycle de verrous entre lots expirés.

## Conséquences et limites

Les sessions existantes restent utilisables après migration. Le rejeu antérieur à la collecte d'historique n'est pas identifiable. Le quota réseau derrière Vite est agrégé ; ne pas se fier aux en-têtes transférés sans revoir le proxy. Les compteurs sont bornés dans le temps, pas globalement en cardinalité. Les familles expirées gardent leur ligne jusqu'à une future politique de rétention.

Références : [RFC 9700, rotation et détection du rejeu](https://www.rfc-editor.org/rfc/rfc9700.html#section-4.14.2), [OWASP, limitation des connexions](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html#login-throttling), [PostgreSQL 16, isolation transactionnelle](https://www.postgresql.org/docs/16/transaction-iso.html).
