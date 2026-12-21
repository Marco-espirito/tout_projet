# ADR 0010 — Localiser les passages retrouvés

Date : 2026-12-13. Statut : adopté pour le prototype local.

Un document retrouvé pouvait contenir l’information utile en fin de texte, alors que le modèle recevait uniquement le début. Ajouter un sélecteur lexical déterministe partagé entre aperçu et contexte de mission, sans modèle supplémentaire, dépendance, service ou indexation vectorielle.

Une fenêtre glissante privilégie la couverture de mots distincts, puis une fréquence bornée et la première position. Le passage final reste une tranche littérale de 350 caractères maximum. Stocker ses bornes Unicode, longueur totale et version de sélection dans le JSON privé existant des sources. En cas de correspondance uniquement dans le titre, conserver un aperçu du début plutôt que prétendre avoir trouvé un passage dans le corps.

Ne recalculer que les nouveaux contextes et recherches. Ne pas réécrire les snapshots historiques ni attribuer des positions absentes. Une reprise conserve son prompt, ses passages et ses étapes vérifiées. Le graphe, ses profils, formats de plan, budgets d’inférence et effets restent identiques ; son contrat historique reste compatible car les consignes exactes sont vérifiées avant réutilisation.

Aucune migration SQL. Les positions désignent la version de note figée, distincte de l’original importé éventuellement modifié. La pertinence lexicale n’est pas une vérification factuelle. Le découpage/indexage durable par fragments, la recherche sémantique et l’analyse exhaustive de longs documents restent à développer.
