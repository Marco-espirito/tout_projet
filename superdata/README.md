# SuperData Atelier

Un MVP local pour déposer un fichier tabulaire, le profiler, le nettoyer, visualiser son contenu et exporter le résultat.

## Fonctions disponibles

- Import CSV, Excel, JSON et Parquet
- Normalisation des noms de colonnes
- Nettoyage des textes et valeurs vides
- Déduction prudente des nombres et dates
- Traitement configurable des valeurs numériques manquantes
- Suppression des doublons exacts
- Score et rapport de qualité
- Graphiques automatiques
- Export CSV, Excel et Parquet

## Installation sous Windows

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
streamlit run app.py
```

L’application sera disponible à l’adresse affichée par Streamlit, généralement `http://localhost:8501`.

Dans ce dossier, l’environnement a déjà été préparé. Vous pouvez donc simplement double-cliquer sur
`lancer_superdata.bat` pour démarrer l’application.

## Vérification

```powershell
python -m pytest
```

Le fichier original reste en mémoire et n’est jamais modifié. Ce MVP applique des règles génériques ; les règles métier propres à chaque jeu de données seront ajoutées dans l’étape suivante.
