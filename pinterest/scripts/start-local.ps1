$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$runtimeRoot = Join-Path $projectRoot '.runtime'
New-Item -ItemType Directory -Path $runtimeRoot -Force | Out-Null
try {
  $health = Invoke-RestMethod 'http://127.0.0.1:3001/api/health' -TimeoutSec 2
  if ($health.app -eq 'ensemble' -and $health.version -eq '2.0-photo') { Write-Output 'Ensemble est deja ouvert : http://127.0.0.1:3001'; exit 0 }
  throw 'Le port 3001 est occupe par une autre version ou application. Fermez-la avant de relancer.'
} catch {
  if ($_.Exception.Message -like 'Le port 3001*') { throw }
}
$nodePath = (Get-Command node.exe).Source
$serverPath = Join-Path $projectRoot 'server/index.js'
$serverProcess = Start-Process -FilePath $nodePath -ArgumentList ('"' + $serverPath + '"') -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $runtimeRoot 'ensemble-out.log') -RedirectStandardError (Join-Path $runtimeRoot 'ensemble-error.log')
$serverProcess.Id | Set-Content -LiteralPath (Join-Path $runtimeRoot 'ensemble-server.pid')
for ($attempt=0; $attempt -lt 20; $attempt++) {
  Start-Sleep -Milliseconds 500
  try { $health=Invoke-RestMethod 'http://127.0.0.1:3001/api/health' -TimeoutSec 2; if ($health.app -eq 'ensemble') { Write-Output 'Ensemble est pret : http://127.0.0.1:3001'; exit 0 } } catch {}
}
throw 'Le serveur ne demarre pas. Consultez .runtime/ensemble-error.log.'
