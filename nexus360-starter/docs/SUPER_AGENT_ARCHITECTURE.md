# Super Agent — architecture locale

## Réutilisation du socle

Le Super Agent est un module du monolithe existant, avec les mêmes comptes, cookies, protections CSRF, base PostgreSQL et journaux d'audit. Le navigateur appelle uniquement FastAPI via le proxy Vite. Aucun secret ni accès direct à Ollama n'est envoyé au navigateur.

```mermaid
flowchart LR
  UI[React : demande et historique privé] --> API[FastAPI : session et propriétaire]
  API --> Queue[(PostgreSQL : missions et file bornée)]
  API --> Audit[(Audit : identifiants et actions)]
  Queue --> Worker[Worker : un verrou global NEXUS]
  Profiles[Profils textuels serveur] --> Worker
  Worker --> Ollama[Ollama Windows : Qwen partagé]
  Ollama --> Worker
  Worker --> Queue
  Worker --> Audit
```

Depuis la phase 2, le mode optionnel Collaboration les coordonne dans un vrai graphe borné ; voir [SUPER_AGENT_ORCHESTRATION.md](SUPER_AGENT_ORCHESTRATION.md). Trois profils sont disponibles : Super Agent pour analyser et proposer un plan, Developer pour examiner le code fourni et Quality Control pour relire un contenu fourni. Ils ne sont pas trois modèles et n'ont aucun outil. Le registre initial est défini dans le code ; le registre dynamique et Agent Builder avec activation humaine sont prévus ultérieurement.

## API et données

Préfixe `/api/v1/super-agent` ; authentification obligatoire sur toutes les routes :

| Route | Fonction |
| --- | --- |
| GET /status | Diagnostic réel du fournisseur, modèle configuré, limites et compteurs agrégés de file |
| GET /agents | Profils serveur et capacités textuelles, outils vides |
| POST /missions | Demande bornée et profil autorisé, admission en file après vérification d'Ollama |
| GET /missions?limit=20 | Dernières missions du compte, limite maximale 50 |
| GET /missions/{id}/events | Flux SSE privé de changements d’état, avec reprise de l’état courant |
| GET /missions/{id}/steps | Étapes privées et ordonnées du propriétaire (mode collaboration) |
| GET /missions/{id} | Demande, état et résultat du propriétaire |
| POST /missions/{id}/resume | Continuation privée et idempotente depuis un préfixe compatible |
| POST /missions/{id}/cancel | Annulation idempotente ou demande d'annulation coopérative |

Les mutations conservent `X-Nexus-Request: 1`. Un identifiant appartenant à un autre compte produit 404. Le modèle est choisi côté serveur ; le corps de mission ne peut définir ni URL, ni modèle, ni permissions, ni outil.

La table `super_agent_missions` contient le propriétaire, le profil, le modèle fixé à la création, le prompt, l'état, le résultat, un code d'erreur borné, les dates, la corrélation et les comptages de tokens lorsqu'Ollama les fournit. La migration 0007 ajoute cette table et étend la contrainte des actions d'audit sans modifier 0006. Les événements d'audit ne contiennent ni prompts ni réponses.

## Ressources et file

- Une seule inférence NEXUS simultanée, tous profils confondus.
- Cinq missions en attente ou actives par compte et vingt au total. Refus 429 avec Retry-After si la file est pleine.
- Contexte de 2 048 tokens, génération limitée à 384 tokens, prompt de 6 000 caractères maximum, sortie de 32 000 caractères maximum et réponse réseau bornée.
- Délai total de 180 secondes et délais de connexion/lecture ; ces limites ne garantissent pas qu'une demande très longue tienne intégralement dans le contexte du modèle.
- En mode simple, déchargement demandé après la génération avec `keep_alive: 0`. En collaboration, conservation bornée à 30 secondes entre les étapes, puis déchargement demandé à la synthèse. Les autres clients Ollama restent hors du contrôle de cette application.
- Le backend Docker est limité à 768 Mio / 2 CPU et le frontend à 384 Mio / 1 CPU. Ollama reste un processus Windows ; ces limites ne plafonnent pas sa mémoire.

L'admission utilise un verrou transactionnel PostgreSQL pour compter et insérer sans dépasser les quotas entre processus. Le worker conserve un verrou de session PostgreSQL sur une connexion dédiée pendant la génération. Une autre instance NEXUS partageant la même base attend son tour. Ce verrou ne contrôle pas les requêtes provenant de n8n ou d'un autre client Ollama.

Le worker utilise des sessions SQLAlchemy séparées pour ses opérations de base. Une mission interrompue est détectée lors de la reprise du verrou exclusif et reçoit une erreur explicite plutôt qu'un faux résultat. Les erreurs ne provoquent pas de tentatives de génération illimitées.

## Sécurité du fournisseur

`NEXUS_OLLAMA_URL` est défini côté serveur et limité à localhost, 127.0.0.1, ::1 ou host.docker.internal en HTTP local, sans identifiant, chemin arbitraire, requête ni fragment. Les redirections et le proxy de l'environnement sont désactivés. Le modèle configuré doit être réellement installé et local ; les marqueurs cloud et les métadonnées remote_host/remote_model sont refusés.

Le module ne tire aucun modèle, ne contacte aucun fournisseur payant et n'exécute jamais le texte retourné. L'absence d'Ollama désactive les nouvelles missions, mais laisse disponibles les fonctions Identity et l'historique déjà enregistré.

## Interface et étapes suivantes

Le panneau connecté montre les diagnostics réellement obtenus, une demande textuelle, la mission sélectionnée, son résultat et l'historique personnel. Le suivi [SSE privé](MISSION_EVENTS.md) se limite à la mission active sélectionnée, avec arrêt aux états terminaux ou au démontage, et repli périodique explicite en cas de panne du flux. Les réponses tardives ne doivent pas réafficher le résultat d'un autre compte ou d'une ancienne sélection.

Le résultat est du texte échappé par React. Il ne prouve ni vérification de sources, ni exécution de tests, ni action externe. L'interface qualifie explicitement les profils de textuels.

Les notes privées confirmées, leurs extraits figés et l’export Markdown approuvé par l’utilisateur sont décrits dans [PRIVATE_WORKBENCH.md](PRIVATE_WORKBENCH.md). Ils utilisent PostgreSQL existant, un registre applicatif réservé à l’humain et des transactions d’audit atomiques. Les profils restent sans outils. Le moniteur ne mesure que le processus backend et son cgroup.

La conversation avec mémoire automatique, la recherche Internet, le RAG sémantique, les outils des agents, la sandbox et les intégrations métier restent dans `ROADMAP.md`.

La reprise contrôlée et ses restrictions sur les anciens enregistrements sont décrites dans [MISSION_RESUME.md](MISSION_RESUME.md), avec la migration additive 0010 et la décision 0007.

L’import humain de documents texte réutilise la mémoire confirmée, sans outil d’agent ni parseur externe. Migration 0012 pour la provenance, choix explicite d’un fichier UTF-8 dans le navigateur, validation serveur, brouillon et extraits privés figés : [TEXT_DOCUMENTS.md](TEXT_DOCUMENTS.md), ADR 0009. Les originaux et formats complexes ne sont pas stockés/interprétés.

La sélection de passages utilise une fenêtre lexicale bornée, partagée entre aperçu et contexte. Positions et version sont figées dans le JSON existant, sans nouveau moteur, modèle ou migration. Les sources historiques et continuations restent inchangées : [MEMORY_PASSAGES.md](MEMORY_PASSAGES.md), ADR 0010.

Le centre personnel de supervision calcule des relevés privés depuis les tables existantes, avec une liste légère d’accords et un composant d’examen partagé avec les missions. Actualisation visible toutes les quinze secondes, sans nouveau flux, modèle ou notification persistante. L’expiration est dérivée, les écritures restent dans les services d’approbation existants : [SUPERVISION_CENTER.md](SUPERVISION_CENTER.md), ADR 0011. Schéma toujours 0012.

L’historique privé filtre état/profil/mode/dates et parcourt des résumés avec une pagination par création/UUID. Le préchargement historique intégral du contrôleur de détail est désactivé dans la nouvelle interface, sans casser l’ancien endpoint. Signature de curseurs partagée avec l’audit, domaines séparés et compatibilité conservée ; aucune migration : [MISSION_HISTORY.md](MISSION_HISTORY.md), ADR 0012.
