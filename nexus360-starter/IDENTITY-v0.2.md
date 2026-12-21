# NEXUS Identity v0.2 — mise à jour locale

Cette archive contient uniquement les fichiers modifiés ou ajoutés depuis Core v0.1. Extraire à la racine du dépôt existant, sans supprimer .git ou .env. Garder le même projet Docker et le volume nexus_db.

## Installation (PowerShell)

1. Créer une branche `git switch -c feature/nexus-identity` (ou `git switch feature/nexus-identity` si elle existe).
2. Extraire les fichiers de l'archive dans le dépôt.
3. Ajouter un secret aléatoire à .env (ne pas utiliser le fichier .env.example en remplacement de .env) :

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
if (!(Select-String -Path .env -Pattern '^NEXUS_JWT_SECRET=\S+' -Quiet)) {
    $bytes = New-Object byte[] 32
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($bytes)
    $rng.Dispose()
    $secret = [Convert]::ToBase64String($bytes)
    Add-Content -Path .env -Value "`nNEXUS_JWT_SECRET=$secret" -Encoding ascii
}
docker compose up --build -d
docker compose ps
```

4. Ouvrir http://localhost:5173, créer un compte (mot de passe de 12 caractères minimum), créer un espace, se déconnecter, créer un second compte et vérifier que le premier espace n'est pas visible.

## API

- POST /api/v1/auth/register : email, password
- POST /api/v1/auth/login : email, password
- GET /api/v1/auth/me : compte connecté
- POST /api/v1/auth/refresh : rotation du jeton de session
- POST /api/v1/auth/logout : révocation de la session
- GET /api/v1/workspaces : espaces du compte
- POST /api/v1/workspaces : création d'un espace privé

Les POST exigent l'en-tête X-Nexus-Request: 1 (protection CSRF en complément de SameSite=Strict et absence de CORS). Cookies HttpOnly. Access JWT 15 minutes et session de 7 jours maximum. Le refresh token est opaque et son empreinte SHA-256 est conservée côté serveur. Aucun jeton dans localStorage.

## Migration et limitations

Alembic 0002 conserve les espaces v0.1 sans propriétaire; ils ne sont accessibles à aucun compte par l'API. Ne pas attribuer automatiquement des données historiques au premier inscrit. Une attribution administrative explicite pourra être prévue. Ne pas exécuter `docker compose down -v`, qui supprimerait les données.

Prototype local uniquement, pas de publication Internet. Cookies Secure désactivés en HTTP local; HTTPS et cookies Secure obligatoires en production. Il reste notamment la limitation des tentatives, la vérification email, la récupération de compte, la gestion du rejeu de refresh à l'échelle de la famille de jetons, les organisations/RBAC, et un audit avant production. Les tests automatisés passent sur SQLite; PostgreSQL/Docker et la compilation frontend restent à valider dans l'environnement cible.
