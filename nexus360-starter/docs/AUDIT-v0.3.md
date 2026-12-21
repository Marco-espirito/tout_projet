# Audit de reprise — 25 novembre 2026

## Conclusion

La v0.3 est réellement présente localement et les scénarios vérifiés fonctionnent. Elle n'est pas commitée ni publiée sur GitHub. La validation technique locale est positive pour les tests décrits ; elle ne vaut pas validation de production ni migration du volume réel.

## État Git constaté

À l'ouverture, branche `feature/nexus-organizations`, HEAD `0ee1b1f32780ab7749b3d6f67f672ac0f8c8f205` (authentification et espaces privés v0.2). `main` pointe sur `0b945252438cfcbc50d202d7d8e9a1c4c973f851` (initialisation v0.1).

Modifications préexistantes : main.py, models.py, test_api.py, main.tsx, style.css. Non suivis : organizations.py, migration 0003, Organizations.tsx, IDENTITY-v0.3.md et nexus-v02.dump. Ils ont été conservés ; le contenu du dump et de .env n'a pas été affiché.

`git ls-remote --heads origin` a confirmé les seules branches distantes main et feature/nexus-identity, aux commits ci-dessus. Le connecteur GitHub renvoyait 404 ; la lecture Git authentifiée a réussi. Une branche locale `codex/audit-v03` a été créée sans commit ni push.

## Vérifications réellement exécutées

| Vérification | Résultat |
| --- | --- |
| Suite backend SQLite avec clés étrangères | 17 réussis, 2 ignorés (concurrence PostgreSQL) |
| Suite backend PostgreSQL 16, conteneur Linux | 19 réussis |
| Migrations 0001 → 0002 → 0003 | Réussies sur SQLite et PostgreSQL ; espace historique, utilisateur et espace privé préservés |
| Comparaison schéma migré / modèles | Aucun écart sur les deux moteurs |
| Consommation simultanée d'une invitation | Une réponse 200, une 404 sous PostgreSQL |
| Renouvellement simultané d'un refresh | Une réponse 200, une 401 sous PostgreSQL |
| TypeScript et Vite (`npm run build`) | Réussite sous Windows |
| Construction backend et frontend Docker | Réussite ; frontend installé par npm ci |
| Configuration Compose (`config --quiet`) | Valide |
| Audit npm | Aucun avis connu signalé dans les dépendances installées |
| Parcours navigateur sur pile isolée | Inscription avec connexion automatique, création d'organisation, espace partagé visible, déconnexion réussies |

La suite conserve les tests d'isolation des espaces privés et historiques, permissions Viewer, élévation interdite, identité du destinataire d'invitation, usage unique, rétrogradation admin, protection owner et révocation du membre. Elle ajoute expiration, interdiction de consulter les membres/inviter pour Member, confidentialité des erreurs et no-store.

## Corrections apportées

1. Les erreurs FastAPI 422 reproduisaient le mot de passe invalide dans `detail.input` : reproduction par test, puis suppression des valeurs soumises et contextes. Type/emplacement/message restent disponibles.
2. Les réponses d'espaces et d'organisations n'imposaient pas no-store : test de régression puis ajout sur toutes les réponses `/api/`, y compris les erreurs traitées.
3. Les sauvegardes pouvaient être ajoutées à Git : exclusions `.dump`, `.sql`, `.backup` sans suppression du fichier existant.
4. Aucun verrouillage frontend : ajout de package-lock.json et installation Docker par npm ci.
5. Tests SQLite sans contraintes FK : activation de PRAGMA foreign_keys, nouveau mode PostgreSQL avec schéma isolé, tests des migrations et courses transactionnelles.
6. Documentation v0.1 obsolète : README corrigé, AGENTS et documents techniques créés.

## Limites et risques ouverts

Voir SECURITY.md et THREAT_MODEL.md. Priorités : limitation des tentatives, vérification d'adresse avant invitation, famille de refresh/rejeu, audit et récupération. Le rejet d'un ancien refresh est testé ; la révocation de toute sa famille n'existe pas encore.

Le premier pytest lancé dans le contexte restreint n'a pas produit de résultat exploitable ; les résultats rapportés viennent des exécutions terminées hors sandbox et sous Docker. L'essai PostgreSQL natif Windows a échoué avant connexion : le contrôle d'applications bloque la DLL psycopg. Les tests ont ensuite réussi sous Linux dans Docker, sans modification des protections Windows.

Les exécutions finales signalent des avertissements de dépréciation Starlette/httpx et Alembic prepend_sys_path. Ils ne font pas échouer les tests ; suivre leur évolution avec le verrouillage Python. Les versions Python fraîchement installées sous Windows peuvent différer de celles de la couche Docker en cache.

Non effectués : migration de la base réelle, restauration du dump, recette navigateur exhaustive multi-comptes/multi-onglets, charge prolongée, toutes les courses révocation/lecture/écriture, SCA Python, scans Semgrep/Trivy/Gitleaks et revue production. Le parcours navigateur ciblé complète les tests API, sans remplacer cette recette.

## Fichiers de reprise

Code : backend/app/main.py, backend/alembic/env.py, backend/tests/test_api.py. Configuration : .gitignore, frontend/Dockerfile et nouveau frontend/package-lock.json. Documentation : README.md, AGENTS.md et docs/{ARCHITECTURE,DATABASE,SECURITY,THREAT_MODEL,ROADMAP,CHANGELOG,AUDIT-v0.3}.md, docs/decisions/0001-validation-v03.md. Les fichiers v0.3 préexistants restent à inclure lors d'un futur commit soigneusement relu.

## Commandes principales

```powershell
git status --short
git branch -avv
git log --all -8 --oneline --decorate
git ls-remote --heads origin
git switch -c codex/audit-v03
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
```

Dans backend : `..\.venv\Scripts\python.exe -m pytest -q`. Dans frontend : `npm install --no-audit --no-fund`, `npm run build`, `npm audit --json`. À la racine : `docker compose config --quiet`, `docker build -t nexus-audit-backend:v03 ./backend`, `docker build -t nexus-audit-frontend:v03 ./frontend`.

PostgreSQL temporaire : conteneur `nexus-audit-pg-v03`, image postgres:16-alpine, sans volume, port dynamique lié à 127.0.0.1. L'authentification trust était réservée à cette instance jetable. Suite exécutée dans un conteneur Linux éphémère :

```powershell
docker run --rm --user root --network container:nexus-audit-pg-v03 -e NEXUS_TEST_DATABASE_URL=postgresql+psycopg://nexus_audit@127.0.0.1:5432/nexus_audit nexus-audit-backend:v03 sh -c 'pip install --quiet -r requirements-dev.txt && python -m pytest -q'
```

La pile navigateur utilise exclusivement les conteneurs et le réseau préfixés nexus-audit, sans montage du volume NEXUS. Aucune commande compose up n'a été exécutée sur l'environnement réel.

Après les vérifications, les trois conteneurs jetables ont été arrêtés (suppression automatique via --rm) et leur réseau supprimé. Les deux images d'audit et le .venv local restent disponibles. Docker Desktop reste démarré.
