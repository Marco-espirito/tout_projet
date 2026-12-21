# Slow Motion — le film

Vidéo MP4 H.264/AAC, 1920 × 1080, 30 images/seconde, 72 secondes.

Huit séquences de motion design présentent onze projets, avec une musique ambiante originale synthétisée pour ce montage. Pas de voix off. Les interfaces et graphiques sont illustratifs. Contenu fondé sur les README examinés lors de la création de la rétrospective ; aucune métrique de performance ni donnée financière réelle n’est affichée.

Le générateur reproductible se trouve dans `render.py`. Il utilise Pillow, NumPy et l’encodeur FFmpeg distribué par imageio-ffmpeg. Aucun fichier des projets n’est envoyé à un service externe.

Sorties dans `exports/` : MP4, affiche, planche de contrôle, musique WAV et métadonnées de vérification.
