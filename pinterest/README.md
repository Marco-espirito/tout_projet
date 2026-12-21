# Ensemble — une tenue à partir d’une photo

Application locale en React, Tailwind CSS et Node.js. Le parcours est exclusivement visuel : importez une photo ou une capture d’écran, puis lancez la recherche. Il n’y a ni champ de description ni saisie des vêtements.

## Utiliser le site

1. Double-cliquez sur **demarrer.cmd**. Le script compile l’interface et démarre le serveur local en arrière-plan.
2. Ouvrez **http://127.0.0.1:3001**.
3. Ajoutez une image JPEG, PNG ou WebP de moins de 8 Mo.
   Si vous utilisez une capture d’écran, cliquez sur **Recadrer sur la tenue**, puis sur deux coins opposés autour de la photo du vêtement et validez. Le recadrage est facultatif pour une photo déjà centrée sur la tenue.
4. Choisissez éventuellement les boutiques et un budget par pièce.
5. Cliquez sur **Trouver les articles de la photo**.

Le moteur local reconnaît les pièces et leurs couleurs, puis la collecte commence. Les boutiques et leur état s’affichent avant les offres. Les articles similaires sont triés par prix croissant, avec leur lien marchand et un total partiel si des pièces manquent. Le cœur enregistre les trouvailles sur ce navigateur.

Pour arrêter le serveur et le moteur photo installés dans ce projet, utilisez **arreter.cmd**.

## Reconnaissance photo locale

L’application utilise Ollama et **qwen3-vl:2b-instruct**, un modèle de vision d’environ 1,9 Go, choisi pour limiter l’usage de mémoire et fournir directement des réponses structurées. La variante Instruct est explicitement sélectionnée ; le tag générique 2b utilise une variante de raisonnement différente. Les téléchargements du moteur et du modèle représentent plusieurs Go. Aucun compte ni clé API n’est nécessaire.

Pour installer, reprendre un téléchargement interrompu ou réparer le moteur, double-cliquez sur **installer-photo.cmd**, ou exécutez :

    powershell -NoProfile -ExecutionPolicy Bypass -File scripts/setup-vision.ps1

Le programme officiel est téléchargé depuis le dépôt GitHub Ollama ; sa somme SHA256 est vérifiée lorsqu’elle est fournie par la publication. Le moteur et les modèles restent dans **.runtime/**, qui est exclu de Git. Le service écoute uniquement sur **127.0.0.1:11434**. Le serveur Ensemble le redémarre lorsque nécessaire.

Le bouton de recherche indique si le moteur photo est prêt. Une photo nette, centrée sur une seule tenue, donne de meilleurs résultats. Une capture d’écran est acceptée ; le modèle reçoit l’instruction d’ignorer les menus et textes. La reconnaissance reste probabiliste : elle ne garantit pas une marque ou une référence exacte.

Les grandes images sont réduites localement à 896 pixels sur leur plus grand côté avant l’analyse. Le recadrage utilise l’original conservé dans la mémoire du navigateur, pour préserver les détails de la tenue.

L’inférence s’effectue sur cet ordinateur. La photo n’est pas enregistrée sur disque par l’application et n’est pas transmise aux boutiques. Sur un ordinateur sans GPU adapté, la première analyse peut prendre plusieurs minutes. Fermez les applications lourdes si la mémoire disponible devient insuffisante.

Sources techniques : [Ollama sous Windows](https://docs.ollama.com/windows), [modèle Qwen3-VL 2B Instruct](https://ollama.com/library/qwen3-vl:2b-instruct).

## Boutiques et scraping réel

| Boutique | Collecte |
| --- | --- |
| SHEIN | Page de recherche publique, puis fiches produit si présentes et accessibles |
| H&M | Rayons publics, filtres de couleur présents dans la page, offres et variantes publiées dans le HTML |
| Zara | Page de recherche publique, puis fiches produit si présentes dans le HTML |
| Forlife | Sitemap public puis fiches produit |
| Patine | Sitemap public puis fiches produit |

Le serveur utilise fetch et Cheerio. Il lit robots.txt, respecte les exclusions, attend entre les requêtes d’un domaine et ne contourne ni CAPTCHA ni connexion requise. Les redirections sont limitées au même domaine et revérifiées. Le journal distingue les résultats récupérés, les pages dynamiques non exploitables, les blocages et les indisponibilités.

**SHEIN et Zara ne sont pas garantis accessibles.** Lors du test du 16 octobre 2026, SHEIN demandait une vérification humaine et la page de recherche Zara ne contenait pas d’offres exploitables. H&M a fourni de vraies offres, notamment pour un polo rose et des pantalons blancs. L’application ne remplace jamais une offre manquante par un prix inventé. Des liens séparés permettent de poursuivre manuellement dans les boutiques ; ces liens ne sont pas présentés comme des résultats collectés.

Les prix proviennent des offres JSON-LD ou des données de catalogue incluses dans le HTML. Pour H&M, le prix et la couleur courants sont associés ; une autre variante est vérifiée sur sa fiche avant de réutiliser son prix. Les prix membres ne sont pas traités comme des prix accessibles à tous. Les devises autres que l’euro et les offres en rupture explicite sont exclues.

## Limites de la comparaison

- Il s’agit de vêtements similaires aux pièces détectées, sans garantie d’identité de marque ou de modèle.
- La recherche est limitée aux connecteurs et aux pages examinées. Elle ne couvre pas tout Internet ni l’intégralité de chaque catalogue.
- Le minimum concerne uniquement les offres récupérées, hors livraison. La taille, la couleur et le prix final sont à confirmer chez le marchand.
- L’analyse déduit un rayon commercial selon la coupe des vêtements pour sélectionner les rayons H&M ; cette estimation peut être incorrecte.
- Les références changent avec les saisons ; une couleur peut ne pas être disponible.
- Les visuels d’inspiration ne déclenchent pas une description prédéfinie : ils ouvrent le choix de votre propre image.

## Développement et vérification

Prérequis : Node.js 22 ou supérieur, Windows pour l’installateur local fourni, accès Internet pour les boutiques.

    npm install
    npm run dev

L’interface de développement est sur **http://127.0.0.1:5173** et l’API sur le port 3001. Si le serveur en arrière-plan est déjà actif, arrêtez-le avant npm run dev.

    npm test
    npm run build

Les tests vérifient les prix, les variantes, les couleurs H&M, les liens, la validation des images et le parcours complet photo → détection → collecte → comparaison avec des réponses réseau contrôlées. Un test réseau réel est disponible :

    node scripts/verify-retailers.mjs

Le test réseau dépend des boutiques et enregistre son rapport dans .runtime/retail-test.json.

## Organisation

- src/main.jsx : parcours photo uniquement, progression, résultats et favoris.
- src/CropDialog.jsx : recadrage visuel facultatif, sans saisie de texte.
- src/style.css et src/photo.css : interface responsive.
- shared/stores.js : enseignes et liens de recherche.
- server/index.js : API et tâches de recherche.
- server/vision.js : validation et analyse photo locale.
- server/scraper.js : extraction et comparaison des offres.
- scripts/setup-vision.ps1 : installation locale d’Ollama et du modèle.

Les tâches de recherche sont conservées uniquement dans la mémoire du serveur, puis supprimées après une heure une fois terminées. Les favoris restent dans localStorage. Les images des boutiques, les photos d’inspiration et les polices sont chargées depuis leurs hébergeurs (boutiques, Unsplash et Google Fonts).
