# ADR 0008 — Outils applicatifs humains et mémoire confirmée

Date : 2026-12-13. Statut : adopté pour le prototype local.

## Contexte

La collaboration textuelle et ses reprises fonctionnent. Ajouter immédiatement des outils au modèle élargirait les permissions et rendrait la reprise d’effets externes difficile. Le poste de 16 Go et le budget nul demandent une mémoire utile sans nouveau modèle, moteur vectoriel ni service.

## Décision

Conserver trois profils sans outil. Introduire séparément un registre d’outils **de l’application**, avec `mission.report` exclusivement humain. Prévisualisation exacte, empreinte incluant les paramètres et la version, expiration et décision transactionnelle précèdent la création privée du Markdown. Ce document est une donnée SQL bornée téléchargée en pièce jointe, sans accès au disque utilisateur.

Ajouter des notes privées en PostgreSQL, brouillons par défaut, confirmation de la version et invalidation après modification. La recherche lexicale se limite aux notes confirmées et non archivées du propriétaire. Figer les extraits et leur provenance dans chaque mission et continuation. Ni les profils ni les missions ne peuvent s’attribuer permissions ou sources arbitraires.

La migration 0011 ajoute tables et colonne JSON, puis élargit la liste fermée des actions d’audit en restaurant les gardes SQLite. Le graphe, les profils et les limites d’inférence restent identiques. La limite d’entrée effective augmente pour contenir les extraits ; les consignes exactes, schémas, profils et résultats confirmés restent vérifiés avant une reprise. La signature existante reste compatible : aucun ancien préfixe n’est changé ou attribué rétroactivement à une source.

Mesurer uniquement ce que le backend peut observer par la bibliothèque standard : processus et cgroup. Afficher les absences de données et la date du relevé. Aucun chiffre n’est présenté comme la RAM globale Windows ou celle d’Ollama.

## Conséquences

Aucune nouvelle dépendance. Recherche bornée sur au plus 500 notes ; pas de GIN ou pgvector prématuré. Les copies de sources dans les missions sont immuables par les routes ; l’archivage n’est pas un effacement d’historique. La confirmation humaine n’est pas un contrôle de vérité et les citations restent à vérifier.

L’approbation actuelle garantit une seule création SQL de document. Elle ne résout pas l’exécution exactement une fois d’un outil externe. Sandbox, permissions par profil, recherche Internet, mémoire d’équipe, purge/rétention et chiffrement au repos restent à développer avant leur utilisation.
