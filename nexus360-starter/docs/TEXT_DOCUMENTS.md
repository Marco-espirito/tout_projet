# Documents texte privés

Dans **Mémoire privée**, choisir **Document à importer**, puis **Importer en brouillon**. L’import manuel accepte `.txt` et `.md` UTF-8 : 48 000 octets maximum avant lecture et 12 000 caractères Unicode après normalisation. Relire le contenu, éventuellement le modifier, puis confirmer sa version avant de l’utiliser dans une mission.

Le navigateur lit uniquement le fichier choisi. `POST /api/v1/memory/notes/from-document` reçoit `filename` et `content`, jamais un chemin à ouvrir. Le serveur double les contrôles du navigateur : nom simple avec extension autorisée, taille, Unicode valide et absence de caractères binaires. Paramètres supplémentaires, confirmation et permissions client sont interdits. Les champs de création/modification des notes refusent également les caractères binaires et Unicode invalides.

Une note d’origine `document` conserve le nom et l’empreinte SHA-256 du **texte normalisé**, pas des octets originaux. La normalisation retire le BOM initial, convertit les fins de ligne Windows et retire les espaces aux extrémités. Le fichier original n’est pas stocké. Modifier ensuite la note retire sa confirmation mais conserve sa provenance originale, distincte de l’empreinte de version courante. L’import utilise les quotas existants, CSRF, propriétaire et audit atomique `memory.create` sans nom ni contenu dans ses métadonnées.

Le Markdown reste échappé comme texte ; aucun HTML/script n’est exécuté. Les profils n’obtiennent aucun accès au disque, navigateur, shell ou outil. Les extraits sont présentés au modèle comme déjà présents dans le message et restent des données non fiables.

La recherche mémoire utilise uniquement les notes confirmées actives du propriétaire. Deux passages proches des mots recherchés, 350 caractères maximum chacun, sont figés avec repères, positions, nom source et empreintes. Sans correspondance exacte dans le corps, le début est utilisé. Voir [MEMORY_PASSAGES.md](MEMORY_PASSAGES.md). Il ne s’agit pas d’une analyse exhaustive d’un long document. Une reprise conserve son contexte d’origine ; modifier/archiver une note n’efface pas ses passages historiques. Une citation peut rester erronée et ne constitue pas un contrôle de vérité.

La migration additive `0012` ajoute les métadonnées et étend la contrainte d’origine. Notes anciennes, propriétaires et confirmations sont préservés, sans provenance inventée. API `0.4.2+ai.documents.1`. Aucun changement des migrations historiques, du graphe ou des outils des profils.

PDF, DOCX, tableaux, OCR, archives, recherche sémantique, découpage/indexation de longs documents, stockage des originaux, purge et chiffrement au repos restent à développer.

Tests : `backend/tests/test_text_documents.py`, `frontend/tests/text-document.test.mjs`, suites complètes et comparaison du schéma migré aux modèles. Recette réelle : `pytest 'backend/tests/manual_ollama_memory.py::test_real_local_confirmed_memory[document]' -q -s` avec le PostgreSQL jetable sur 55439 et Ollama local. Recette visuelle distincte : `output/validation/text_document_fixture.py`, compte/document synthétiques sur les ports 61881/61882. Aucun document utilisateur réel ni compte de recette n’est créé dans la base existante.
