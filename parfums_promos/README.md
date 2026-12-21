# 💸 Parfums Promos — agrégateur de codes promo parfumerie

Agrège les codes promo de Notino, Nocibé, Primor, Sephora, Marionnaud… depuis
plusieurs sources (affiliation officielle, RSS Dealabs, scraping en dernier
recours) et les affiche dans une interface unique.

## Architecture

```
Connecteurs        →  Ingestion   →  Base (SQLite)  →  API FastAPI  →  Frontend React
(Awin, Dealabs,       (dédup +                          (/api/*)         (Vite)
 Scraper, Sample)      upsert)
        ↑
   Scheduler (APScheduler) rafraîchit toutes les REFRESH_INTERVAL_MINUTES
```

Chaque source est un **connecteur** indépendant dans `backend/app/connectors/`.
Un connecteur reste inactif tant que sa config n'est pas renseignée — donc rien
ne casse si tu n'as pas encore de compte d'affiliation.

| Connecteur   | Source                        | Fiabilité | Activation |
|--------------|-------------------------------|-----------|------------|
| `awin`       | Affiliation Awin (officiel)   | ★★★       | `AWIN_API_TOKEN` + `AWIN_PUBLISHER_ID` |
| `dealabs`    | Flux RSS Dealabs (communauté) | ★★        | `DEALABS_RSS_FEEDS` |
| `scraper`    | Scraping direct (Playwright)  | ★         | `ENABLE_SCRAPER=true` + cibles dans `scraper.py` |
| `sample`     | Données d'exemple             | —         | auto si aucune source réelle |

## Démarrage

### Backend (port 8020)

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate            # Windows PowerShell
pip install -r requirements.txt
copy .env.example .env            # puis remplis ce que tu as
python -m uvicorn app.main:app --host 127.0.0.1 --port 8020 --reload
```

API : http://127.0.0.1:8020/api/promos · doc auto : http://127.0.0.1:8020/docs

### Frontend (port 5175)

```bash
cd frontend
npm install
npm run dev
```

Interface : http://localhost:5175 (proxifie `/api` vers le backend).

## Brancher de vraies sources

1. **Affiliation (recommandé)** — inscris-toi comme éditeur sur Awin (ou
   Effiliation/Awin selon le marchand), fais valider les programmes Notino /
   Nocibé…, récupère ton token API, renseigne `AWIN_API_TOKEN` et
   `AWIN_PUBLISHER_ID`. C'est légal et structuré.
2. **Dealabs RSS** — ajoute des flux dans `DEALABS_RSS_FEEDS`
   (ex : `https://www.dealabs.com/search?q=notino&rss=1`). Le connecteur filtre
   les entrées concernant nos marchands et extrait un éventuel code du titre.
3. **Scraping** — en dernier recours, active `ENABLE_SCRAPER=true`, installe
   `playwright install chromium`, et calibre les sélecteurs par site dans
   `backend/app/connectors/scraper.py`.

## ⚠️ Attention légale

Plusieurs de ces sites **interdisent le scraping** dans leurs CGU et déploient
des anti-bots (Cloudflare, DataDome). Privilégie les flux d'affiliation. Si tu
scrapes : respecte `robots.txt`, garde une fréquence basse, un User-Agent
honnête, et n'utilise pas ces données à des fins interdites par les CGU.
```
