# 0006 — SSE privés par invalidation d’état

Statut : adopté, 12 décembre 2026.

Le worker persiste déjà chaque étape ; le suivi périodique du navigateur peut donc être remplacé progressivement sans modifier le modèle de mission ni introduire un bus ou Redis.

Le serveur expose un flux SSE de métadonnées privées, construit à partir de lectures courtes des états confirmés. Les détails restent chargés par les routes existantes, avec leurs contrôles de propriétaire. Le client utilise Fetch et le transport d’authentification partagé pour conserver cookies HttpOnly, SameSite Strict, coordination inter-onglets et renouvellement. Aucun bearer token en URL ni stockage de curseur entre comptes.

Chaque flux revérifie l’accès avant de lire et publier ; une expiration ou révocation ferme le suivi et impose une nouvelle requête authentifiée. Les flux sont bornés par durée et par capacité, sans connexion SQL retenue entre deux lectures. Les compteurs sont par processus ; une limite agrégée devra être définie si le déploiement change.

`Last-Event-ID` contient une empreinte d’état, pas un numéro de journal durable. La reprise signifie synchronisation avec l’état actuel ; les transitions intermédiaires peuvent être regroupées. Le polling demeure un repli explicite après des tentatives de reconnexion bornées. Aucun mécanisme de suivi ne relance une inférence.

Les checkpoints LangGraph, l’historique exhaustif des transitions et le streaming de tokens constituent des travaux distincts. Voir [MISSION_EVENTS.md](../MISSION_EVENTS.md) pour le protocole, les budgets, la confidentialité et les recettes isolées effectivement exécutées.
