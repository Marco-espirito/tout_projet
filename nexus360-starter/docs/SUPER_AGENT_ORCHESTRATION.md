# Collaboration textuelle locale — première livraison de la phase 2

Le mode **Collaboration** exécute un vrai graphe LangGraph dans le worker existant. Il utilise Ollama et le modèle local partagé ; aucune instance de modèle par profil, aucun nouveau service et aucun outil externe.

## Parcours

```mermaid
flowchart LR
  P[Super Agent : plan JSON validé] --> T1[Developer : sous-tâche t1]
  T1 --> T2[Developer : t2 si prévue]
  T2 --> Q[Quality Control : relecture]
  Q -->|Approuvé par le modèle| S[Super Agent : synthèse]
  Q -->|Une correction autorisée| C[Developer : correction consolidée]
  C --> Q2[Quality Control : seconde relecture]
  Q2 -->|Approuvé par le modèle| S
  Q2 -->|Refus| F[Échec explicite sans synthèse validée]
```

Le graphe est défini par le serveur. Le modèle propose une ou deux consignes courtes pour le profil Developer. Les identifiants sont `t1`, puis éventuellement `t2` ; les dépendances admises sont `[]`, puis `["t1"]`. Les profils, champs supplémentaires, boucles, identifiants dupliqués ou dépendances arbitraires sont refusés avant toute sous-tâche. Le plan est une donnée non fiable validée par Pydantic, jamais du code ou une configuration LangGraph désérialisée.

Les générations sont réelles, séquentielles et passent toutes par le même fournisseur. Un refus qualité peut entraîner une seule correction du résultat final consolidé, puis une seconde relecture. Un refus persistant échoue avec `quality_rejected`, sans prétendre avoir obtenu un résultat validé. La relecture est celle d’un modèle, sans garantie de vérité ni exécution de tests. La synthèse n’est pas soumise à une relecture supplémentaire.

## Budgets et contexte

- Mode simple conservé par défaut : demandes jusqu’à 6 000 caractères, comportement existant.
- Collaboration : profil Super Agent obligatoire, demande jusqu’à 1 200 caractères, deux sous-tâches au maximum.
- Sept appels d’inférence maximum, une seule correction, limite LangGraph de dix super-étapes ; aucun retry automatique de modèle.
- Le délai de 180 secondes couvre **tout** le graphe, diagnostic inclus, et non chaque génération. Le modèle local peut dépasser ce délai sur une demande complexe ; le résultat est alors un échec explicite.
- Chaque appel conserve le contexte de 2 048 tokens, la limite générale de 384 tokens et les limites réseau existantes. Les plafonds par étape sont plus courts : plan 256, traitement 128, relecture 128, correction 160, synthèse 160 tokens. Le budget de sortie demandé est au plus 1 088 tokens pour sept appels. Le fournisseur reçoit les schémas JSON serveur pour plan et relecture, avec température nulle pour ces sorties structurées.
- Les consignes de sous-tâches sont limitées à 120 caractères. Les résultats précédents sont transmis par extraits de 950 caractères, marqués si tronqués. Leur contenu complet reste disponible dans l’historique privé ; une relecture d’extraits ne garantit pas la vérification exhaustive du contenu. La tokenisation peut tronquer davantage selon le modèle.

## Stockage et API

La migration additive **0009** ajoute `execution_mode` aux missions, avec `single` pour toutes les missions historiques, et la table `super_agent_steps`. Elle n’altère ni comptes, ni organisations, ni historique de missions ou d’audit.

Chaque étape conserve sa position, phase, profil, identifiant de sous-tâche, consigne réellement transmise, résultat, état et dates. Le plan JSON contient les dépendances validées. Un résultat structurellement invalide peut être conservé dans une étape en échec pour diagnostic privé, sans être exécuté. Les étapes ne sont pas des événements d’audit techniques : leur contenu privé ne doit jamais être copié dans ces événements ou les logs.

```json
{"prompt":"Prépare un plan SQL et un exercice lié.","agent_key":"super_agent","execution_mode":"orchestrated"}
```

`POST /api/v1/super-agent/missions` accepte ce contrat et garde les protections session/CSRF. `GET /api/v1/super-agent/missions/{id}/steps` renvoie au plus sept étapes, dans l’ordre, après vérification du propriétaire. Un autre compte reçoit 404, un visiteur anonyme 401. Ni outils, ni permissions, ni graphe arbitraire, ni URL ou modèle ne sont acceptés dans la requête.

L’interface charge les étapes lors de la sélection et des actualisations des missions actives. Les réponses tardives d’une ancienne sélection sont ignorées ; une perte d’accès vide les données privées. Le suivi utilise désormais [SSE privé](MISSION_EVENTS.md) et un repli explicite sur le polling si le flux est indisponible. Une erreur de lecture des étapes est affichée explicitement, sans inventer leur état.

## Annulation, erreurs et confidentialité

L’annulation est contrôlée entre les nœuds et pendant les lectures réseau, toutes les 250 ms environ. Une demande confirmée en base prime sur la publication du résultat final. Les étapes déjà terminées restent consultables ; une étape en cours devient annulée. La fermeture du flux ne garantit pas l’arrêt immédiat du calcul Ollama.

Un arrêt du worker marque la mission et l’étape en cours comme interrompues/en échec. La reprise du verrou global détecte aussi les étapes abandonnées et ne rejoue pas automatiquement la mission. La file en attente reste conservée. Une [reprise explicite depuis les étapes vérifiées](MISSION_RESUME.md) est désormais disponible pour les collaborations compatibles : elle crée une continuation liée, sans réécrire l’interruption ni rejouer les étapes confirmées. La reprise n’est pas automatique.

Les générations intermédiaires demandent à Ollama de conserver le même modèle chargé pendant 30 secondes entre les étapes ; la synthèse demande son déchargement avec `keep_alive: 0`. En cas d’échec ou d’annulation avant la synthèse, le modèle peut rester chargé jusqu’à expiration de ces 30 secondes. Aucun second modèle n’est chargé.

Le verrou PostgreSQL exclusif reste acquis pour toute la collaboration. Il s’applique aux workers partageant la même base, pas aux autres clients Ollama ni à une base de recette distincte. Les traces LangSmith sont explicitement désactivées autour du graphe, même si les variables de traçage de l’environnement sont actives. Aucun service cloud ni clé payante n’est requis.

Les événements d’audit conservent uniquement les identifiants et états autorisés de création, annulation et fin de mission. La liste des outils reste vide. Ce mode ne recherche pas sur Internet, ne modifie aucun fichier, ne lance aucun test de code et n’envoie aucun message.

## Validation

Les suites automatiques utilisent des réponses de fournisseur contrôlées et vérifient le vrai graphe, les dépendances, le refus des plans invalides, la correction bornée, la confidentialité, l’annulation, les étapes abandonnées et les migrations.

L’essai manuel avec le vrai modèle est exclu de la découverte automatique. Démarrer exclusivement un PostgreSQL jetable sur le port local 55439, puis depuis la racine :

```powershell
$env:PYTHONPATH='backend'
$env:NEXUS_TEST_DATABASE_URL='postgresql+psycopg://postgres@127.0.0.1:55439/postgres'
.\.venv\Scripts\python.exe -m pytest backend/tests/manual_ollama_orchestration.py -q -s
```

La fixture crée un schéma aléatoire et le supprime ensuite. Le test utilise de vrais appels HTTP Ollama dans le worker `run_once`, et des requêtes FastAPI via TestClient ; il ne constitue pas un test navigateur ou d’un worker Docker en arrière-plan. Ne jamais diriger cette URL vers la base existante. Les résultats effectivement observés sont consignés dans `SUPER_AGENT_AUDIT.md` et `CHANGELOG.md`.

Références : [API Graph LangGraph](https://docs.langchain.com/oss/python/langgraph/graph-api), [sorties structurées Ollama](https://docs.ollama.com/capabilities/structured-outputs).
