# Crée le projet Android de Gold_finger.
# 1. installe Bubblewrap (outil de Google) s'il manque ; 2. lui indique Java 17 ; 3. lance l'assistant
#    (Bubblewrap pose quelques questions : Entrée = réponse proposée ; c'est toi qui acceptes la licence des outils Android).
$jdk = 'C:\Program Files\Microsoft\jdk-17.0.21.103-hotspot'
$env:JAVA_HOME = $jdk
$env:Path = 'C:\Program Files\nodejs;' + $env:APPDATA + '\npm;' + $jdk + '\bin;' + $env:Path
Set-Location $PSScriptRoot

$bw = Join-Path $env:APPDATA 'npm\bubblewrap.cmd'
if (-not (Test-Path $bw)) {
    Write-Host "Installation de Bubblewrap..." -ForegroundColor Yellow
    & 'C:\Program Files\nodejs\npm.cmd' install -g @bubblewrap/cli
}

$cfgDir = Join-Path $env:USERPROFILE '.bubblewrap'
New-Item -ItemType Directory -Force $cfgDir | Out-Null
$cfgFile = Join-Path $cfgDir 'config.json'
$old = $null; if (Test-Path $cfgFile) { try { $old = (Get-Content $cfgFile -Raw).Trim([char]0xFEFF) | ConvertFrom-Json } catch { } }
$sdkDir = if ($old -and $old.androidSdkPath) { $old.androidSdkPath } elseif (Test-Path (Join-Path $cfgDir 'android_sdk\tools')) { Join-Path $cfgDir 'android_sdk' } else { $null }
$sdk = if ($sdkDir) { ', "androidSdkPath": "' + ($sdkDir -replace '\\', '\\') + '"' } else { '' }
[IO.File]::WriteAllText($cfgFile, '{ "jdkPath": "' + ($jdk -replace '\\', '\\') + '"' + $sdk + ' }')   # sans BOM

Write-Host ""
Write-Host "Assistant Bubblewrap : appuie sur Entree pour garder les reponses proposees." -ForegroundColor Green
Write-Host "Mot de passe de la cle : choisis-en un et NOTE-LE (il sert pour chaque mise a jour de l'appli)." -ForegroundColor Green
Write-Host ""
& $bw init --manifest https://TON-PROJET.vercel.app/manifest.json
