# SUPER AGENT — avancement et priorités

Référence : audit du 11 décembre 2026 dans `docs/SUPER_AGENT_AUDIT.md`. Le plan Identity historique reste dans `docs/ROADMAP.md`. Les phases ci-dessous remplacent les estimations de délais par des critères de validation vérifiables.

## Phase 1 — Socle local et première mission (priorité P0, socle valide le 12 decembre 2026)

- [x] Auditer l'existant et conserver le monolithe FastAPI/React/PostgreSQL.
- [x] Reprendre la validation SQLite/frontend du journal d'audit v0.4.2 interrompue précédemment.
- [x] Inspecter le poste : 16 Go, 12 processeurs logiques, GPU Intel Iris Xe, Ollama présent et Qwen 2.5 3B téléchargé.
- [x] Valider les migrations Identity et audit sur PostgreSQL isolé.
- [x] Ajouter le diagnostic Ollama réel, sans chargement automatique de modèle.
- [x] Ajouter un registre serveur de trois profils textuels : Super Agent, Developer et Quality Control. Aucun outil externe à ce stade.
- [x] Persister les missions privées, états, résultats et erreurs avec une migration additive.
- [x] Ajouter une file SQL bornée et un seul calcul partagé, avec verrou PostgreSQL inter-processus.
- [x] Ajouter les délais, budgets, annulation coopérative et récupération après interruption.
- [x] Ajouter l'interface : demande, diagnostic, profil, file/historique, résultat et annulation.
- [x] Tester isolation, quotas, indisponibilité, modèle distant refusé, concurrence et migrations.
- [x] Exécuter une véritable mission sur Ollama et documenter le résultat, le temps et les limites observées.
- [x] Mettre à jour le site local après sauvegarde, sans toucher au volume pour les tests.

Critère de sortie : un utilisateur connecté soumet un texte, voit sa mission passer par la file puis obtient une réponse réelle d'Ollama, ou une erreur explicite. Les autres comptes ne peuvent accéder ni à la demande ni au résultat. Le socle Identity reste utilisable quand Ollama est arrêté.

## Phase 2 — Orchestration sous supervision (P1)

- [x] Introduire un vrai graphe LangGraph de planification, traitement, relecture et synthèse.
- [x] Persister le plan JSON, les sous-tâches et leurs dépendances validées, les consignes, résultats, états et dates des étapes (migration 0009).
- [x] Faire collaborer trois profils textuels sur le modèle Ollama partagé ; deux sous-tâches maximum, séquentielles, aucune action externe.
- [x] Borner à sept générations et une seule correction ; conserver un délai global de 180 secondes et refuser les plans ou avis qualité invalides.
- [x] Afficher les étapes privées et gérer annulation, arrêt du worker et étapes abandonnées sans rejouer silencieusement les appels.
- [x] Valider une mission réelle (cinq étapes, 137,36 s), mettre le site à jour après sauvegarde, vérifier la session existante et le sélecteur Collaboration dans le navigateur.
- [x] Ajouter une reprise explicite à partir d’étapes SQL compatibles : continuation privée unique, préfixe vérifié, provenance, deux reprises maximum et correction qualité non réinitialisée. Les anciens enregistrements sans contrat ne sont pas déclarés reprenables ; validation réelle et déploiement consignés dans l’audit.
- [x] Ajouter SSE authentifié avec revalidation d’accès, reprise depuis l’état courant, déconnexion et repli périodique explicite. Recette HTTP/Vite et navigateur sur pile jetable ; pas de journal exhaustif des transitions.

Critère : une mission est décomposée, les dépendances sont respectées, le contrôle qualité peut demander une correction bornée et le résultat indique quelles étapes ont réellement été exécutées.

## Phase 3 — Outils et agents spécialisés (P1)

- [x] Registre de propositions autorisées par profil, validation humaine de chaque effet, refus et annulation de l’archive, livraison locale idempotente et reprise après perte du reçu. [Utilisation et garanties](docs/decisions/0014-archive-local.md).


- [x] Le Super Agent en mode simple peut proposer un aperçu privé de rapport. Le worker valide le contrat et enregistre la proposition avec la fin de mission. Le propriétaire décide dans la supervision. Voir [ADR 0013](docs/decisions/0013-agent-report-proposal.md).

- [x] Introduire un registre distinct réservé aux actions humaines : `mission.report`, prévisualisation exacte, validation expirante, création SQL idempotente et téléchargement privé borné. Les profils restent sans outil ; permissions d’outils par profil à développer séparément.
- Développer d'abord Research, Data, Developer, Security et Quality Control sur des périmètres autorisés.
- [x] Importer manuellement des documents texte .txt/.md UTF-8, avec taille bornée, provenance, brouillon et confirmation ; retrouver des extraits privés pour les missions. Voir `docs/TEXT_DOCUMENTS.md`. Les rapports Markdown approuvés restent à stockage limité.
- [x] Recherche Internet ciblée sur Wikipédia FR/EN, consultation et import de pages, analyse documentaire locale, OCR, fragments et vérification textuelle des citations. [Périmètre validé](docs/decisions/0015-recherche-documents.md).
- [x] Recherche multisite, import HTTPS contrôlé et analyse locale d’une affirmation sur les extraits confirmés. [Fonctionnement et limites](docs/decisions/0016-web-verification.md).
- Évaluer sur un corpus plus large les décisions de vérification et les synthèses de documents longs.
- [x] [Atelier JavaScript local](docs/decisions/0017-atelier-javascript.md) avec proposition Developer, diff, accord exact, tests JSON isolés et exports manuels.
- [ ] Avant extension, auditer le confinement, tester le parcours graphique et définir la rétention des résultats. Étudier séparément Python et les projets multifichiers sans montage du dépôt.
- [x] Valider ce mécanisme pour un document interne sans effet externe. [Contrats et limites](docs/PRIVATE_WORKBENCH.md). Son extension aux services externes reste à concevoir et tester avant activation.

Critère : les outils refusent les actions hors périmètre et une approbation ne peut être remplacée par une consigne du modèle ou d'un document.

## Phase 4 — Mémoire persistante et RAG (P2)

- [x] Sélectionner des passages lexicaux pertinents plutôt que le début systématique des notes ; partager le sélecteur aperçu/contexte et figer les positions Unicode pour les nouvelles missions, sans réécriture des historiques. Ce n’est pas une recherche sémantique ni un index durable de fragments.

- [x] Ajouter des notes privées en brouillon, confirmation de version, modification retirant la confirmation, archivage/restauration, provenance et quotas. Réutiliser explicitement deux extraits confirmés par recherche lexicale ; conserver le contexte original lors d’une reprise. Pas de conversation automatiquement mémorisée ni de recherche sémantique.
- Définir purge, rétention, suppression et chiffrement au repos ; étendre l’import texte aux pièces complexes seulement après leurs contrôles de contenu. Les originaux ne sont pas stockés actuellement.
- Commencer par PostgreSQL ; ajouter pgvector si le besoin de recherche sémantique est validé. Qdrant reste une alternative, sans double stockage prématuré.
- Séparer mémoires individuelles, d'équipe et partagées, avec autorisation vérifiée à chaque récupération.
- Traiter chaque document récupéré comme contenu non fiable, avec sources et mécanismes de rectification.

Critère : aucun résultat de recherche ne révèle les données d'un autre compte ou tenant ; les citations pointent vers des sources réellement stockées.

## Phase 5 — Supervision et intégrations (P2)

- [x] Ajouter un historique privé paginé et filtrable par état/profil/mode/dates, résumés légers et détails ouverts à la demande. Curseurs signés liés au propriétaire/filtres, limites serveur et navigateur ; accès aux anciennes exécutions sans nouvelle génération.

- [x] Afficher CPU/RSS du processus, mémoire/plafonds cgroup et file globale, avec relevé daté et erreurs explicites. La RAM de Windows et d’Ollama reste non mesurée.
- [x] Ajouter un centre de supervision personnel daté : missions à suivre, brouillons, documents conservés, accords par état et prévisualisation/validation/refus réutilisant les protections existantes. Navigation vers la mission et suppression des réponses tardives au changement de filtre/compte. Voir `docs/SUPERVISION_CENTER.md`.
- Développer notifications persistantes/acquittables, rappels, vue des collaborations et configuration versionnée des agents avec activation humaine.
- Intégrer progressivement Nexus Security, Eden Talents, CareerPilot et GeoNews via leurs interfaces existantes après audit de chaque projet.
- Intégrer n8n seulement pour des flux précis ; Redis si les mesures de file ou la distribution le justifient.

## Phase 6 — Fiabilité et préparation commerciale (P3)

- Terminer vérification e-mail, récupération, MFA, équipes, quotas par organisation et politiques de rétention.
- [x] Restaurer intégralement la sauvegarde locale pré-0011 dans un PostgreSQL jetable sans port réseau, comparer révision et comptes/espaces/missions/audit. Historique de reprise et concurrence SQL testés séparément.
- Étendre les essais de saturation, panne infrastructure, sauvegarde automatisée et plusieurs workers ; définir un plan de reprise exploitable avant production.
- [x] Préparer une CI sans secret du projet : backend SQLite/PostgreSQL jetable, frontend et compilation, actions officielles figées sur SHA, droits en lecture et délais. Fichier validé localement ; exécution GitHub non réalisée car aucun push. Voir `docs/CI.md`.
- Verrouiller les dépendances et images, ajouter SCA/SAST, scans de secrets, SBOM et observabilité complémentaire.
- Préparer isolation de production, TLS, droits SQL réduits, facturation et accès multi-tenant avant toute commercialisation.
- Ajouter voix et mobile après stabilisation des permissions et des contrats API.

Hors du premier MVP : agents autonomes avec shell, envoi de candidatures, paiements, e-mails, auto-modification des permissions, RAG, graphes sans exécution réelle, vingt agents présentés comme opérationnels et services payants obligatoires.

## Catalogue cible des profils spécialisés

- Technique : Developer (profil textuel initial), Security/Nexus Security, Testing, DevOps (outils à développer).
- Data : Data Engineer, Data Analyst, Scraping, Research (à développer avec sources, permissions et limites).
- Business : Career, Marketing, Finance, Business Intelligence (à développer ; aucune candidature ni transaction automatisée dans cette phase).
- Personnel et création : Personal Assistant, Content Creator, GeoNews, Learning (à développer).
- Supervision : Quality Control (profil textuel initial), Memory, Resource Manager, Agent Builder (capacités de supervision et activation à développer).

Le Super Agent central dispose désormais d’un mode de collaboration textuelle bornée avec Developer et Quality Control. L’existence d'un nom dans ce catalogue ne signifie pas que ses outils ou sa collaboration autonome sont opérationnels.
