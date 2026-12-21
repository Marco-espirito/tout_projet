const PROJECTS = [
  {
    "id": "brvm",
    "mark": "BRVM",
    "category": "Finance & Data",
    "status": "En ligne",
    "title": "BRVM Explorer",
    "subtitle": "Explorer, comparer et simuler les actions de la BRVM",
    "tags": [
      "FastAPI",
      "React",
      "SQLAlchemy",
      "Recharts",
      "Docker"
    ],
    "objective": "Centraliser les cotations et dividendes de la BRVM dans un outil pédagogique d’aide à l’analyse.",
    "impact": "Scraping quotidien automatisé, score transparent, portefeuille virtuel, backtesting et suivi multi-périodes.",
    "repo": "https://github.com/Marco-espirito/BRVM",
    "image": "/images/projects/live-brvm.png",
    "accent": "tw-from-emerald-400/30 tw-via-teal-500/15 tw-to-transparent",
    "demo": "https://brvm-explorer.vercel.app",
    "access": "Connexion requise",
    "screenshot": true
  },
  {
    "id": "fraud-detection",
    "mark": "SENTINEL",
    "category": "IA & sécurité",
    "status": "En ligne",
    "title": "Sentinel — Détection de fraude",
    "subtitle": "Détecter et expliquer les transactions à risque en temps réel",
    "tags": [
      "Python",
      "FastAPI",
      "scikit-learn",
      "PostgreSQL",
      "React"
    ],
    "objective": "Aider un analyste à repérer rapidement les opérations atypiques sans transformer le modèle en boîte noire.",
    "impact": "Score de risque, règles métier combinées au machine learning, explications SHAP, file d’alertes et suivi des décisions analystes.",
    "image": "/images/projects/live-fraud-detection.png",
    "accent": "tw-from-red-400/35 tw-via-orange-500/15 tw-to-transparent",
    "demo": "https://sentinel-fraud-kohl.vercel.app",
    "access": "Connexion requise",
    "screenshot": true
  },
  {
    "id": "superdata",
    "mark": "DATA",
    "category": "Data Quality",
    "status": "MVP fonctionnel",
    "title": "SuperData Atelier",
    "subtitle": "Profiler, nettoyer et exporter des fichiers tabulaires",
    "tags": [
      "Python",
      "Streamlit",
      "Pandas",
      "Pytest"
    ],
    "objective": "Permettre à un utilisateur de préparer un jeu de données sans modifier son fichier original.",
    "impact": "Import CSV, Excel, JSON et Parquet, score qualité, nettoyage configurable, graphiques et exports.",
    "image": "/images/projects/data-ai.webp",
    "accent": "tw-from-cyan-400/30 tw-via-blue-500/15 tw-to-transparent"
  },
  {
    "id": "shazam-movie",
    "mark": "FILM",
    "category": "IA multimodale",
    "status": "MVP avancé",
    "title": "Shazam Movie",
    "subtitle": "Reconnaître un film depuis un extrait vidéo ou un dialogue",
    "tags": [
      "FastAPI",
      "OpenCV",
      "Whisper",
      "React",
      "TMDB"
    ],
    "objective": "Identifier le film et la scène à partir d’un fichier ou d’un lien vidéo.",
    "impact": "Empreinte visuelle locale, transcription Whisper, recherche de dialogues et enrichissement via TMDB.",
    "image": "/images/projects/data-ai.webp",
    "accent": "tw-from-violet-400/30 tw-via-fuchsia-500/15 tw-to-transparent"
  },
  {
    "id": "boutique",
    "mark": "SHOP",
    "category": "E-commerce",
    "status": "Réalisé",
    "title": "Mini-boutique",
    "subtitle": "Parcours e-commerce complet avec paiement Stripe",
    "tags": [
      "React",
      "Express",
      "PostgreSQL",
      "Prisma",
      "Stripe"
    ],
    "objective": "Construire une boutique complète, de la recherche produit jusqu’au suivi de commande.",
    "impact": "Authentification, panier persistant, paiement Stripe signé, gestion du stock et historique des commandes.",
    "image": "/images/projects/web-products.webp",
    "accent": "tw-from-amber-400/30 tw-via-orange-500/15 tw-to-transparent"
  },
  {
    "id": "jobapply",
    "mark": "JOBS",
    "category": "Scraping & Automation",
    "status": "En ligne",
    "title": "JobApply Dashboard",
    "subtitle": "Collecter et classer les offres selon un profil",
    "tags": [
      "FastAPI",
      "Playwright",
      "React",
      "SQLAlchemy"
    ],
    "objective": "Réduire le temps consacré à rechercher, trier et suivre des offres d’emploi pertinentes.",
    "impact": "Collecte Indeed/Glassdoor, déduplication, score pondéré, suivi des statuts et préremplissage assisté.",
    "image": "/images/projects/live-scrapping.png",
    "accent": "tw-from-sky-400/30 tw-via-indigo-500/15 tw-to-transparent",
    "demo": "https://scrapping-version1.vercel.app",
    "access": "Interface publique",
    "screenshot": true
  },
  {
    "id": "parfums-promos",
    "mark": "PROMO",
    "category": "Agrégation de données",
    "status": "MVP à connecter",
    "title": "Parfums Promos",
    "subtitle": "Agrégateur de promotions pour la parfumerie",
    "tags": [
      "FastAPI",
      "React",
      "SQLite",
      "APScheduler"
    ],
    "objective": "Regrouper dans une interface unique les promotions issues de plusieurs sources autorisées.",
    "impact": "Architecture par connecteurs, ingestion avec déduplication, API de consultation et rafraîchissement planifié.",
    "image": "/images/projects/web-products.webp",
    "accent": "tw-from-rose-400/30 tw-via-pink-500/15 tw-to-transparent"
  },
  {
    "id": "admin-commerce",
    "mark": "ADMIN",
    "category": "Pilotage commercial",
    "status": "En ligne",
    "title": "Dashboard e-commerce sécurisé",
    "subtitle": "Ventes, stocks, clients et contrôle d’accès",
    "tags": [
      "TypeScript",
      "React Query",
      "Express",
      "Prisma",
      "2FA"
    ],
    "objective": "Donner à un administrateur une vue opérationnelle de son activité commerciale.",
    "impact": "Indicateurs de ventes, inventaire, mouvements de stock, gestion des membres, journal d’accès et 2FA.",
    "image": "/images/projects/live-admin-commerce.png",
    "accent": "tw-from-blue-400/30 tw-via-cyan-500/15 tw-to-transparent",
    "demo": "https://dashboard-e-commerce-gamma.vercel.app",
    "access": "Connexion requise",
    "screenshot": true
  },
  {
    "id": "recrutement",
    "mark": "NEXORA",
    "title": "Nexora — Recrutement & carrière",
    "category": "Recrutement & IA",
    "status": "En ligne",
    "subtitle": "Un espace de travail pour organiser la recherche d’emploi et le recrutement",
    "tags": [
      "Recrutement",
      "Matching IA",
      "Suivi de candidatures"
    ],
    "objective": "Réunir les outils de candidature et de recrutement dans une interface commune aux candidats et recruteurs.",
    "impact": "Tableau de bord, analyse ATS, offres recommandées, suivi Kanban, relances et gestion des automatisations présentés dans une interface de démonstration.",
    "demo": "https://saas-recrutement.vercel.app",
    "access": "Démonstration publique",
    "image": "/images/projects/live-recrutement.png",
    "screenshot": true
  },
  {
    "id": "superbot",
    "mark": "SUPERBOT",
    "title": "SuperBot — Assistant IA",
    "category": "Assistant & IA",
    "status": "En ligne",
    "subtitle": "Un assistant, plusieurs compétences : carrière, données et développement",
    "tags": [
      "Assistant IA",
      "Chat",
      "Skills"
    ],
    "objective": "Proposer un point d’entrée unique pour échanger avec un assistant et choisir une compétence adaptée à son besoin.",
    "impact": "Interface de conversation en mode invité, sélection de skills General AI, Career, Data et Developer, ajout de fichiers et espace de gestion des intégrations.",
    "demo": "https://superbot-ten.vercel.app",
    "access": "Interface publique · bêta",
    "image": "/images/projects/live-superbot.png",
    "screenshot": true
  },
  {
    "id": "dashboard-data",
    "mark": "SALES",
    "title": "SalesBoard — Gestion des ventes",
    "category": "Data & pilotage",
    "status": "En ligne",
    "subtitle": "Un espace sécurisé pour consulter et gérer les ventes",
    "tags": [
      "Django",
      "Ventes",
      "Authentification"
    ],
    "objective": "Centraliser la consultation et la gestion des ventes dans une application accessible après connexion.",
    "impact": "Point d’entrée sécurisé avec authentification par nom d’utilisateur et mot de passe. Les fonctionnalités internes sont réservées aux utilisateurs autorisés.",
    "demo": "https://dashboard-data-app.vercel.app",
    "access": "Connexion requise",
    "image": "/images/projects/live-dashboard-data.png",
    "screenshot": true
  },
  {
    "id": "eden-talents",
    "mark": "EDEN",
    "title": "Eden Talents",
    "category": "Recrutement & web",
    "status": "En ligne",
    "subtitle": "Une plateforme pour connecter les talents et les entreprises",
    "tags": [
      "Recrutement",
      "Offres d’emploi",
      "Portail candidat"
    ],
    "objective": "Présenter les services de recrutement et orienter candidats et entreprises vers leurs espaces dédiés.",
    "impact": "Site vitrine, offres d’emploi, présentation des services, blog et accès aux espaces candidat et entreprise.",
    "demo": "https://www.eden-talents.fr",
    "access": "Site public",
    "image": "/images/projects/live-eden-talents.png",
    "screenshot": true
  }
];

export default PROJECTS;
