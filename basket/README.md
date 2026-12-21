# BasketIQ AI

Application locale en français pour examiner des rencontres NBA, étudier la variabilité des performances et simuler une cote décimale. Aucune connexion à un compte de pari, aucun ordre, aucun gain garanti.

## Démarrage

Depuis ce dossier, avec Docker Desktop en mode Linux et Compose v2, lancer `docker compose up -d --build` puis ouvrir http://localhost:8096. Les données persistent dans le volume basketdb. Le cache HTTP est dans data/. Le premier chargement peut prendre plusieurs minutes selon le réseau. Swagger se trouve sur /docs. Pour arrêter la pile sans effacer les données, utiliser `docker compose down`.

Le serveur utilise PostgreSQL 16 sur le port local 55436. Pour modifier le mot de passe de développement avant la première initialisation, définir DB_PASS dans .env. Le service vise un usage personnel sur la boucle locale, sans authentification. Ne pas l’exposer à Internet.

## Sources et qualité

ESPN fournit le [calendrier](https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard) et les résumés par identifiant de rencontre. Interface publique non contractuelle, disponibilité et schéma variables. Vérifier les conditions du fournisseur avant toute redistribution ou exploitation commerciale. Les données et logos restent la propriété de leurs ayants droit. Aucun contournement de blocage. Les exports et le cache ne font pas partie du code livré.

Les rencontres sont recherchées par journée américaine. Le serveur stocke les instants UTC. Les lignes sans temps de jeu interprétable sont ignorées et toute feuille dont les points ne concordent pas avec le score est écartée. Une absence dans le flux de blessures ne confirme pas une disponibilité. Les effectifs sont déduits des dernières apparitions sur 14 jours, sans garantie de titularisation. Les joueurs signalés absents ou très incertains n’ont pas de projection. Les moyennes portent sur les apparitions, sans ajouter de zéro pour les absences.

Les cotes de victoire proviennent de la première paire moneyline complète disponible avant le match. Conversion décimale par 1 + cote/100 si positive ou 1 + 100/valeur absolue sinon. Les observations commencent à l’installation. Aucune reconstruction des anciennes cotes ni d’un rendement financier historique.

## Méthode

Les agents sont des composants Python déterministes. Collector récupère le JSON, Engineer le normalise, News extrait les signalements, Analyst prépare les fenêtres, ML et Evaluator entraînent et mesurent, Risk et Optimizer comparent les combinaisons. L’orchestrateur assemble une vue cohérente et conserve les prévisions. Le modèle conversationnel est séparé du calcul.

- Les profils d’équipe nécessitent cinq feuilles complètes. Rythme estimé par 48 minutes, possessions approchées par tirs tentés + 0,44 × lancers tentés − rebonds offensifs + pertes de balle. Efficacités pour 100 possessions propres. Forme sur cinq matchs, marge, efficacité et rythme sur dix. Les confrontations directes se limitent à l’historique chargé. Les jours de repos sont approchés par les dates UTC.
- Les fenêtres joueur de 5, 10 et 20 utilisent les observations disponibles. La variance descriptive divise par n. Les modèles utilisent les moyennes, la dispersion, les minutes, le lieu, la défense adverse, le repos et le rythme. Les intervalles sont symétriques autour de l’estimation puis bornés à zéro. Leur demi-largeur est le 80e percentile des erreurs absolues de calibration par statistique. La couverture observée sur le test est affichée.
- Les dates sont divisées en trois blocs contigus de proportions approximatives 60/20/20. Chaque ligne utilise les résultats antérieurs à la rencontre. Les modèles restent fixes pendant le test, les fenêtres progressent match après match. Régression logistique, forêt et XGBoost sont moyennés puis recalibrés par régression logistique sur le logit de la moyenne. Pour les joueurs, moyenne de la régression linéaire, de la forêt et de XGBoost. Le Brier est la moyenne des erreurs quadratiques de probabilité, plus petit est meilleur. Le taux de réussite classe au seuil de 50 %. La MAE est exprimée dans l’unité de chaque statistique.
- Minimum de 120 matchs admissibles et 500 lignes joueur, puis contrôles des tailles et classes. La dispersion entre classifieurs est une amplitude, pas un intervalle de confiance. Les blessures actuelles filtrent les projections individuelles et signalent une incertitude sur le match. Aucun effet chiffré arbitraire sur la victoire, faute d’archives pré-match horodatées. Les statistiques historiques peuvent inclure des corrections publiées après coup.
