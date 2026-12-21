$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$pidFile = Join-Path $projectRoot '.runtime/ensemble-server.pid'
if (Test-Path -LiteralPath $pidFile) {
  $serverId = [int](Get-Content -LiteralPath $pidFile)
  $serverProcess = Get-CimInstance Win32_Process -Filter "ProcessId = $serverId" -ErrorAction SilentlyContinue
  $expected = Join-Path $projectRoot 'server/index.js'
  if ($serverProcess -and $serverProcess.CommandLine.Contains($expected)) {
    Stop-Process -Id $serverId
    Write-Output 'Serveur Ensemble arrete.'
  }
}
$binary = Join-Path $projectRoot '.runtime/ollama/ollama.exe'
Get-CimInstance Win32_Process -Filter "Name = 'ollama.exe'" -ErrorAction SilentlyContinue | Where-Object { $_.ExecutablePath -eq $binary -and $_.CommandLine -match '\bserve\b' } | ForEach-Object {
  Stop-Process -Id $_.ProcessId
  Write-Output 'Moteur de vision local arrete.'
}
