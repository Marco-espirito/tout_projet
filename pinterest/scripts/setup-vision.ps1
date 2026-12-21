$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
$runtimeRoot = Join-Path $projectRoot '.runtime'
$ollamaDirectory = Join-Path $runtimeRoot 'ollama'
$ollamaExecutable = Join-Path $ollamaDirectory 'ollama.exe'
New-Item -ItemType Directory -Path $runtimeRoot -Force | Out-Null

if (-not (Test-Path -LiteralPath $ollamaExecutable)) {
  $release = Invoke-RestMethod -Uri 'https://api.github.com/repos/ollama/ollama/releases/latest' -Headers @{'User-Agent'='Ensemble-Local-Setup'}
  $asset = $release.assets | Where-Object name -EQ 'ollama-windows-amd64.zip' | Select-Object -First 1
  if (-not $asset -or -not $asset.browser_download_url.StartsWith('https://github.com/ollama/ollama/releases/download/')) { throw 'Archive officielle Ollama introuvable.' }
  $archive = Join-Path $runtimeRoot 'ollama-windows-amd64.zip'
  Write-Output "Telechargement officiel Ollama $($release.tag_name) ($([math]::Round($asset.size / 1GB, 2)) Go)..."
  & curl.exe --fail --location --retry 3 --continue-at - --output $archive $asset.browser_download_url
  if ($LASTEXITCODE -ne 0) { throw 'Le telechargement a echoue ; relancez ce script pour le reprendre.' }
  if ($asset.digest -and $asset.digest.StartsWith('sha256:')) {
    $checksum = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($checksum -ne $asset.digest.Substring(7)) { throw 'La somme SHA256 ne correspond pas a la publication officielle.' }
    Write-Output 'SHA256 officiel verifie.'
  }
  Write-Output 'Extraction du moteur local...'
  Expand-Archive -LiteralPath $archive -DestinationPath $ollamaDirectory -Force
}

$env:OLLAMA_HOST = '127.0.0.1:11434'
$env:OLLAMA_MODELS = Join-Path $runtimeRoot 'models'
$env:OLLAMA_NO_CLOUD = '1'
$env:OLLAMA_KEEP_ALIVE = '5m'
$available = $false
try { $null = Invoke-RestMethod 'http://127.0.0.1:11434/api/tags' -TimeoutSec 2; $available = $true } catch {}
if (-not $available) {
  Write-Output 'Demarrage du service de vision local...'
  Start-Process -FilePath $ollamaExecutable -ArgumentList 'serve' -WorkingDirectory $projectRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runtimeRoot 'ollama-out.log') -RedirectStandardError (Join-Path $runtimeRoot 'ollama-error.log') | Out-Null
  for ($attempt = 0; $attempt -lt 30; $attempt++) {
    Start-Sleep -Seconds 1
    try { $null = Invoke-RestMethod 'http://127.0.0.1:11434/api/tags' -TimeoutSec 2; $available = $true; break } catch {}
  }
}
if (-not $available) { throw 'Le service Ollama ne demarre pas. Consultez .runtime/ollama-error.log.' }
Write-Output 'Installation du modele de vision qwen3-vl:2b-instruct (environ 1,9 Go)...'
& node.exe (Join-Path $PSScriptRoot 'pull-vision.mjs') 'qwen3-vl:2b-instruct'
if ($LASTEXITCODE -ne 0) { throw 'Le telechargement du modele a echoue. Relancez ce script pour le reprendre.' }
Write-Output 'La reconnaissance photo locale est prete.'
