# 0007 — Reprise explicite depuis des étapes vérifiées

Statut : adopté, 12 décembre 2026.

Le graphe actuel est textuel, borné, sans outils ni effets externes. Ses étapes sont déjà persistées. Une reprise peut donc réutiliser un préfixe confirmé sans introduire un deuxième stockage de checkpoints LangGraph ou un service supplémentaire.

Le propriétaire crée une nouvelle continuation privée, unique par source, en conservant l’historique interrompu. Le serveur vérifie l’empreinte du contrat, traverse le graphe sans fournisseur pour valider chaque étape copiée, puis le worker réutilise ces réponses avant ses premiers nouveaux appels. Les JSON sont revalidés et les consignes exactes comparées ; une configuration incompatible échoue avant de produire un nouvel effet.

Deux reprises maximum et une correction qualité conservée bornent les répétitions. La demande est idempotente via verrou d’admission et index unique ; elle ne relance jamais une continuation déjà créée. La création, la copie du préfixe et l’audit technique existant sont atomiques. Les anciennes données sans contrat ne sont pas attribuées rétroactivement à la nouvelle politique.

La migration 0010 ajoute des métadonnées et préserve les étapes existantes sans recréer la table parent SQLite. Les références de provenance sont opaques et ne modifient pas les autorisations. L’identifiant du modèle est son nom configuré, pas un hash de poids Ollama.

La reprise ne garantit pas l’unicité physique d’une génération non confirmée, et n’est pas un checkpointer natif ni une reprise de flux token par token. Cette solution devra être revue avant des nœuds avec outils, messages, fichiers ou transactions externes : les futurs effets devront disposer d’une idempotence serveur et d’une validation humaine liée aux paramètres exacts.

Voir [MISSION_RESUME.md](../MISSION_RESUME.md) pour les contrats, budgets, restrictions historiques et validations.
