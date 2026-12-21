# Couverture du cahier des charges GEOFLASH AI

État de livraison du 30 septembre 2026. « Implémenté » décrit le code livré ; cela ne signifie pas qu'un fournisseur payant ou un compte social a été testé en production. Les doubles IA et publication sont exclusivement dans les tests.

| N° | Demande | Livraison et conditions |
| --- | --- | --- |
| 1 | Chaîne modulaire complète | Collecte, analyse, script, audio, médias, rendu, revue, publication et métriques sont séparés. Automatisation configurable jusqu'à la revue humaine. Clés et infrastructure requises pour l'exécution complète. |
| 2 | Rigueur et provenance | Dossiers sourcés, dates inconnues conservées, distinctions faits/déclarations/accusations/estimations/opinions. Aucune fiabilité supposée pour une source non évaluée. |
| 3 | Stack | Python 3.12+, FastAPI, SQLAlchemy, Pydantic, Alembic, PostgreSQL, Celery/Redis, React/TypeScript/Vite/Tailwind, FFmpeg. Playwright optionnel. |
| 4 | Architecture | Répertoires backend, frontend, storage, scripts, migrations, tests et Docker présents. |
| 5 | Base de données | Tables sources, articles, news_events, event_articles, entities, event_entities, scripts, media_assets, videos, publications ; aussi analytics et base SaaS. Deux migrations Alembic. |
| 6 | Collecteurs extensibles | Interface NewsCollector et adaptateurs RSS, API JSON, HTML et Playwright. |
| 7 | Sources configurables | Import et administration par organisation ; BBC/France 24/RFI fournis. Reuters/AP/AFP et autres API nécessitent un accès légal et un mapping réel. |
| 8 | Scheduler | Celery Beat : collecte toutes les 300 secondes, configurable à 60 secondes ; suivi des publications toutes les 60 secondes et récupération des métriques TikTok toutes les 15 minutes. |
| 9 | Nettoyage | BeautifulSoup, suppression de balises et blocs parasites, normalisation, détection de langue. |
| 10 | Déduplication exacte | Hash titre normalisé/source/URL et unicité source/URL, insertion atomique. |
| 11 | Clustering sémantique | Embeddings réels OpenAI ou Gemini, cosinus, seuil configurable, fenêtre temporelle, fusion traçable, isolation des organisations. |
| 12 | Classification | Catégories et régions du cahier des charges, validation des codes pays ISO par Pydantic. |
| 13 | Entités | Extraction structurée, normalisation et relations persistées. |
| 14 | Importance | Score borné utilisant indépendance, qualité, récence de publication et impact géopolitique. Heuristique documentée. |
| 15 | Urgence | Score distinct, borné, issu de l'analyse structurée. |
| 16 | Confiance | Sources des faits corroborés, groupes d'indépendance, qualité, concordance et source officielle ; seuils configurable uncertain/developing/verified. Ce score n'est pas une probabilité calibrée. |
| 17 | Sujets sensibles | Marquage et nombre minimal accru de groupes indépendants ; aucune approbation automatique. |
| 18 | Fact-checking | Structure confirmés/officiels/accusations/contestés/inconnus/estimations/opinions ; contrôle des références et de la corroboration. La revue humaine vérifie la justesse des affirmations. |
| 19 | Résumé | Headline, what_happened, where, when, who, why_it_matters, context, sources. |
| 20 | Script TikTok | Formats 30/60/90 s, environ 70/130/190 mots, FR/EN, structure éditoriale et plan de scènes. |
| 21 | Règles du script | Prompts factuels, contrôle de longueur et rejet de chiffres absents des extraits. La justesse sémantique et des citations reste à contrôler lors de la revue. |
| 22 | Trois hooks | Trois variantes conservées ; hook sélectionné éditable avec nouvelle version. |
| 23 | TTS | Interface interchangeable et adaptateurs OpenAI/ElevenLabs/Gemini réels ; MP3 ; absence de clés signalée explicitement. |
| 24 | Scènes | JSON structuré, types et durées validés ; rendu réparti selon les durées du plan et la durée réelle de la voix. |
| 25 | Visuels | Images, archives vidéo animées, cartes, drapeaux et captures sous licence, cartes textuelles et fondus. Graphiques sourcés importables comme images. Aucun faux reportage généré. |
| 26 | Droits | Source, URL, licence, attribution ; whitelist HTTPS, refus des adresses privées et redirections, crédits du contenu utilisé. Vérifier les obligations particulières de chaque licence. |
| 27 | Cartes | Frontières Natural Earth du domaine public, pays ISO surlignés. Données réellement téléchargées : 177 pays. Repères mondiaux, sans prétendre montrer un front ou une frontière locale précise. |
| 28 | Sous-titres | SRT à 2–6 mots, intégré à FFmpeg. Timing estimé depuis texte et durée audio ; pas d'alignement phonétique mot à mot. |
| 29 | Montage | FFmpeg : images/archives, voix, musique facultative à faible volume, titres, sources, crédits, fondus, sous-titres et identité GeoFlash. |
| 30 | Format | MP4 vertical 1080×1920, 30 FPS, H.264/AAC ; deux rendus réels testés et décodés. Durée cible indicative, durée finale mesurée sur la voix. |
| 31 | Template | Cinq étapes hook/événement/contexte/impact/à surveiller ; plan de référence 3/12/20/15/10 s pour 60 s, ajusté à l'audio ; sources affichées. |
| 32 | Miniature | JPEG généré avec titre, image lorsqu'elle existe et identité visuelle. |
| 33 | Frontend | Dashboard, Live News, Events, Videos, Publications, Sources, Analytics, Settings et Notifications. |
| 34 | Dashboard | Compteurs issus de la base, titres, pays, catégories, sources, scores et statut ; aucun score inventé avant analyse. |
| 35 | Live News | Page /live, actualités et WebSocket ; interrogation périodique de secours. |
| 36 | Page événement | Résumé, chronologie, liens articles, provenance, catégories de vérification, entités et trois scores. |
| 37 | Génération depuis l'interface | Sélection FR/EN et 30/60/90 s, script et vidéo, état des jobs et erreurs. |
| 38 | Validation humaine | Preview protégée, texte, description et crédits ; approbation/rejet/régénération. Empreinte du fichier et métadonnées contrôlée avant publication. |
| 39 | Éditeur | Hook, texte complet, titre, description, hashtags ; versions conservées pour les vidéos précédentes. |
| 40 | Publication | Interface SocialPublisher ; TikTok Direct Post officiel, YouTube resumable, Instagram Reels et X. Tous conditionnés aux tokens, scopes et permissions réels. |
| 41 | Description | Titre, caption, hashtags, noms des sources et crédits. Refus des descriptions trop longues au lieu d'une troncature silencieuse. |
| 42 | Analytics | Routes /api/video/{id}/analytics et /api/videos/{id}/analytics ; métriques TikTok disponibles, données absentes à null. |
| 43 | Performances | Médianes descriptives par hook/durée/catégorie/heure de Paris à partir d'au moins trois observations ; présentées dans Analytics. |
| 44 | Breaking | Importance >85, urgence >80, confiance >70 et événement vérifié ; notification interne. |
| 45 | REST | Routes /api du cahier des charges, pagination, validation, erreurs explicites et documentation OpenAPI. |
| 46 | WebSocket | /ws/news, tickets à usage unique, Redis pub/sub par organisation, expiration de session. |
| 47 | Logs | JSON structuré, identifiants et types d'erreur ; tokens, messages externes sensibles et URLs de requête exclus. Logs d'accès désactivés dans les images de production. |
| 48 | Erreurs | Timeouts et retries bornés pour opérations sûres, échec visible pour configuration manquante. Publication incertaine conservée sans retry automatique. |
| 49 | Configuration | .env.example, script de création des secrets, clés uniquement côté serveur. .env local créé sans afficher les secrets. |
| 50 | Docker | Frontend/backend/PostgreSQL/Redis/worker/scheduler/migrate ; volumes et dépendances. Pile démarrée localement avec Docker Desktop ; API, PostgreSQL, Redis, Celery et WebSocket vérifiés. |
| 51 | Tests | 66 tests backend réussis dans Docker, dont PostgreSQL, rendu réel, sécurité et préservation des données anciennes. Trois tests frontend réussis. |
| 52 | Sécurité | JWT expirant, Argon2, chiffrement Fernet, rôles, organisation, rate limiting, CORS, Pydantic, chemins média confinés. |
| 53 | Administration | Sources, fiabilité, indépendance, seuils, catégories/pays suivis, voix, prompts, chaînes, utilisateurs ; quotas serveur. |
| 54 | Prompts séparés | Cinq fichiers dans backend/app/ai/prompts, surcharge contrôlée par l'administrateur. |
| 55 | JSON IA | JSON structuré OpenAI ou Gemini, schéma et validation Pydantic ; sortie invalide refusée. |
| 56 | Phase 1 | Backend, RSS, modèles, classement/clustering/scoring/résumé/script, interface et génération manuelle implémentés. Fournisseur IA requis. |
| 57 | Phase 2 | Voix, Commons, cartes, SRT, montage et preview implémentés. Voix Gemini réelle et rendu complet vérifiés dans Docker. |
| 58 | Phase 3 | Validation, adaptateur TikTok, métriques et notifications implémentés. Aucune publication réelle effectuée. |
| 59 | Phase 4 | YouTube/Instagram/X, FR/EN, analyse descriptive des hooks. Connexions non-TikTok par tokens autorisés ; OAuth interactif TikTok. |
| 60 | Phase 5 | Users/organizations/channels/subscriptions/quotas, isolation et administration. Abonnements locaux ; aucune facturation réelle demandée ou simulée. |
| 61 | Développement progressif | Base MVP préservée, migrations et services ajoutés par étapes, vérification de régression exécutée. |
| 62 | Règles de développement | Code existant analysé, tests et README mis à jour, erreurs corrigées, pas de résultats fictifs en production. |
| 63 | Qualité | Black, Ruff, mypy, pytest ; frontend TypeScript et Prettier. |
| 64 | Objectif de délai | Automatisation configurable de la collecte au rendu, arrêt à la revue humaine. Le délai global en production n'est pas mesuré faute de pile distribuée et de clés. |
| 65 | Première mission MVP | Livrée avant l'extension ; l'instruction ultérieure « tout le reste » autorise les phases suivantes maintenant présentes. |

## Ce qui nécessite encore un environnement réel

1. Pile Docker locale démarrée et vérifiée : PostgreSQL, Redis, Celery, API et WebSocket authentifié. Voir [docker-local-test.md](docker-local-test.md).
2. Google AI Studio est configuré : génération JSON et embeddings réels réussis le 30 septembre 2026. Une analyse réelle via le worker Docker a également réussi. Un script français de 30 secondes a réussi via l’API (HTTP 201). Voix Gemini et MP4 complet également vérifiés : vidéo 2 prête, toujours sans approbation automatique. Les tests unitaires utilisent des doubles identifiés et n’accèdent jamais aux clés locales ; le TTS exige sa propre configuration.
3. Connecter une application TikTok autorisée et les autres comptes si utilisés. Les permissions et audits appartiennent aux plateformes ; aucune publication externe n'a été effectuée.
4. Pour Instagram, exposer l'API en HTTPS et configurer PUBLIC_MEDIA_URL avec sa base /api. Un lien signé limité à une heure sert exclusivement le fichier approuvé et vérifie son empreinte. Aucune URL arbitraire ne remplace ce fichier.

Le README contient les commandes. Les preuves de rendu et de collecte sont des tests techniques ; elles ne constituent pas une actualité vérifiée par une IA ou une vidéo publiée.
