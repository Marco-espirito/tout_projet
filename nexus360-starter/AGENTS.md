# Instructions permanentes — NEXUS 360

- Reprendre le monolithe modulaire existant : React/TypeScript/Vite, FastAPI/SQLAlchemy/Alembic, PostgreSQL 16. Ne pas repartir de zéro ni introduire des microservices sans besoin démontré.
- Utiliser une branche dédiée (`codex/…` par défaut). Préserver les modifications locales. Ne pas pousser directement sur main sans accord explicite.
- Ne jamais supprimer le volume PostgreSQL, exécuter `docker compose down -v` ou modifier la base existante pour des tests. Utiliser une instance jetable et des schémas isolés.
- Préserver les migrations historiques et les espaces sans propriétaire. Ne pas attribuer automatiquement les données historiques au premier compte.
- Ne pas afficher, commiter ou journaliser secrets de `.env`, mots de passe, cookies, jetons et sauvegardes. Vérifier le contenu destiné à Git avant un commit.
- Conserver Argon2id, les cookies HttpOnly/SameSite Strict et l'en-tête CSRF `X-Nexus-Request: 1`. Contrôler les permissions et l'organisation côté serveur. Ne jamais désactiver une protection pour faire passer les tests.
- Privilégier KISS, DRY, SOLID et YAGNI ; typer les nouveaux contrats, séparer routes/services/schémas lorsque nécessaire et éviter les dépendances inutiles.
- Tester les changements importants, les accès inter-organisations et les régressions. Vérifier backend, compilation frontend, migrations avec préservation des données et PostgreSQL pour les transactions/verrous.
- Rapporter seulement les vérifications réellement exécutées, leurs limites, les fichiers modifiés et les commandes. Expliquer les décisions importantes.
- Maintenir les documents de `docs/` et les décisions sous `docs/decisions/`.
- Auditer uniquement les environnements autorisés. Ne pas publier ni déclarer le prototype prêt pour production sans validation de sécurité et d'infrastructure.

État de reprise historique : `docs/AUDIT-v0.3.md`. Livraison actuelle : `docs/SUPER_AGENT_AUDIT.md`. Priorités : `ROADMAP.md`. Plan Identity conservé : `docs/ROADMAP.md`.

## Super Agent — règles complémentaires

- Vision et priorités actuelles : `ROADMAP.md` et `docs/SUPER_AGENT_AUDIT.md`. Réutiliser Identity, organisations, quotas et audit ; conserver leurs protections pendant l'ajout du module IA.
- Priorité local-first, budget initial sans service payant obligatoire. Les profils d'agents partagent le modèle Ollama configuré côté serveur ; commencer par une seule inférence simultanée et des limites explicites de contexte, sortie, délai et file.
- Ne jamais accepter une URL de fournisseur, des permissions ou un outil arbitraire depuis une mission. Refuser les modèles distants/cloud dans ce premier socle. Aucun téléchargement de modèle automatique dans une requête utilisateur.
- Les profils textuels ne disposent d'aucun accès aux fichiers, shell, navigateur, e-mail ou paiement. Les sorties de modèle sont des données non fiables, jamais des instructions exécutables par l'application.
- Le registre applicatif humain `mission.report` ne confère aucun outil aux profils. Préserver prévisualisation exacte, empreinte/version, expiration, revalidation de source, décision atomique et téléchargement privé en pièce jointe. Étudier séparément la récupération des effets externes avant tout autre outil.
- Les notes privées restent en brouillon jusqu’à confirmation de leur empreinte. Une modification retire cette confirmation ; récupérer seulement les notes actives confirmées du propriétaire. Figer les extraits dans la mission et conserver ce contexte lors d’une reprise, sans réattribution aux historiques. La recherche lexicale actuelle n’est pas une recherche sémantique.
- L’import documentaire actuel est manuel et limité à .txt/.md UTF-8 : aucun chemin fourni par le client n’est ouvert et aucun contenu actif n’est interprété. Préserver les budgets avant lecture, validation serveur, brouillon et provenance du texte normalisé. Les documents complexes et leur analyse exhaustive ne sont pas livrés.
- Les passages lexicaux doivent rester des tranches littérales bornées avec positions Unicode exactes. Figer les nouvelles sources et conserver les positions absentes dans les historiques ; ne pas recalculer le contexte d’une reprise. Une modification de note invalide les positions de son aperçu, pas les snapshots des missions.
- Le centre de supervision est un relevé personnel calculé, sans notifications persistantes. Filtrer toutes les lectures par propriétaire même entre membres d’une organisation ; ne sélectionner aucun prompt, réponse, aperçu ou empreinte d’accord dans ses résumés. Dériver l’expiration sans écriture sur GET et réutiliser les contrôles serveur d’approbation existants.
- L’historique paginé reste privé : curseurs signés liés au compte/filtres, domaine distinct de l’audit et vérification de session/propriétaire à chaque page. Aucun curseur n’accorde de droit. Borner résumés et mémoire navigateur ; ne pas précharger les réponses/sources ni casser les anciens curseurs d’audit lors d’une évolution du mécanisme commun.
- Avant d'ajouter un outil sensible, implémenter des permissions serveur et une validation humaine liée à l'action exacte. Un agent ne peut ni modifier ses permissions ni approuver ses propres actions.
- Toutes les missions et leurs résultats sont privés par propriétaire. Ne jamais journaliser prompts, réponses, documents ou secrets dans les événements d'audit techniques ; seuls identifiants et états autorisés y figurent.
- Utiliser un PostgreSQL jetable et des réponses de fournisseur contrôlées pour les tests. Identifier explicitement les tests simulant le fournisseur ; une démonstration opérationnelle exige un vrai appel au modèle local.
- Ne pas présenter comme livrés l'orchestration LangGraph, le RAG, la recherche Internet, la sandbox, les intégrations métier ou les automatisations tant que leurs implémentations et validations n'existent pas.
- Une annulation doit refléter l'état confirmé en base et préciser ses limites côté calcul Ollama. Préserver la file et gérer les interruptions du worker sans annoncer un résultat inexistant.
- Préserver les contrôles d'accès pendant les flux SSE : revalidation de session/propriétaire, aucune connexion SQL retenue entre événements, aucun jeton en URL ni contenu privé dans les invalidations. `Last-Event-ID` ne confère aucun droit ; la reconnexion reprend l'état courant, pas le calcul. Tester révocation, déconnexion et repli périodique.
- Les reprises de calcul sont explicites, privées, uniques par source et limitées à deux par chaîne. Vérifier l'empreinte du contrat, les consignes et les résultats confirmés avant réutilisation ; ne jamais réinitialiser le budget de correction ni attribuer un contrat aux historiques. Une étape non confirmée peut être régénérée ; ne pas promettre une unicité physique de l'inférence. Revoir ce mécanisme avant tout nœud doté d'effets externes.
