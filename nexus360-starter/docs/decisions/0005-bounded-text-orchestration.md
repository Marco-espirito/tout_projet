# 0005 — Graphe local borné dans le worker existant

Statut : adopté, 12 décembre 2026.

Le socle dispose déjà de missions privées, quotas, annulation et verrou PostgreSQL couvrant l’inférence. Ajouter des services, Redis ou un modèle par agent n’est pas nécessaire pour une première collaboration sur 16 Go.

Le mode optionnel `orchestrated` utilise LangGraph 1.3.3, un plan JSON strict, une chaîne d’une ou deux sous-tâches Developer, une relecture Quality Control, une seule correction éventuelle et une synthèse Super Agent. Le serveur fixe les profils et les transitions. Les dépendances doivent désigner uniquement la sous-tâche précédente ; le modèle ne choisit ni outils, ni URL, ni permissions.

Sept générations maximum et 180 secondes pour toute la mission conservent un budget local explicite. Les résultats précédents sont fournis par extraits marqués afin de limiter le contexte. Les détails d’exécution sont privés et persistants ; seuls des identifiants et états autorisés entrent dans l’audit technique. Les traces LangSmith sont désactivées explicitement.

La migration 0009 est additive et conserve les missions historiques en mode simple. Un arrêt ne reprend pas silencieusement le graphe : l’étape abandonnée échoue, la file reste intacte, et aucun résultat n’est annoncé sans exécution. Les checkpoints, SSE, outils et approbations d’actions sont des livraisons ultérieures distinctes.

Références et limites : [orchestration](../SUPER_AGENT_ORCHESTRATION.md), [Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api), [sorties structurées](https://docs.ollama.com/capabilities/structured-outputs).
