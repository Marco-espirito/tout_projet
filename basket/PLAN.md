# BasketIQ • conception et étapes de validation

Le dossier basket est la racine de livraison.

    README.md                 installation, limites et utilisation
    PLAN.md                   architecture et roadmap
    compose.yaml              PostgreSQL et serveur local
    Dockerfile                build Vite puis runtime Python
    requirements.txt          dépendances serveur et tests
    backend/
      __init__.py
      db.py                   schéma SQLAlchemy et transactions
      collect.py              collecte, normalisation et blessures
      analysis.py             variables et statistiques
      models.py               entraînement, calibration et évaluation
      risk.py                 dépendances, simulation et optimisation
      main.py                 orchestration, API et Ollama
    frontend/
      index.html
      package.json, package-lock.json
      vite.config.js
      src/main.jsx, src/style.css
    automation/refresh.json   workflow n8n
    tests/test_pipeline.py    contrôles unitaires et intégration
    .github/workflows/ci.yml  tests et compilation
    data/                     cache local ignoré par Git
    start.ps1                 lanceur Windows

## Schéma relationnel prévu

- games(id PK, tip UTC index, home, away, hs?, aws?, state, info JSON). Les codes ESPN identifient les franchises. Le JSON contient les noms, logos, absences et métadonnées de source.
- lines(game FK games, player, team, name, minutes, pts, reb, ast, three, poss). Clé composée (game, player). Les possessions estimées sont additives par équipe.
- odds(game FK games, observed UTC, provider, home, away). Clé (game, observed), valeurs décimales en paire.
- forecasts(game FK games, created UTC, payload JSON). Clé (game, created). Instantanés avant match uniquement. Résultats rapprochés par games.id.
- runs(id PK, created UTC, report JSON). Évaluation et diagnostics de couverture.

Une rencontre a plusieurs lignes joueur, relevés et prévisions. Les mesures absentes restent nulles ou exclues avec diagnostic. Les champs variables sont conservés dans le JSON pour relire une analyse sans réentraîner.

## Roadmap et critères de passage

1. Isoler les dépendances et créer le schéma. Tester les contraintes et la connexion PostgreSQL.
2. Charger le calendrier puis les feuilles terminées et les informations avant match. Contrôler doublons, cache, scores, statuts et conversions de cotes.
3. Vérifier les distributions par fenêtre sur des observations connues et documenter les unités.
4. Construire les variables au fil du temps avant insertion du résultat. Tester l’invariance aux résultats futurs.
5. Séparer apprentissage, calibration et test par date. Comparer les erreurs hors échantillon et contrôler les probabilités.
6. Simuler les issues conjointes et rechercher les combinaisons sous contraintes. Tester les refus et les limites.
7. Exposer les vues FastAPI et vérifier les réponses sans source puis avec des matchs réels.
8. Construire le tableau de bord français et vérifier compilation, navigation et écrans étroits.
9. Relier les agents à l’orchestrateur, programmer les mises à jour et tester la synthèse locale avec repli.
10. Rejouer le test historique, vérifier la persistance, le déploiement et la procédure reproductible.
