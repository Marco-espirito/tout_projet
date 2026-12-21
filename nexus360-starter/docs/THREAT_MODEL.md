# Modèle de menace initial

Périmètre : navigateur → proxy Vite → API → PostgreSQL, prototype Identity v0.4.1 local. Aucun agent IA n'a encore d'outils ou d'environnement d'exécution.

| Menace | Défense actuelle | Travail restant |
| --- | --- | --- |
| Brute force / saturation Argon2 | Argon2id, erreur générique, quotas partagés IP/compte avant Argon2 | Identité fiable derrière proxy, quotas globaux, supervision |
| Vol / rejeu de session | HttpOnly, SameSite, rotation atomique, historique, révocation de famille après grâce de dix secondes, coordination Web Locks | Réévaluer la grâce avant production, MFA, recette exhaustive multi-navigateurs |
| Accès inter-organisations / élévation | Permissions serveur, rôles bornés, verrou tenant | Étendre les tests à Teams, envisager RLS |
| Usurpation du destinataire | Invitation liée à l'e-mail déclaré | Vérification effective de l'adresse |
| CSRF | En-tête obligatoire, SameSite, CORS fermé | Revalider avec chaque changement de proxy/origine |
| Fuite de secrets | Erreurs nettoyées, no-store, exclusions Git | Scan historique et rotation si fuite confirmée |
| Perte de données | Contraintes SQL, migrations préservant les données | Restaurations testées, droits DB limités |
| Abus administrateur | Permissions limitées, owner protégé | Audit et rétention |
| Chaîne de dépendances | Lockfile frontend, audit npm ponctuel | Verrouillage Python, SCA/SAST, scans images |

Hypothèses : poste de développement de confiance, aucun accès Internet entrant, secrets locaux. Une exposition publique exige une nouvelle revue.
