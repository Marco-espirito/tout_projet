# Shazam Movie — MVP

Ce prototype reconnaît un extrait à partir d'une petite collection de vidéos de référence. Il échantillonne les images, calcule une empreinte visuelle, puis exige plusieurs correspondances temporellement cohérentes.

## Installation

Python 3.12 à 3.14 est recommandé. Les versions de NumPy et OpenCV ne sont
pas figées afin que `pip` choisisse les roues compatibles avec la version de
Python installée.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Premier test

1. Crée le dossier `data/movies` et place-y quelques vidéos légalement utilisables. Le nom du fichier devient le titre, par exemple `Mon film.mp4`.
2. Construis l'index :

```powershell
python -m app.index_movies
```

3. Démarre l'API :

```powershell
uvicorn app.api:app --reload
```

4. Ouvre `http://127.0.0.1:8000/docs`, choisis `POST /recognize`, puis envoie un extrait de 5 à 10 secondes.

En ligne de commande :

```powershell
curl.exe -X POST http://127.0.0.1:8000/recognize -F "file=@extrait.mp4"
```

## Reconnaissance par dialogue (n'importe quel film)

En plus de l'empreinte visuelle (limitée à la collection locale), l'API sait
identifier **n'importe quel film connu** sans bibliothèque locale, à partir de
son dialogue :

1. l'audio de l'extrait est **transcrit en local** avec Whisper (`faster-whisper`,
   aucun envoi vers un service payant) ;
2. la réplique la plus distinctive est cherchée sur **Wikiquote** (puis le web) ;
3. le film est **enrichi** (affiche, année, synopsis) via **TMDB** (optionnel).

Installation du stack de transcription (lourd — CTranslate2/ONNX + modèle) :

```powershell
pip install -r requirements-dialogue.txt
```

Le modèle Whisper est téléchargé au premier appel. Choisis-le via `WHISPER_MODEL`
(`tiny`/`base`/`small`/`medium`, défaut `small`). Endpoint : `POST /recognize/dialogue`.

### Identification par IA (optionnelle, forte couverture)

La recherche Wikiquote/web ne trouve que les **répliques cultes**. Pour reconnaître
un **dialogue quelconque** de film connu, active l'identification par IA : la
transcription est envoyée à Claude, qui identifie le film grâce à sa connaissance
du cinéma. Activation via `ANTHROPIC_API_KEY` (le coût par requête est minime, le
texte étant court). Modèle surchargeable via `ANTHROPIC_MODEL` (défaut
`claude-opus-4-8`).

```powershell
$env:ANTHROPIC_API_KEY = "sk-ant-..."
uvicorn app.api:app --reload --port 8010
```

Quand la clé est présente, l'IA est essayée d'abord ; sinon on retombe sur la
recherche Wikiquote/web. `GET /health` indique l'état (`"llm": true/false`).

### Clé TMDB (optionnelle mais recommandée)

Sans clé, l'API renvoie les titres candidats bruts. Avec une clé TMDB (gratuite,
<https://www.themoviedb.org/settings/api>), elle filtre le bruit et ajoute
affiche/année/synopsis :

```powershell
$env:TMDB_API_KEY = "ta_cle_v3"
uvicorn app.api:app --reload --port 8010
```

**Limite** : cette approche ne marche que sur les **répliques marquantes** d'un
film référencé (Wikiquote). Une scène sans dialogue, ou une réplique générique,
ne sera pas reconnue — c'est le compromis de la reconnaissance par le texte.

### Depuis un lien (TikTok, YouTube…)

Au lieu d'un fichier, on peut envoyer un **lien** : `yt-dlp` télécharge l'audio
(aucun ffmpeg requis, PyAV décode directement), puis le même pipeline s'applique.

```powershell
curl.exe -X POST http://127.0.0.1:8010/recognize/url `
  -H "Content-Type: application/json" `
  -d '{\"url\": \"https://www.tiktok.com/@compte/video/123\"}'
```

Dans l'interface web, colle simplement le lien dans le champ « ou colle un lien »
de l'onglet *Par dialogue*. Selon le site, un contenu privé ou protégé
anti-robot peut échouer (message d'erreur explicite renvoyé).

## Interface web (React)

Un frontend React (Vite) se trouve dans `frontend/`. Il permet de glisser un
extrait et d'afficher le film reconnu, l'instant de la scène et la confiance.

```powershell
# 1. Laisse l'API tourner (ci-dessus). Si le port 8000 est pris, choisis-en un autre :
uvicorn app.api:app --reload --port 8010

# 2. Dans un second terminal :
cd frontend
npm install
npm run dev
```

Ouvre l'URL affichée (par défaut `http://localhost:5173`). Le serveur de dev
relaie les appels `/api/...` vers l'API — aucun réglage CORS nécessaire.

Si l'API n'écoute pas sur le port 8000, indique sa cible au proxy :

```powershell
$env:VITE_API_TARGET = "http://127.0.0.1:8010"; npm run dev
```

## Limites actuelles

- Conçu pour une petite collection et un MVP local.
- Une scène fortement recadrée, filmée de travers ou très sombre peut échouer.
- L'étape suivante sera d'ajouter CLIP/FAISS, puis une empreinte audio.
"# shazam_movies" 
