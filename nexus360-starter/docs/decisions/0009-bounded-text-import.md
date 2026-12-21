# ADR 0009 — Import texte humain dans la mémoire privée

Date : 2026-12-13. Statut : adopté pour le prototype local.

Ajouter une ingestion utile sans nouvelle dépendance, modèle ou permission d’agent. Accepter uniquement du texte UTF-8 choisi par l’humain, avec budget de lecture dans le navigateur puis validation serveur. Réutiliser notes, quotas, confirmation, contrôle propriétaire, recherche lexicale, snapshots et audit existants.

Persister le texte normalisé, le nom source et son empreinte ; ne pas stocker l’original, interpréter Markdown/HTML ou ouvrir un chemin serveur fourni par le client. Les imports restent en brouillon. Une modification retire la confirmation, en conservant la provenance d’import distincte de la version courante. Une contrainte SQL réserve ces métadonnées à l’origine `document`.

La migration 0012 préserve les notes anciennes et leurs confirmations. Les snapshots affichent la provenance supplémentaire ; les historiques restent lisibles. Le graphe et ses effets restent textuels. Une reprise utilise toujours le prompt et les extraits figés ; la formulation des nouveaux contextes n’altère aucun préfixe historique.

Un petit modèle peut confondre un nom de source avec un fichier à ouvrir : préciser que les extraits figurent déjà dans la demande améliore sa compréhension sans conférer d’accès au disque. Ce garde rédactionnel ne garantit pas la fiabilité des réponses. L’analyse se limite aux extraits, pas à l’ensemble d’un long document.

PDF/OCR/bureautique, indexation par fragments, embeddings, rétention/purge et chiffrement au repos restent hors de cette livraison. Les parseurs plus complexes devront être isolés et bornés avant activation.
