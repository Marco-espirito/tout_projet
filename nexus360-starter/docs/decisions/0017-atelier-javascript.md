# 0017 — Tester une fonction JavaScript sous contrôle humain

18 décembre 2026 · prototype local

## Choix et usage

QuickJS-NG permet de tester une fonction sans installer de dépendances de projet. Le périmètre initial couvre un seul fichier UTF-8 et une fonction synchrone `solve(input)`. Aucun projet hôte, interpréteur Python, shell, module Node ou gestionnaire de paquets n’est accessible au programme. L’atelier travaille sur une copie. Aucun fichier du dépôt n’est modifié automatiquement.

Lancer les services avec `docker compose up -d --build sandbox backend frontend` après sauvegarde de la base. Dans Super Agent, ouvrir l’atelier. L’exemple initial double un nombre. Pour essayer une correction, remplacer la multiplication par une addition, demander au Developer de doubler le nombre, sélectionner la mission terminée et charger sa réponse. Vérifier la copie entière, le diff et les cas avant de décider. Exemple de tests :

```json
[{"input":3,"expected":6},{"input":-1,"expected":-2}]
```

La commande privée `/code ` utilise Ollama avec un schéma JSON fermé. Le prompt complet est limité à 6 000 caractères dans l’interface. Une réponse peut être incorrecte. Les tests comparent la sortie JSON sérialisée avec clés triées à la valeur attendue, sans tolérance numérique. Utiliser des nombres représentables en JavaScript. Les tests ne prouvent pas la correction générale. Après exécution, exporter la copie, les résultats ou le diff de revue. Relire le code avant toute réutilisation hors sandbox.

## Décision et données

L’API de prévisualisation `POST /api/v1/lab/preview` accepte original, code et 1 à 8 cas. Plafond de 12 000 caractères et 600 sauts de ligne par source, 4 096 octets par cas et 32 000 octets au total après normalisation JSON. La décision `POST /api/v1/lab/{id}/run` ou `/cancel` requiert session, CSRF, propriétaire, projet exact et empreinte liée à la version et à l’expiration de dix minutes. Chaque modification impose une nouvelle revue. Annulation avant lancement uniquement. Une réservation transactionnelle précède le calcul. Un rejeu renvoie le résultat disponible ou un conflit. En cas d’interruption, aucune reprise automatique.

La table lab_runs conserve empreinte, propriétaire, état, expiration et résultats privés. La prochaine prévisualisation purge les lignes expirées depuis plus d’une minute. Sans nouvelle demande elles restent en base. Quotas de 30 reçus par compte et 200 au total. L’audit technique exclut code et résultats. La proposition IA conserve séparément la demande et le code dans l’historique des missions.

## Confinement et limites

Le backend contacte un serveur série par socket Unix. Seuls le code et les entrées sont transmis. Le conteneur Linux fonctionne sans réseau externe, sans capacités, sous UID 1000, avec racine en lecture seule et volume IPC dédié. Limites de 0,75 CPU, 192 Mio et huit processus. Chaque lot démarre un enfant jetable avec environnement vidé, liste de syscalls seccomp restrictive, espace virtuel de 120 Mo, deux secondes CPU et trois secondes de temps réel. Chaque cas utilise un contexte vierge, 16 Mio de tas, une pile de 256 Kio et un délai CPU configuré de 200 ms par appel au moteur. Sortie JSON limitée à 4 096 octets par cas. Délai API de cinq secondes, une saturation peut entraîner une interruption.

Le moteur et Docker partagent le noyau Linux de leur environnement. Aucune certification d’isolation hostile ou multitenant. Réserver au poste local. Avant extension, revoir les dépendances natives, l’isolation du noyau, la conservation des données et les quotas.
