# Reprise contrôlée des missions interrompues

Le propriétaire peut reprendre une **collaboration compatible**, terminée en échec avec le code `interrupted`, lorsqu’un préfixe d’étapes réussies est disponible. La reprise crée une nouvelle mission privée liée à la source ; elle ne réécrit ni ses étapes, ni son erreur, ni son résultat. Les missions annulées, simples, refusées par le contrôle qualité ou terminées sur une autre erreur ne sont pas automatiquement relancées.

## Utilisation

Sélectionner la mission interrompue, puis **Reprendre depuis les étapes terminées**. La nouvelle exécution porte le repère **Reprise 1/2** ou **2/2**. Ses étapes réutilisées sont explicitement marquées ; **Voir l’exécution d’origine** permet de consulter la source. Les dates conservées sur une étape réutilisée correspondent à sa génération d’origine, pas à un nouvel appel.

Un préfixe est réutilisable seulement s’il commence au plan, si les positions sont consécutives, et si toutes ses étapes ont un résultat non vide et une date de fin. Une unique étape en échec peut le suivre ; son résultat n’est pas repris. Si le plan n’a pas été confirmé avant l’interruption, aucune reprise de ce type n’est proposée : une nouvelle mission complète reste nécessaire.

La mission en cours d’interruption doit d’abord avoir atteint l’état confirmé `failed/interrupted`. Aucun bouton ne reprend un worker encore actif ou une annulation en attente. L’arrêt du navigateur ou du flux SSE ne constitue pas un arrêt du calcul.

## Point de reprise SQL et compatibilité

Le point de reprise repose sur les étapes SQL déjà persistées. Le graphe LangGraph fixe est reconstruit et traversé avec ces résultats, **sans appel au modèle pour les étapes réutilisées**. Le serveur compare phase, profil, sous-tâche et consigne exacte, et revalide les JSON du plan et des relectures avant de poursuivre. Les décisions déjà confirmées, notamment une correction qualité déjà consommée, sont ainsi reconstituées. Aucun graphe, état sérialisé ou outil fourni par le navigateur n’est exécuté.

Ce mécanisme n’utilise pas un checkpointer natif LangGraph et ne reprend pas une génération token par token. Il fonctionne pour le graphe textuel borné actuel. Un futur nœud disposant d’un outil ou d’un effet externe exigera un autre contrat d’idempotence et une approbation liée à l’action exacte.

Les nouvelles collaborations enregistrent une empreinte serveur du contrat : version du workflow, nom de modèle configuré, profils système, schémas de plan/relecture et budgets. Elle doit correspondre à la configuration actuelle. Les consignes exactes restent vérifiées en plus de cette empreinte. La version du contrat doit être mise à jour si les sémantiques du graphe changent. L’empreinte ne prouve pas l’identité des poids derrière un nom de modèle Ollama.

Les données historiques ne reçoivent **aucune empreinte attribuée rétroactivement**. Elles restent lisibles et les anciennes missions en file peuvent terminer normalement ; les missions sans ce contrat vérifiable ne sont pas présentées comme reprenables. Les changements de modèle, profils ou budgets peuvent rendre une reprise incompatible. Le serveur refuse alors l’opération plutôt que mélanger silencieusement les configurations.

## Idempotence, ressources et limites

- Une source admet au plus une continuation, garantie par un index unique et le verrou d’admission PostgreSQL. Deux demandes concurrentes retrouvent la même mission ; une réponse réseau perdue ne justifie pas une nouvelle génération sur une autre continuation de cette source.
- Deux reprises maximum par chaîne. Chaque tentative garde le délai de 180 secondes et les limites de contexte/sortie existantes. Le graphe reste limité à sept positions et une seule correction qualité au total logique, y compris les résultats réutilisés.
- Chaque reprise recommence au plus la génération qui n’avait pas été confirmée avant l’interruption. Pour ce graphe linéaire et deux reprises, le nombre de tentatives de génération est au plus neuf sur la chaîne (sept positions plus deux répétitions possibles). Un emplacement réservé avant l’appel peut ne pas avoir effectivement contacté Ollama.
- Le délai est par tentative, donc jusqu’à trois budgets de 180 secondes sur une chaîne, hors attente dans la file et limites du calcul Ollama déjà documentées. Les quotas restent cinq missions en attente/actives par compte et vingt au total. Une continuation entre en fin de file comme toute nouvelle mission et garde le verrou d’inférence unique.
- Les compteurs de tokens d’une continuation concernent uniquement ses nouveaux appels. Une reprise ne faisant que récupérer un résultat déjà confirmé peut se terminer avec zéro nouvel appel et zéro token nouveau, même si Ollama est indisponible. Le worker doit rester activé.
- Il n’existe pas de garantie « exactly once » côté calcul : une génération reçue mais non confirmée en base peut être redemandée. Un calcul Ollama peut aussi persister brièvement après la fermeture d’un flux. Seules les étapes confirmées et compatibles sont dispensées d’un nouvel appel.
- Aucun retry automatique au redémarrage : l’interruption reste un échec explicite jusqu’à l’action du propriétaire. Une nouvelle interruption d’une continuation peut être reprise dans la limite de profondeur. Les autres échecs nécessitent une nouvelle mission plutôt qu’une boucle de récupération.

## API et transactions

`POST /api/v1/super-agent/missions/{source_id}/resume`, protégé par session, propriétaire et `X-Nexus-Request: 1`. Le corps est absent ou `{}` ; les champs supplémentaires sont refusés. Aucun modèle, prompt, permission ou checkpoint client ne peut remplacer la source.

Réponses : 201 pour une nouvelle continuation, 200 pour celle déjà créée, 404 hors propriétaire ou source absente, 409 pour une source incompatible/limite atteinte, 429/Retry-After si la file est pleine, 503 si un nouvel appel nécessite un fournisseur indisponible. Les demandes répétées retrouvent une continuation déjà existante sans nouvelle admission, même si la file est devenue pleine ou si le fournisseur est ensuite indisponible.

La validation de graphe et le diagnostic fournisseur sont effectués sans conserver de verrou SQL pendant l’attente réseau. Avant admission, le serveur relit et verrouille la source, recontrôle ses métadonnées et le préfixe, puis copie les résultats et écrit l’événement allowlisté `ai.mission.create` dans la même transaction. Une panne de l’audit annule cette admission et ses copies. La filiation privée explique cette création ; aucun prompt, résultat ou checkpoint n’entre dans l’audit technique.

Le worker revérifie le contrat et les résultats copiés avant tout nouvel appel. La sélection, le lancement et l’annulation de la continuation utilisent les routes et le suivi SSE existants. Une annulation de la continuation ne modifie pas sa source. Une répétition de la demande d’origine ne réactive pas une continuation annulée ou déjà terminée.

## Migration et historique

La migration additive **0010** ajoute `resume_of_id`, `resume_depth`, `workflow_signature` aux missions et `reused_from_step_id` aux étapes. Les anciens enregistrements restent sans provenance et sans empreinte, profondeur zéro. Les identifiants de provenance sont opaques, sans clé étrangère susceptible d’effacer cette trace lors de la suppression d’une source ; ils ne donnent aucun accès à ses données. Les copies restent privées au même propriétaire et ont leur propre historique.

La migration SQLite n’utilise aucune recréation de la table des missions, qui provoquerait une cascade sur les étapes existantes avec les clés étrangères activées. PostgreSQL conserve également ses données et migrations antérieures. Les tests de migration insèrent des missions/étapes et espaces sans propriétaire avant la mise à niveau et vérifient leur conservation.

## Validation

`backend/tests/test_mission_resume.py` utilise un fournisseur contrôlé et annule réellement la tâche du worker après les générations voulues. Il couvre les points d’arrêt, la déduplication concurrente PostgreSQL, les quotas, la profondeur, les accès privés, les contrats modifiés, le budget de correction, le rollback d’audit et les migrations.

L’essai manuel `backend/tests/manual_ollama_resume.py`, exclu de la découverte automatique, utilise de vrais appels Ollama sur PostgreSQL jetable local au port 55439. Il interrompt le worker après deux résultats réels, demande la continuation puis vérifie la réutilisation et les appels supplémentaires. Aucune valeur de connexion ni texte généré n’est imprimé. Les résultats effectivement observés sont consignés dans `SUPER_AGENT_AUDIT.md` et `CHANGELOG.md`.

```powershell
$env:PYTHONPATH='backend'
$env:NEXUS_TEST_DATABASE_URL='postgresql+psycopg://postgres@127.0.0.1:55439/postgres'
.\.venv\Scripts\python.exe -m pytest backend/tests/manual_ollama_resume.py -q -s
```

Cette URL ne doit jamais désigner la base existante. Les recettes UI éventuelles utilisent des états contrôlés explicitement étiquetés ; elles ne constituent pas une génération réelle par le modèle.
