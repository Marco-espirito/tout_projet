# Centre privé de supervision et de validation

Le panneau **Mon centre de supervision** rassemble les états enregistrés du compte connecté : missions en attente/actives/en échec, accords de rapports à valider, brouillons actifs et documents conservés. Une organisation partagée, même avec un rôle administratif, ne donne aucun accès aux missions ou rapports privés d’un autre compte.

Les dix missions à suivre placent les missions actives avant les échecs, puis les plus récentes. **Ouvrir cette mission** charge son détail dans le panneau Super Agent existant. Les échecs ne sont ni marqués lus ni supprimés : une source interrompue peut donc rester en échec après la réussite d’une continuation. L’interface décrit l’historique stocké, pas une boîte de notifications non lues.

Le **Centre de validation des rapports** filtre les accords : À valider, Expirés, Créés, Refusés. Il affiche les vingt plus récents par état ; l’API permet jusqu’à cinquante métadonnées, dans le budget existant d’historiques par propriétaire. **Examiner ce rapport** recharge sa prévisualisation exacte depuis le serveur. L’ouverture et les listes ne créent aucun document. Seul **Valider et créer ce rapport** transmet l’empreinte de l’accord relu au mécanisme existant de validation ; le refus et le téléchargement partagent le même composant que le détail d’une mission.

Les accords expirés restent stockés dans leur état historique `pending` et sont présentés comme expirés à la lecture. Aucun nettoyage ou changement d’état n’est effectué par un GET. L’expiration de dix minutes et la validité de l’empreinte/source sont toujours contrôlées côté serveur. Un bouton de validation devenu périmé est désactivé côté client. Pour préparer un nouvel accord, ouvrir la mission d’origine. Un rechargement du détail retrouve la décision actuellement confirmée, y compris si un autre onglet l’a déjà prise.

Le relevé s’actualise toutes les quinze secondes lorsque l’onglet est visible, ainsi que manuellement. Il porte une date ; une erreur conserve éventuellement les chiffres précédents en signalant leur ancienneté. Les compteurs et listes proviennent de plusieurs lectures courtes : ils ne constituent pas un instantané transactionnel global pendant des changements concurrents. Le filtre annule et ignore ses anciennes requêtes ; changer de compte démonte les composants et leurs données privées. Les accès refusés retirent les données concernées.

## Contrats

- `GET /api/v1/supervision/overview` : compteurs typés et dix métadonnées de missions privées. Aucune demande, réponse, source ou note intégrale dans la réponse ou sa sélection SQL.
- `GET /api/v1/tools/actions?state=pending&limit=20` : états autorisés `pending`, `expired`, `executed`, `rejected`, limite 1 à 50. Dates UTC, nom serveur et identifiants ; aucun aperçu, empreinte d’accord ou contenu du modèle dans cette liste.
- Le détail, la validation/refus et les téléchargements conservent leurs routes et contrôles propriétaire/CSRF. La création reste atomique avec audit et idempotente ; ces protections n’ont pas été déplacées dans le navigateur.

API `0.4.2+ai.supervision.1`, migration toujours `0012`. Aucun schéma, dépendance, modèle ou permission supplémentaire. Le navigateur n’envoie ni notification système ni e-mail. Les rappels programmés, événements non lus, lecture/acquittement et notifications d’équipe restent à développer avec leurs propres règles de rétention.

Tests : `backend/tests/test_supervision.py` couvre authentification, isolation y compris en organisation commune, filtres/bornes, expiration dérivée, priorité, absence de contenu et absence d’écriture de lecture, puis compteurs après approbation réelle d’un rapport synthétique. Les tests de client privé vérifient l’abandon d’un ancien relevé combiné et le retrait des résumés en cas de perte d’accès.

Recette navigateur séparée : `output/validation/supervision_fixture.py` prépare une pile jetable 61881/61882 et PostgreSQL 55439 avec missions explicitement synthétiques, un accord valide et un accord expiré. Aucune inférence réelle ni donnée de recette dans la base existante. Aucune nouvelle capacité du modèle n’est revendiquée par cette livraison de supervision.
