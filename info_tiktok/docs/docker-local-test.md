# Test local Docker — 30 septembre 2026

La pile est démarrée avec Docker Desktop (moteur Linux), sur cette machine.

- Interface : http://localhost:5173
- API : http://localhost:8000/docs
- Compte : `admin@geoflash.local`
- Mot de passe : fichier local `.docker-local-credentials.json`, ignoré par Git.

Les anciens serveurs d’aperçu SQLite/Vite ont été arrêtés pour libérer les ports. Leur base SQLite reste conservée. Le nouveau compte utilise une base PostgreSQL distincte et des volumes Docker persistants.

## Vérifications réalisées

- Images backend/frontend construites, migrations exécutées.
- API et PostgreSQL sains ; Redis répond au ping.
- Connexion administrateur via l’API réussie.
- Trois sources RSS importées : BBC World, France 24 FR, RFI FR.
- Collecte réelle exécutée par Celery via Redis, 77 articles stockés dans PostgreSQL.
- WebSocket authentifié connecté avec un ticket Redis à usage unique ; ping/pong réussi.
- 66 tests backend réussis dans Docker, y compris migrations et déduplication concurrente PostgreSQL dans un schéma temporaire isolé, ainsi que rendu FFmpeg réel.
- Analyse Gemini d’un événement réel réussie via API → Redis → Celery → PostgreSQL. L’événement 77 est classé `uncertain` ; cette vérification technique ne constitue pas une confirmation journalistique.

- Script français de 30 secondes généré et validé via l’API Gemini : script 1, version 1, événement 77 (HTTP 201).

## Commandes utiles

Si Docker n’est pas dans PATH, cette installation utilise :

```powershell
$docker = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin\docker.exe"
Set-Location D:\scrapping\info_tiktok
& $docker compose ps
& $docker compose up -d
& $docker compose logs --tail 50 worker
& $docker compose stop
```

`compose stop` conserve les bases et les médias. Pour relancer les vérifications de compte, Redis et collecte : `.\.venv\Scripts\python.exe scripts/test_docker.py`. Ce script conserve le compte existant et ne modifie pas son mot de passe.

L’application tourne localement ; les appels Gemini et la collecte RSS utilisent Internet. La voix Gemini est configurée : vidéo 2 rendue avec une voix française réelle, MP4 H.264/AAC 1080 × 1920, durée 40,48 secondes. Elle reste en attente de validation humaine. Les comptes sociaux restent à connecter ; aucune publication n’a été effectuée.

## Visuels d’actualité — 1er octobre 2026

La recherche Commons est activée localement avec AUTO_VISUALS=true. Elle utilise les lieux extraits du dossier, accepte uniquement les licences autorisées et conserve les crédits. Les URL avec paramètres sont reconnues ; les téléchargements identifient GeoFlash conformément à la politique du serveur. Le montage conserve la photo entière au-dessus du texte, avec fond flouté et mention illustration/archives. La vidéo 2 utilise la photographie aérienne de la prison de Cibinong, par Humas Lapas Kelas IIA Cibinong (CC BY 4.0). Il s’agit d’un visuel de contexte, pas d’une image attestant la perquisition. La pertinence et l’actualité des images doivent être revues avant publication.

## Gestion des limites Gemini — 1er octobre 2026

Une erreur Google 429 RESOURCE_EXHAUSTED a indiqué le quota gratuit de 20 requêtes quotidiennes du modèle Gemini 3.5 Flash ; Commons répondait HTTP 200. L’application différencie désormais quota journalier et limite temporaire, affiche un message français, conserve Retry-After pour les limites temporaires et ne relance plus une requête après HTTP 429. Le corps brut du fournisseur n’est pas exposé. Un test réel ultérieur de génération de script a réussi (HTTP 201) : la disponibilité doit être vérifiée au moment de l’appel, sans présumer une heure de reprise. Aucun changement de facturation n’a été effectué.
