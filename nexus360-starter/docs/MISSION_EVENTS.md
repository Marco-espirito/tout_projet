# Suivi privé des missions par SSE

Une mission sélectionnée et encore active utilise désormais un flux SSE authentifié. Le serveur lit les métadonnées confirmées en base chaque seconde et signale leurs changements ; le navigateur recharge ensuite les détails et étapes via les routes privées existantes. Aucun fournisseur IA n’est appelé pour surveiller une mission.

## Contrat et confidentialité

`GET /api/v1/super-agent/missions/{id}/events` exige la session habituelle et vérifie le propriétaire avant de commencer la réponse. Visiteur anonyme : 401 ; autre propriétaire ou mission absente : 404. Le flux utilise les cookies HttpOnly/SameSite Strict existants. Le client Fetch partagé ajoute `X-Nexus-Request: 1`, garde `credentials: same-origin` et réutilise la coordination du renouvellement de session. Aucun token n’est placé dans une URL.

Réponse `text/event-stream`, non stockable (`Cache-Control: no-store`), avec `X-Accel-Buffering: no`. Un message de changement contient uniquement l’identifiant de la mission, son état et une empreinte de révision :

```text
id: <empreinte SHA-256 de 64 caractères>
event: mission
data: {"mission_id":"<UUID>","status":"running"}

```

L’empreinte dépend des états et dates de la mission et des étapes. Un démarrage d’étape déclenche donc une invalidation même si la mission reste `running`. Ni consigne, ni prompt, ni réponse, ni cookie ou jeton ne figure dans les événements. Les données détaillées restent accessibles uniquement par les GET déjà contrôlés côté serveur.

## Reconnexion et limites de la reprise

- `Last-Event-ID` accepte uniquement une empreinte hexadécimale de 64 caractères. Ce champ ne confère aucun droit et ne change aucun filtre de propriétaire.
- À la reconnexion, une empreinte différente entraîne un état courant ; une empreinte identique n’est pas renvoyée inutilement. Un état terminal est toujours signalé une dernière fois, puis le flux se ferme.
- Le suivi reprend **depuis l’état confirmé actuellement en base**. Il ne rejoue pas un journal exhaustif d’événements : des transitions rapides peuvent être regroupées entre deux lectures. Il ne s’agit pas d’une reprise du calcul LangGraph ni d’un checkpoint.
- Un commentaire heartbeat est envoyé toutes les cinq secondes environ. Le serveur ferme et demande le renouvellement du flux après 25 secondes ; le client le rouvre en conservant la révision en mémoire pour cette sélection. Aucun curseur n’est sauvegardé dans le stockage du navigateur.
- L’authentification JWT, l’existence de la session, sa révocation et le propriétaire sont vérifiés dans une session SQL neuve avant chaque lecture. Une session expirée demande une réauthentification du transport ; la prochaine requête passe par le renouvellement partagé. Si celui-ci échoue, l’interface retire les données privées. Un changement de propriétaire ou une suppression ferme également le suivi. Une lecture déjà autorisée peut finir pendant une révocation concurrente.

## Budgets et repli

Le renouvellement d’un flux est prévu après 25 secondes (hors latence d’une lecture en cours), avec deux connexions par compte et huit par processus API. Une admission en excès renvoie 429/Retry-After : 5. Les compteurs sont en mémoire et libérés même si l’envoi ASGI échoue ; ils ne constituent pas une limite agrégée entre plusieurs processus ou serveurs. Le déploiement Compose actuel utilise un seul processus API.

Les lectures SQL s’exécutent dans un thread afin de ne pas bloquer la boucle asynchrone ou le worker. Chaque session de lecture PostgreSQL applique un `statement_timeout` local de deux secondes par instruction ; les délais de connexion/pool restent ceux du moteur existant. Aucune connexion SQL n’est conservée entre deux lectures de métadonnées. Le système utilise le PostgreSQL existant, sans nouvelle table, migration, Redis ou dépendance. Pour huit flux, les lectures et contrôles restent périodiques ; ce n’est pas un mécanisme PostgreSQL LISTEN/NOTIFY.

Le lecteur du navigateur traite les fragments UTF-8/CRLF, borne son tampon à 8 192 caractères, ignore les heartbeats et déduplique les révisions. Le signal d’annulation ferme la lecture lorsque la sélection change, que le composant disparaît ou que la mission se termine. La connexion initiale et l’attente de données ont des délais de 10 et 12 secondes. Le chargement des détails continue d’utiliser le client API partagé et ses limites existantes.

Les erreurs réseau provoquent au plus trois tentatives avant de rendre la main au suivi périodique. Les fermetures répétées et renouvellements immédiats sans progression ne créent pas de boucle infinie. Une erreur privée (401/403/404) vide les données ; une saturation 429 passe directement au repli. Les rotations normales après 25 secondes restent autorisées pendant toute une mission active.

Le repli est affiché explicitement dans l’interface et actualise l’état toutes les deux secondes, avec espacement progressif jusqu’à quinze secondes en cas d’erreurs et respect de Retry-After. Une sélection ne maintient pas simultanément un flux actif et le polling. Après un échec persistant du flux, une nouvelle sélection/actualisation manuelle peut le retenter. Une indisponibilité du suivi ne crée, ne relance et n’annule jamais une mission.

## Vérifications et périmètre de recette

Les suites backend vérifient authentification, isolation propriétaire, expiration/révocation pendant le flux, reprise par révision, changement d’étape, état terminal, quotas, libération des connexions et erreurs sans contenu sensible. Les suites frontend vérifient parsing fragmenté, renouvellement authentifié, déduplication, délais de reconnexion, repli, Retry-After, annulation et réponses tardives.

La recette HTTP `output/validation/mission_events_smoke.py` vise exclusivement Vite/API jetables sur les ports 61882/61881 et PostgreSQL 16 jetable sur 55439. Les états du worker sont des fixtures SQL contrôlées : cette recette prouve le transport, pas une nouvelle génération Ollama. Le premier événement a été observé en 0,078 seconde à travers Vite, puis les changements d’état, la reprise et la révocation ont été confirmés. Cette mesure ponctuelle n’est pas une garantie de latence.

La recette navigateur utilise `output/validation/mission_events_browser_fixture.py` dans cette même pile jetable. Connexion du compte de recette, indication « Suivi en direct connecté », apparition d’une étape sans rechargement, puis retrait des données privées après révocation ont été observés. Aucun compte de la base existante n’a été utilisé pour ces tests.

Sources du protocole : [SSE et format des événements — MDN](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events).
