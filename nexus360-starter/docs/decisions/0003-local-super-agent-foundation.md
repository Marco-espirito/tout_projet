# ADR 0003 — Socle Super Agent local sur le monolithe

Date : 2026-12-11. Statut : appliqué pour la première phase.

Le poste possède 16 Go de RAM et Ollama, avec qwen2.5:3b déjà installé. Le socle Identity est fonctionnel et doit rester la source de l'authentification, des permissions et des données. Le budget initial n'autorise aucun fournisseur payant obligatoire.

Décision : ajouter un module FastAPI, une table de missions et une file PostgreSQL, sans nouvelle infrastructure. Trois profils textuels partagent le modèle configuré côté serveur. Un verrou PostgreSQL conservé pendant l'inférence impose un seul calcul NEXUS, même avec plusieurs processus applicatifs. Les limites de contexte, génération, durée, sortie et admission sont explicites.

Le fournisseur utilise HTTPX, désormais dépendance de production, pour gérer délais et fermeture des flux sans SDK supplémentaire. L'URL est locale et fixe côté serveur, les redirections/proxy ambiant sont refusés et les métadonnées cloud sont vérifiées avant génération. La connexion Docker → Ollama Windows a été testée sans changer l'exposition réseau du daemon.

Un court appel réel direct à qwen2.5:3b a retourné NEXUS_LOCAL_OK en 16,12 secondes, avec 41 tokens d'entrée et 6 de sortie. Ce relevé confirme uniquement ce scénario sur l'état du poste observé ; il ne constitue pas une garantie de débit ou de mémoire pour toutes les missions.

LangGraph sera intégré en phase 2 avec une vraie décomposition, des dépendances et un contrôle qualité. Redis, Qdrant et Tailwind ne sont pas nécessaires à cette première mission ; préserver le CSS et PostgreSQL réduit les changements sans retarder la capacité demandée.

Limites : registre initial défini dans le code, aucune action externe, pas de mémoire conversationnelle ni de RAG. Les clients Ollama extérieurs ne sont pas couverts par le verrou NEXUS. Les sorties restent non fiables et ne peuvent pas modifier les permissions. Une annulation reste coopérative et ne prouve pas l'arrêt immédiat du calcul dans le daemon.

Références : [API Ollama](https://docs.ollama.com/api/introduction), [paramètres de génération](https://docs.ollama.com/api/generate), [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview).
