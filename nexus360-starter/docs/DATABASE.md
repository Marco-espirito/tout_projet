# Base de données

Chaîne unique de migrations : `0001 → 0002 → 0003 → 0004 → 0005 → 0006 → 0007 → 0008 → 0009 → 0010`.

- 0001 : espaces historiques.
- 0002 : utilisateurs, sessions, propriétaire nullable des espaces ; espaces historiques conservés et invisibles par l'API authentifiée.
- 0003 : organisations, appartenances, espaces partagés et invitations, sans déplacement des espaces privés.
- 0004 : historique des empreintes de refresh consommées et index d'expiration des sessions. Les sessions v0.3 et leurs refresh courants sont conservés ; l'historique antérieur à la migration ne peut pas être reconstitué.
- 0005 : compteurs partagés de limitation des appels d'authentification, avec clés HMAC, nombre de tentatives et expiration indexée.
- 0006 : événements d'audit, index de lecture par organisation/acteur, gardes append-only pour UPDATE/DELETE et TRUNCATE sous PostgreSQL. Les identifiants historiques n'ont pas de clés étrangères susceptibles de réécrire les événements.
- 0007 : missions IA privées, contraintes d'états et de taille, index de file/historique et extension des actions d'audit. Sous SQLite, la table d'audit est recréée en préservant ses lignes puis ses trois gardes sont restaurées ; sous PostgreSQL, seule sa contrainte d'action change.
- 0008 : autorisation de l’événement `auth.password.reset`, avec préservation des lignes et gardes immuables d’audit. Aucun changement de données utilisateurs à la migration.

- 0009 : mode de mission conservant les historiques en `single`, étapes de collaboration privées avec contraintes de phase, profil et nombre d’appels ; codes d’échec supplémentaires.

- 0010 : filiation unique des reprises, profondeur limitée et empreinte de contrat nullable ; provenance des étapes réutilisées. Ajouts sans recréation de la table des missions SQLite ni attribution de contrat aux anciens enregistrements.

Les downgrades 0002 à 0012 refusent la suppression des données/protections. Un retour arrière exige une restauration vérifiée.

La migration 0012 ajoute `knowledge_notes.source_filename` et `source_text_hash`, ainsi que l’origine `document` et une contrainte de provenance. Les anciennes notes et confirmations restent inchangées avec métadonnées nulles. Les snapshots de missions peuvent conserver cette provenance sans clé étrangère vers une note modifiable. Voir `TEXT_DOCUMENTS.md` et ADR 0009.

La sélection des passages n’ajoute pas de migration : ses bornes Unicode, longueur totale et version sont conservées dans `context_sources` JSON pour les nouvelles missions. Aucun backfill des sources historiques ni recalcul des reprises. Ces positions concernent la version de note figée, pas nécessairement les octets du fichier original ; voir `MEMORY_PASSAGES.md`.

La migration 0011 ajoute `tool_actions`, `report_artifacts`, `knowledge_notes` et `super_agent_missions.context_sources`. Les sources historiques restent vides. Les identifiants de provenance de mission/note sont des références opaques, sans attribution de propriétaire aux historiques. Les notes et documents ont un propriétaire obligatoire, des tailles bornées et des quotas applicatifs sérialisés par verrous PostgreSQL. Une action ne crée qu’un seul document (unicité de `report_artifacts.action_id`). L’extension de la liste d’audit préserve les événements et les gardes d’immutabilité ; les migrations historiques restent intactes. Voir [PRIVATE_WORKBENCH.md](PRIVATE_WORKBENCH.md).

Le 13 décembre 2026, la sauvegarde pré-0011 a été restaurée intégralement avec `pg_restore --exit-on-error --no-owner --no-acl` dans un PostgreSQL jetable sans réseau ni port publié. La révision 0010 et les nombres de comptes, espaces, missions et événements d’audit ont été comparés avec la source. La copie a ensuite migré vers 0011 en conservant ces nombres. Cette vérification ne remplace pas un plan de reprise d’infrastructure et ne promet pas la restauration des droits SQL d’un déploiement différent.

Les missions appartiennent à un utilisateur par clé étrangère ; prompts et réponses sont stockés pour son historique privé. Ce stockage n'est pas une mémoire vectorielle ni une conversation automatiquement réinjectée au modèle. Une politique de rétention, d'export/suppression et de chiffrement au repos reste à définir avant des données sensibles ou un usage commercial.

UUID stockés en chaînes de 36 caractères ; clé primaire d'appartenance `(organization_id, user_id)` ; contraintes CHECK de rôles ; empreintes de refresh et d'invitation uniques ; clés étrangères avec cascades. La protection du propriétaire est applicative ; une contrainte SQL n'impose pas un propriétaire unique par organisation.

Une invitation expire après 24 h, est liée à l'e-mail et ne peut être consommée qu'une fois. Consommation et ajout du membre partagent une transaction. Les écritures tenant se sérialisent sur la ligne d'organisation. Rétrogradation/suppression d'un admin invalide ses invitations en attente.

Le test de migration insère un espace v0.1, un compte et un espace privé v0.2 puis une session v0.3, migre vers head, vérifie leur préservation et compare le schéma aux modèles. Un test fonctionnel vérifie aussi l'utilisation d'une session v0.3 après migration.

L'historique de refresh est conservé jusqu'à l'expiration absolue de sa famille ; les connexions réussies nettoient les empreintes des familles expirées. Les lignes LoginSession restent conservées : une politique de rétention complète sera définie avec l'audit. Les compteurs expirés sont nettoyés par lots de 256 lors des admissions. Ils sont bornés dans le temps, sans plafond global de cardinalité sous une attaque distribuée.

Les tests PostgreSQL créent puis suppriment un schéma aléatoire par test dans une instance jetable. Ne jamais diriger `NEXUS_TEST_DATABASE_URL` vers la base existante. L'audit n'a pas inspecté le dump ni testé sa restauration, et n'a pas modifié le volume réel.

Lors du redémarrage local ultérieur du 25 novembre 2026, la base existante était déjà en révision `0003`. Une nouvelle sauvegarde `backups/nexus-before-start-20261125-120450.dump` a été créée et sa table des matières validée avec `pg_restore --list`. Cela vérifie la lecture de l'archive, sans constituer un test de restauration. Le volume a été conservé et aucune donnée de test n'y a été créée.
