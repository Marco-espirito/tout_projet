$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
docker compose up -d --build
if ($LASTEXITCODE -ne 0) {throw 'Docker Compose a échoué'}
Write-Output 'BasketIQ disponible après initialisation sur http://127.0.0.1:8096'
