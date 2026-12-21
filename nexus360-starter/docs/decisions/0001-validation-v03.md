# ADR 0001 — Validation sans toucher au volume réel

Date : 2026-11-25. Statut : appliqué.

La v0.3 est présente en modifications locales non commitées ; GitHub s'arrête à la v0.2 sur identity. La valider sans recréer les fonctionnalités ni perdre les données.

Conserver le monolithe, travailler sur `codex/audit-v03`, tester PostgreSQL 16 dans un conteneur jetable sans volume et un schéma aléatoire par test. Injecter une connexion Alembic pour cibler exactement la base de test. Activer les clés étrangères SQLite.

Verrouiller le frontend et utiliser npm ci. Verrouiller Python ultérieurement : une image peut réutiliser des dépendances en cache différentes d'un environnement nouvellement installé.

Ces tests prouvent les scénarios exercés, pas tous les entrelacements concurrents, la restauration du volume réel ni l'aptitude à la production.
