# Sécurité

## Atelier JavaScript local

L’utilisateur autorise chaque exécution depuis une session privée. L’agent peut proposer du texte. Il ne dispose ni du socket, ni d’un moyen d’approuver sa proposition. Garder le volume IPC exclusif au backend et à la sandbox, sans socket Docker. Ne jamais coller de secret. Le code envoyé au Developer reste dans la mission et les sorties peuvent contenir des données privées. Les fichiers téléchargés restent du code non fiable. [Modèle de confinement et limites](decisions/0017-atelier-javascript.md).

## Web multisite et vérification

Le serveur limite chaque import à une sélection signée liée au compte pendant dix minutes. L’URL est contrôlée, l’adresse publique épinglée et le nom du certificat vérifié. Le modèle examine les passages privés confirmés, sous les limites de la file existante. [ADR 0016](decisions/0016-web-verification.md).


## Recherche et analyse documentaire

Le navigateur déclenche explicitement les requêtes Wikipédia et les imports. Les fichiers sont traités sur le réseau interne Compose. Les brouillons et passages restent privés. Voir [la politique réseau, les limites des parseurs et la provenance](decisions/0015-recherche-documents.md).


## Outils proposés et copie locale approuvée

Les commandes explicites `/rapport` et `/archive` en mode simple passent par un registre de permissions serveur. Le propriétaire valide chaque effet sur un aperçu précis. Le processus destinataire de l’archive écrit exclusivement dans son stockage configuré. Après interruption, une livraison approuvée reprend avec la même clé et le même contenu. Les états de décision sont admis dans l’audit par liste fermée. Le volume d’archive contient des rapports privés en clair et requiert sa propre sauvegarde. [Contrats et limites](decisions/0014-archive-local.md).


Protections présentes : Argon2id, mots de passe de 12 à 128 caractères, JWT HS256 avec émetteur/audience/expiration, révocation contrôlée en base à chaque requête authentifiée. Refresh opaques et invitations stockés par empreinte SHA-256 ; rotation atomique ; sessions limitées à sept jours. Depuis v0.4.1, conservation des empreintes de refresh consommées et révocation de leur famille lors d'un rejeu après une grâce de dix secondes ; logout possible avec un refresh historique.

Cookies HttpOnly/SameSite Strict, en-tête CSRF obligatoire, aucune ouverture CORS configurée. Autorisation serveur par utilisateur/organisation, propriétaire protégé et invitations liées à un e-mail, à usage unique et valables 24 h. Réponses API non stockables et valeurs soumises retirées des erreurs de validation. Ports applicatifs Compose liés à 127.0.0.1 ; utilisateurs non root dans les images.

## Écarts avant production

- Quotas d'authentification présents, mais pas de protection globale du trafic, de détection distribuée ou de MFA. L'IP observée derrière Vite est celle du proxy et son quota est partagé ; une politique de proxy fiable par client reste à définir avant production.
- E-mails non vérifiés : connaître une adresse permet actuellement de créer le compte associé et d'accepter ses invitations manuelles. Prouver sa possession avant d'utiliser ce mécanisme pour des données sensibles.
- Le délai de grâce de dix secondes retarde volontairement la révocation en cas de rejeu pour tolérer les courses entre onglets. Un jeton consommé ne renouvelle jamais la session. Les empreintes consommées avant la migration 0004 sont inconnues et restent simplement rejetées.
- Pas de MFA, récupération publique par e-mail, interface de gestion des sessions ni annulation manuelle d'invitation.
- Journal d'audit applicatif présent ; supervision, politique de rétention et restauration intégrale restent à valider. Les gardes SQL peuvent être désactivées par le propriétaire de la base.
- Isolation applicative sans RLS ; une lecture déjà en cours peut finir après une révocation concurrente, les suivantes doivent être refusées.
- HTTPS/cookies Secure et politique d'en-têtes de sécurité à définir avant production. Secure=false est réservé au HTTP local.
- Dépendances Python bornées mais non verrouillées ; images par tags. Le frontend possède désormais un lockfile et utilise npm ci.

`npm audit --json` ne signale aucun avis connu pour le frontend installé pendant l'audit ; cela ne prouve pas l'absence de vulnérabilités. SCA Python, scan historique de secrets, Semgrep, Trivy et SBOM restent à intégrer.

Ne jamais journaliser les corps de requêtes d'authentification, mots de passe, cookies ou jetons. Les événements futurs doivent utiliser une liste explicite de champs non sensibles.

## Limites d'authentification v0.4.1

| Opération | Pair réseau | Compte normalisé |
| --- | --- | --- |
| Connexion | 30 appels / 5 minutes | 10 appels / 5 minutes |
| Inscription | 10 appels / heure | 5 appels / heure |
| Refresh | 120 appels / minute | Sans quota compte |

Les fenêtres démarrent à la première admission et ne sont pas prolongées par un refus. Succès et échecs sont comptés ; 429 inclut Retry-After. Le contrôle intervient avant Argon2 pour les identifiants validés par le schéma. Le secret HMAC vient du secret serveur, avec séparation des usages ; aucun identifiant brut n'est stocké dans les compteurs. Les compteurs PostgreSQL sont communs aux workers. Leur nettoyage est borné par lot, sans plafond global de lignes sous trafic distribué.

Uvicorn démarre avec `--no-proxy-headers` ; X-Forwarded-For n'est pas accepté comme identité client. Cette politique convient au prototype local et impose un choix explicite de proxy de confiance avant production. Aucun mécanisme de récupération n’est exposé par HTTP : une future récupération publique devra recevoir ses propres quotas. Une commande de maintenance locale existe, réservée à l’opérateur Docker/base ; voir [PASSWORD_RECOVERY.md](PASSWORD_RECOVERY.md).

## Périmètre du Super Agent — première phase

Les missions sont personnelles, filtrées par propriétaire, et leurs mutations exigent session et protection CSRF. Les événements d'audit IA ne contiennent que l'acteur, la mission, l'action et la corrélation, sans prompt ni résultat. Les erreurs fournisseur sont des codes bornés ; aucune réponse ou exception contenant des paramètres n'est copiée dans les logs.

L'URL Ollama est fixée côté serveur sur une origine locale autorisée ; les missions ne peuvent la modifier. Le client désactive redirections et proxies ambiants. Les modèles distants/cloud sont refusés à partir du nom et des métadonnées remote_host/remote_model ; aucun modèle n'est téléchargé par une requête de mission.

Les profils textuels n'ont aucun outil. Une injection dans un prompt ou une réponse ne peut donc pas ouvrir de fichier, exécuter une commande, faire une recherche, envoyer un message ou changer une permission. Cela ne garantit pas la qualité ou la véracité du texte généré : les sorties restent non fiables et sont affichées comme texte échappé.

La file, les sorties et les délais sont bornés. Le verrou PostgreSQL limite les requêtes d'inférence NEXUS partageant la même base, sans contrôler les autres clients Ollama. L'annulation est coopérative et la fermeture du flux n'est pas une garantie d'arrêt instantané du calcul dans le daemon.

Pour les futurs outils sensibles, prévoir une sandbox dédiée, permissions par outil, paramètres validés, approbation humaine liée à l'action exacte et impossibilité pour un agent de s'accorder des droits. Avant documents sensibles : rétention et chiffrement au repos doivent être explicitement définis ; aucune de ces capacités futures n'est présentée comme déjà opérationnelle.

## Collaboration textuelle bornée

Le mode LangGraph est fixé par le serveur, avec plans JSON stricts, deux sous-tâches Developer maximum et une correction. Aucune sortie du modèle ne définit un outil, une permission ou une transition arbitraire. Les étapes se lisent uniquement après contrôle du propriétaire de la mission. Les traces LangSmith sont désactivées explicitement, même si les variables de traçage de l’environnement sont actives. Les consignes et résultats sont stockés uniquement dans les données privées de mission, jamais dans l’audit technique. Les limites de contexte, de relecture par modèle et de reprise sont décrites dans [SUPER_AGENT_ORCHESTRATION.md](SUPER_AGENT_ORCHESTRATION.md).

## Flux privés de mission

Le suivi SSE transmet uniquement identifiant et état, après authentification et contrôle du propriétaire. La session et son expiration/révocation sont revérifiées avant chaque lecture périodique ; aucun jeton n’est placé dans une URL et aucune consigne/réponse n’est envoyée par le flux. Le renouvellement utilise le client partagé ; les erreurs privées vident l’interface. Les capacités sont limitées par processus API et aucune connexion SQL ne reste réservée entre les événements. Voir [MISSION_EVENTS.md](MISSION_EVENTS.md) et ADR 0006 pour les limites de reprise, d’authentification concurrente et de déploiement multiprocessus.

## Historique privé paginé

L’historique paginé utilise une session valide et une clause propriétaire pour chaque page, indépendamment des organisations et du curseur présenté. Ses curseurs signés sont des bornes de pagination, jamais des identifiants d’authentification ; ils ne contiennent ni prompts ni secrets et sont liés aux filtres normalisés et à un domaine séparé de l’audit. Les anciens formats d’audit restent vérifiés compatibles. Les réponses et sources ne sont pas sélectionnées pour la liste ; seul un préfixe privé borné de demande est renvoyé. Voir `MISSION_HISTORY.md` et ADR 0012.

## Reprise des collaborations

Les reprises exigent session, propriétaire et CSRF, avec contrat serveur, contrôle de chaque étape et admission atomique avec audit. La source et ses résultats ne sont pas modifiés ; une seule continuation par source et deux reprises par chaîne bornent les répétitions. Une empreinte absente ou incompatible interdit la réutilisation, sans réattribution aux historiques. Aucune sortie du modèle ou requête du navigateur ne définit un checkpoint exécutable. Voir [MISSION_RESUME.md](MISSION_RESUME.md) et ADR 0007, notamment avant tout ajout futur d’outils ou d’effets externes.

## Mémoire confirmée et outils applicatifs humains

Le centre de supervision et la liste d’accords exigent une session et filtrent exclusivement le propriétaire, même en organisation commune. Les requêtes de résumé sélectionnent seulement des métadonnées, sans contenu ni empreinte d’accord. L’expiration est dérivée à la lecture sans changement de la base. Examiner recharge le détail privé ; valider/refuser réutilise CSRF, empreinte, expiration, source et transaction d’audit existants. Un changement de filtre ou de compte annule et écarte les réponses tardives. Voir `SUPERVISION_CENTER.md` et ADR 0011.

Les positions d’un passage sont des métadonnées privées, sans droit de lecture supplémentaire. Elles sont calculées uniquement après filtrage propriétaire/confirmation/archivage et contrôle de l’empreinte de version. Les snapshots restent immuables par les routes ; aucune reconstitution rétroactive de positions historiques et aucun recalcul au moment d’une reprise. L’aperçu d’une note modifiée retire ses anciens repères. La recherche reste lexicale et ne vérifie pas les affirmations du modèle.

L’import texte manuel est borné avant la lecture navigateur et validé de nouveau côté serveur. Les noms ne deviennent jamais des chemins à ouvrir, les contrôles binaires/Unicode invalides sont refusés et les imports restent en brouillon. Aucune interprétation de Markdown/HTML ou permission d’agent n’est ajoutée. La provenance du texte normalisé est privée et distincte de l’empreinte de version. Voir `TEXT_DOCUMENTS.md` et ADR 0009 pour les limites des extraits et des formats.

Le registre `mission.report` exige un utilisateur authentifié ; aucun profil n’est autorisé à l’appeler. Prévisualisation, empreinte du contrat et du contenu, expiration, propriétaire et état de la source sont vérifiés avant création transactionnelle d’une pièce jointe privée. La création et l’événement d’audit sont atomiques et les validations répétées ne créent qu’un document. Cette garantie ne couvre aucun service externe. Voir [PRIVATE_WORKBENCH.md](PRIVATE_WORKBENCH.md) et ADR 0008.

Les notes commencent en brouillon. Une confirmation est liée à l’empreinte du titre et du contenu ; une modification la retire. La récupération utilise exclusivement les notes confirmées, actives et privées du propriétaire ; les données récupérées restent non fiables et ne confèrent aucune permission. Les extraits sont figés dans la mission, y compris lors d’une reprise. Une confirmation ne prouve pas une vérité et une citation n’est pas automatiquement vérifiée. Le modèle n’accède à aucun chemin, navigateur, secret, shell ou outil à travers ce contexte.

Les contenus restent échappés dans React et les rapports téléchargés en `text/plain` avec `nosniff`. Aucune note, source, prévisualisation ou réponse ne figure dans les métadonnées d’audit technique. Les données privées restent stockées sans chiffrement applicatif au repos, sans purge ni politique de rétention complète : ces points restent ouverts avant un usage sensible ou commercial.
