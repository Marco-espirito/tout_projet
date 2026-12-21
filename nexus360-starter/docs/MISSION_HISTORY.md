# Historique privé paginé des missions

Le panneau **Historique privé des missions** remplace l’affichage limité aux dernières exécutions. Choisir un état, un profil, un mode et éventuellement des dates de création, puis **Appliquer les filtres de missions**. Les dates saisies localement sont transmises en UTC. **Charger les missions suivantes** ajoute une page ; sélectionner une ligne charge le détail privé et lui donne le focus sans relancer le calcul.

L’interface charge 25 résumés par page et conserve au maximum 500 lignes à l’écran. Au-delà, affiner notamment les dates. Les réponses et sources intégrales ne sont chargées qu’à l’ouverture du détail, pas pour parcourir la liste. Une mission peut rester sélectionnée en dehors des filtres courants ; sa lecture n’altère pas ces filtres. Un envoi, une annulation, une reprise ou l’actualisation du service réinitialise le parcours sous les filtres appliqués. La liste n’est pas un flux direct : ses états sont datés par page et peuvent avoir changé depuis leur chargement. Le suivi existant de la mission sélectionnée reste indépendant.

## Contrat API

`GET /api/v1/super-agent/history` exige une session. Paramètres :

- `state` : queued, running, cancel_requested, cancelled, succeeded ou failed ; absent = tous.
- `agent_key` : super_agent, developer ou quality_control ; `execution_mode` : single ou orchestrated ; absents = tous.
- `since` / `until` : dates avec fuseau, bornes inclusives de création ; début inférieur ou égal à fin.
- `limit` : 1 à 50, 25 par défaut ; `cursor` : continuation signée du même propriétaire et des mêmes filtres.

La réponse contient `items`, `next_cursor` et `measured_at`. Chaque résumé expose identifiant, profil, mode, état, dates, filiation/profondeur de reprise, code d’erreur et les 120 premiers caractères de la demande. Ce préfixe est privé et échappé comme texte ; il n’est jamais inscrit dans l’audit technique. La sélection SQL n’inclut pas les réponses, sources, consignes d’étapes ou demandes intégrales. L’ancien `/missions` et le détail `/missions/{id}` restent compatibles ; la nouvelle interface ne précharge plus la liste complète de résultats de l’ancien endpoint.

Les pages sont ordonnées par création puis UUID décroissants. Le curseur mémorise une borne, sans OFFSET. Insérer de nouvelles missions n’en décale pas les suivantes. Les changements d’état entre requêtes peuvent toutefois modifier l’éligibilité : **Actualiser l’historique** reprend le parcours, sans promesse d’instantané global.

Les curseurs sont signés HMAC avec un domaine distinct de l’audit et liés au compte et aux filtres normalisés. Ils ne constituent pas une authentification, un droit de lecture ou un secret de fournisseur : propriétaire et session sont revérifiés à chaque page. Les paramètres client owner_id/organisation ne confèrent aucun droit. Curseur altéré, autre compte, autre filtre/domaine, dates invalides ou limites dépassées sont refusés. Une rotation du secret peut invalider un ancien parcours, sans modifier les données ; repartir de la première page.

Le mécanisme de signature est partagé avec l’audit ; son ancien format et sa dérivation de clé sont conservés à l’identique et vérifiés par un vecteur de compatibilité indépendant. L’audit conserve ses routes, autorisations, filtres et gardes d’immutabilité.

Le client annule et ignore les requêtes des anciens filtres, déduplique les lignes, garde le curseur pour un nouvel essai après panne passagère et retire les données en cas de perte d’accès. Une pagination qui n’avance pas est arrêtée. Aucune migration, dépendance ou capacité de modèle nouvelle : schéma 0012, API `0.4.2+ai.history.1`.

Tests : `backend/tests/test_mission_history.py`, suites d’audit, `frontend/tests/mission-history.test.mjs` et tests Super Agent. Recette visuelle `output/validation/mission_history_fixture.py` sur PostgreSQL jetable 55439 et pile 61881/61882 : 37 missions synthétiques, deux pages, ancien détail, filtres et absence de résultat. Worker désactivé ; aucune génération réelle revendiquée pour cette livraison de consultation.
