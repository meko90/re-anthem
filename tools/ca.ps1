<#
.SYNOPSIS
  Re-Anthem - installa o rimuove l'autorita' di certificazione locale.

.DESCRIPTION
  Serve alla prova TLS: se Anthem usa l'archivio certificati di Windows,
  installando la CA di Re-Anthem il client accettera' il nostro server
  senza modifiche al gioco.

  - Agisce SOLO sull'archivio del tuo utente (CurrentUser\Root), non su
    tutto il PC. Non servono permessi di amministratore.
  - Windows mostra un avviso di sicurezza: conferma solo se l'impronta
    (thumbprint) coincide con quella stampata da questo script.
  - La CA puo' firmare SOLO spring18.gosredirector.ea.com, localhost e
    127.0.0.1 (name constraint): non puo' essere usata per altri siti.
  - Rimuovila con -Rimuovi quando non ti serve piu'.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File tools\ca.ps1 -Installa
  powershell -ExecutionPolicy Bypass -File tools\ca.ps1 -Rimuovi
  powershell -ExecutionPolicy Bypass -File tools\ca.ps1 -Stato
#>
param(
    [switch]$Installa,
    [switch]$Rimuovi,
    [switch]$Stato
)

$caFile = Join-Path $PSScriptRoot "..\data\certs\reanthem-ca.crt"
$store = "Cert:\CurrentUser\Root"
$subjectMatch = "CN=Re-Anthem Local CA"

function Get-Installed { Get-ChildItem $store | Where-Object { $_.Subject -like "$subjectMatch*" } }

if ($Installa) {
    if (-not (Test-Path $caFile)) {
        Write-Host "CA non trovata. Creala prima con:  python tools\tls_kit.py crea --config" -ForegroundColor Yellow
        exit 1
    }
    $cert = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2 (Resolve-Path $caFile).Path
    Write-Host "Sto per installare: $($cert.Subject)"
    Write-Host "Impronta (thumbprint): $($cert.Thumbprint)" -ForegroundColor Cyan
    Write-Host "Windows chiedera' conferma: verifica che l'impronta coincida."
    Import-Certificate -FilePath (Resolve-Path $caFile).Path -CertStoreLocation $store | Out-Null
    if (Get-Installed) { Write-Host "CA installata." -ForegroundColor Green }
    else { Write-Host "Installazione annullata." -ForegroundColor Yellow }
}
elseif ($Rimuovi) {
    $found = Get-Installed
    if (-not $found) { Write-Host "Nessuna CA Re-Anthem installata."; exit 0 }
    $found | ForEach-Object {
        Write-Host "Rimuovo $($_.Subject) ($($_.Thumbprint))"
        Remove-Item -Path "$store\$($_.Thumbprint)" -Confirm:$false
    }
    Write-Host "Fatto." -ForegroundColor Green
}
else {
    $found = Get-Installed
    if ($found) { $found | Format-Table Subject, Thumbprint, NotAfter -AutoSize }
    else { Write-Host "CA Re-Anthem non installata." }
    if (-not $Stato) { Write-Host "Opzioni: -Installa  -Rimuovi  -Stato" }
}
