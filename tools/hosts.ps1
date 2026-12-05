<#
.SYNOPSIS
  Re-Anthem - aggiunge o rimuove la riga del redirector nel file hosts.

.DESCRIPTION
  Il file hosts si puo' modificare solo come amministratore: apri PowerShell
  con "Esegui come amministratore". Prima della prima modifica viene salvata
  una copia in hosts.reanthem.bak (stessa cartella del file hosts).

  La riga aggiunta e' marcata "# Re-Anthem", cosi' -Rimuovi tocca solo quella.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File tools\hosts.ps1 -Aggiungi
  powershell -ExecutionPolicy Bypass -File tools\hosts.ps1 -Aggiungi -Ip 192.168.1.20
  powershell -ExecutionPolicy Bypass -File tools\hosts.ps1 -Rimuovi
  powershell -ExecutionPolicy Bypass -File tools\hosts.ps1 -Stato
#>
param(
    [switch]$Aggiungi,
    [switch]$Rimuovi,
    [switch]$Stato,
    [string]$Ip = "127.0.0.1",
    [string]$HostName = "spring18.gosredirector.ea.com"
)

$hostsFile = Join-Path $env:SystemRoot "System32\drivers\etc\hosts"
$backup = "$hostsFile.reanthem.bak"
$marker = "# Re-Anthem"

function Test-Admin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    (New-Object Security.Principal.WindowsPrincipal $id).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Show-Status {
    $ours = Get-Content $hostsFile | Where-Object { $_ -match [regex]::Escape($marker) }
    if ($ours) { Write-Host "Righe Re-Anthem nel file hosts:"; $ours | ForEach-Object { Write-Host "  $_" } }
    else { Write-Host "Nessuna riga Re-Anthem nel file hosts." }
    $r = Resolve-DnsName $HostName -Type A -ErrorAction SilentlyContinue | Where-Object IPAddress
    Write-Host "$HostName risolve a: $(($r.IPAddress) -join ', ')"
}

if (-not ($Aggiungi -or $Rimuovi)) { Show-Status; if (-not $Stato) { Write-Host "Opzioni: -Aggiungi [-Ip x.x.x.x]  -Rimuovi  -Stato" }; exit 0 }

if (-not (Test-Admin)) {
    Write-Host "Servono i permessi di amministratore: apri PowerShell con 'Esegui come amministratore'." -ForegroundColor Yellow
    exit 1
}
if ($Ip -notmatch '^\d{1,3}(\.\d{1,3}){3}$') { Write-Host "IP non valido: $Ip" -ForegroundColor Red; exit 1 }

if (-not (Test-Path $backup)) { Copy-Item $hostsFile $backup; Write-Host "Backup salvato: $backup" }

# Rimuove sempre le righe Re-Anthem esistenti (cosi' -Aggiungi non duplica)
$content = Get-Content $hostsFile | Where-Object { $_ -notmatch [regex]::Escape($marker) }
if ($Aggiungi) { $content += "$Ip`t$HostName`t$marker" }
Set-Content -Path $hostsFile -Value $content -Encoding ASCII
ipconfig /flushdns | Out-Null

Write-Host $(if ($Aggiungi) { "Riga aggiunta." } else { "Righe Re-Anthem rimosse." }) -ForegroundColor Green
Show-Status
