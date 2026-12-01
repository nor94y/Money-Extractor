# Fabrique Gold_finger.apk (Bubblewrap demande les 2 mots de passe de ta cle de signature).
# Chemin court de Java (sans espace) : l'outil de signature de Google ne gere pas l'espace de "Program Files".
$jdk = 'C:\PROGRA~1\MIE74D~1\jdk-17.0.21.103-hotspot'
$sdk = Join-Path $env:USERPROFILE '.bubblewrap\android_sdk'
$env:JAVA_HOME = $jdk
$env:Path = $PSScriptRoot + ';C:\Program Files\nodejs;' + $env:APPDATA + '\npm;' + $jdk + '\bin;' + $env:Path
Remove-Item Env:\NoDefaultCurrentDirectoryInExePath -ErrorAction SilentlyContinue
Set-Location $PSScriptRoot

$cfg = @{ jdkPath = $jdk; androidSdkPath = $sdk } | ConvertTo-Json -Compress
[IO.File]::WriteAllText((Join-Path $env:USERPROFILE '.bubblewrap\config.json'), $cfg)   # sans BOM

Write-Host "Fabrication de l'apk : tape les mots de passe de ta cle quand ils sont demandes." -ForegroundColor Green
& (Join-Path $env:APPDATA 'npm\bubblewrap.cmd') build
if (Test-Path .\app-release-signed.apk) {
    Copy-Item .\app-release-signed.apk .\Gold_finger.apk -Force
    Write-Host ""
    Write-Host "OK : Gold_finger.apk est pret dans ce dossier." -ForegroundColor Green
}
