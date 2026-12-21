# ADR 0012 — Historique privé par pages et résumés

Date : 2026-12-13. Statut : adopté pour le prototype local.

La liste précédente ne permettait pas de retrouver les exécutions au-delà des dernières missions. Ajouter un endpoint de résumés paginés, sans casser les contrats de liste/détail existants ni charger les réponses et sources pendant la navigation.

Choisir une pagination par borne de création et UUID, filtres de métadonnées et dates UTC, limite serveur 50 et affichage par pages de 25. Limiter le navigateur à 500 résumés puis proposer d’affiner les dates. Les dates de création restent immuables par les routes ; l’ordre est stable pour les égalités, mais une modification d’état entre pages n’est pas une photographie transactionnelle.

Partager le code de signature des curseurs avec l’audit plutôt que créer une deuxième implémentation cryptographique. Préserver exactement son ancien format/domaine, vérifié indépendamment ; attribuer un domaine séparé à l’historique. Compte, filtres normalisés et authentification sont contrôlés à chaque page. Un curseur ne confère aucun droit.

Client de navigation distinct du suivi de mission, avec abandon des réponses tardives, déduplication et bornes mémoire. Le contrôleur de détail conserve sa compatibilité, mais la nouvelle interface désactive son préchargement historique complet. Ouvrir un ancien résultat réutilise le détail et ses contrôles propriétaires, sans exécution automatique.

Aucune migration ou dépendance. Utiliser l’index propriétaire/création/identifiant existant ; envisager des index additionnels seulement après mesure sur une volumétrie représentative. Recherche plein texte dans les missions, exports globaux et politiques de rétention restent des développements distincts.
