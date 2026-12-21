# ADR 0011 — Supervision calculée et validation réutilisée

Date : 2026-12-13. Statut : adopté pour le prototype local.

Les états de missions et les accords existent, mais leur découverte exigeait de retrouver individuellement les missions. Ajouter un relevé personnel calculé depuis ces données, plutôt qu’une table prématurée de notifications/unread et un second système d’approbation.

Proposer des compteurs bornés en contrat et des listes limitées, sans sélectionner les contenus privés dans les requêtes de résumé. Dériver l’expiration à la lecture, sans écrire un nouvel état. Les lectures filtrent toujours le propriétaire, indépendamment des organisations et rôles partagés.

Réutiliser le même composant d’examen dans le centre et les missions : détail rechargé, aperçu exact, empreinte, expiration, décision serveur, idempotence et téléchargement privé existants. La navigation charge le panneau Super Agent existant sans nouvelle exécution. Les contextes React restent liés au compte ; chaque filtre dispose d’un client annulable pour écarter les réponses tardives.

Une actualisation visible toutes les quinze secondes suffit à cette vue ; pas de connexion SQL retenue, nouveau flux SSE ou modèle supplémentaire. Le relevé est daté et peut devenir ancien ; les lectures multiples ne garantissent pas une photographie transactionnelle pendant les changements concurrents. Un échec historique reste affiché même après une continuation réussie.

Aucune migration SQL et aucun changement des permissions d’agent. Notifications persistantes/acquittables, rappels externes, notifications d’équipe et rétention restent des développements distincts. La collision de clés React entre modules du compte a été corrigée par des clés distinctes conservant le rattachement au compte.
