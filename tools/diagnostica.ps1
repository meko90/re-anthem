<#
.SYNOPSIS
  Re-Anthem - raccoglie le informazioni di rete del client Anthem.

.DESCRIPTION
  Lancialo mentre Anthem e' aperto (anche sulla schermata di errore di
  connessione) oppure subito dopo averlo chiuso. Non modifica nulla:
  legge processo, versione, connessioni, cache DNS, file hosts e certificati,
  e salva un rapporto in diagnostica\diag-<data>.txt.

  Non servono permessi di amministratore.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File tools\diagnostica.ps1
#>
param(
    [string]$OutDir = (Join-Path $PSScriptRoot "..\diagnostica"),
    # Attende l'avvio di Anthem (fino a N minuti), poi osserva le connessioni
    # per $Osserva secondi prima di scrivere il rapporto.
    [int]$Attendi = 0,
    [int]$Osserva = 90
)

$ErrorActionPreference = "SilentlyContinue"
$seen = @{}
if ($Attendi -gt 0) {
    Write-Host "In attesa dell'avvio di Anthem (max $Attendi minuti)..."
    $deadline = (Get-Date).AddMinutes($Attendi)
    while (-not (Get-Process | Where-Object { $_.ProcessName -match '^Anthem' }) -and (Get-Date) -lt $deadline) {
        Start-Sleep -Seconds 2
    }
    $p0 = Get-Process | Where-Object { $_.ProcessName -match '^Anthem' }
    if ($p0) {
        Write-Host "Anthem avviato (PID $($p0.Id -join ', ')): osservo le connessioni per $Osserva secondi..."
        $end = (Get-Date).AddSeconds($Osserva)
        while ((Get-Date) -lt $end) {
            $ids = (Get-Process | Where-Object { $_.ProcessName -match '^Anthem' }).Id
            if ($ids) {
                foreach ($c in (Get-NetTCPConnection -OwningProcess $ids)) {
                    if ($c.RemoteAddress -notin '0.0.0.0', '::', '127.0.0.1', '::1') {
                        $k = "$($c.RemoteAddress):$($c.RemotePort)"
                        if (-not $seen.ContainsKey($k)) { $seen[$k] = "$(Get-Date -Format HH:mm:ss) $($c.State)" }
                    }
                }
            }
            Start-Sleep -Seconds 1
        }
    } else { Write-Host "Anthem non si e' avviato entro il tempo previsto." }
}
New-Item -ItemType Directory -Force $OutDir | Out-Null
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$out = Join-Path $OutDir "diag-$stamp.txt"
$lines = New-Object System.Collections.Generic.List[string]
function Add-Section($title) { $lines.Add(""); $lines.Add("=== $title ===") }
function Add-Lines($obj) { ($obj | Out-String -Width 220).TrimEnd() -split "`r?`n" | ForEach-Object { $lines.Add($_) } }

$lines.Add("Re-Anthem diagnostica - $(Get-Date -Format s)")
$lines.Add("Windows: $([Environment]::OSVersion.VersionString)")

# --- Processo e versione --------------------------------------------------
Add-Section "Processo Anthem"
$procs = Get-Process | Where-Object { $_.ProcessName -match '^Anthem' }
if (-not $procs) {
    $lines.Add("Anthem non e' in esecuzione (i dati DNS sotto restano utili se l'hai appena chiuso).")
} else {
    foreach ($p in $procs) {
        $lines.Add("PID $($p.Id)  $($p.ProcessName)  avviato $($p.StartTime)")
        $exe = $p.Path
        if ($exe) {
            $vi = (Get-Item $exe).VersionInfo
            $lines.Add("  Percorso:  $exe")
            $lines.Add("  Versione:  file $($vi.FileVersion)  prodotto $($vi.ProductVersion)")
            $lines.Add("  Dimensione: $((Get-Item $exe).Length) byte")
            $lines.Add("  SHA-256:   $((Get-FileHash $exe -Algorithm SHA256).Hash)")
        }
    }
}

# --- Connessioni ----------------------------------------------------------
Add-Section "Connessioni TCP del processo"
if ($procs) {
    $tcp = Get-NetTCPConnection -OwningProcess $procs.Id | Sort-Object RemoteAddress, RemotePort
    if ($tcp) { Add-Lines ($tcp | Select-Object State, LocalPort, RemoteAddress, RemotePort) }
    else { $lines.Add("nessuna") }
    Add-Section "Endpoint UDP del processo"
    $udp = Get-NetUDPEndpoint -OwningProcess $procs.Id
    if ($udp) { Add-Lines ($udp | Select-Object LocalAddress, LocalPort) } else { $lines.Add("nessuno") }
} else { $lines.Add("(processo non attivo)") }

Add-Section "Connessioni remote osservate durante l'attesa (prima volta vista)"
if ($seen.Count) { $seen.GetEnumerator() | Sort-Object Value | ForEach-Object { $lines.Add("$($_.Value)  $($_.Key)") } }
else { $lines.Add("nessuna (modalita' -Attendi non usata o nessuna connessione)") }

# --- DNS -------------------------------------------------------------------
Add-Section "Cache DNS - voci EA/BioWare/Anthem"
$dns = Get-DnsClientCache | Where-Object { $_.Entry -match 'ea\.com|bioware|anthem|gos|origin|easports|eaplay|akamai|cloudfront' }
if ($dns) { Add-Lines ($dns | Select-Object Entry, Type, Data, TimeToLive | Sort-Object Entry -Unique) }
else { $lines.Add("nessuna voce trovata") }

# --- hosts -----------------------------------------------------------------
Add-Section "File hosts (righe attive)"
$hosts = Join-Path $env:SystemRoot "System32\drivers\etc\hosts"
$active = Get-Content $hosts | Where-Object { $_ -match '\S' -and $_ -notmatch '^\s*#' }
if ($active) { $active | ForEach-Object { $lines.Add($_) } } else { $lines.Add("nessuna riga attiva") }
$resolved = Resolve-DnsName spring18.gosredirector.ea.com -Type A
$lines.Add("spring18.gosredirector.ea.com risolve a: $(($resolved | Where-Object IPAddress).IPAddress -join ', ')")

# --- Server Re-Anthem -----------------------------------------------------
Add-Section "Porte Re-Anthem in ascolto (42230 redirector, 10041 Blaze, 8080 BIGS)"
foreach ($port in 42230, 10041, 8080) {
    $l = Get-NetTCPConnection -State Listen -LocalPort $port
    $lines.Add(("{0,-6} {1}" -f $port, $(if ($l) { "IN ASCOLTO (PID $($l[0].OwningProcess))" } else { "libera" })))
}

# --- Certificati ----------------------------------------------------------
Add-Section "Autorita' Re-Anthem nell'archivio certificati dell'utente"
$ca = Get-ChildItem Cert:\CurrentUser\Root | Where-Object { $_.Subject -match 'Re-Anthem' }
if ($ca) { Add-Lines ($ca | Select-Object Subject, Thumbprint, NotAfter) } else { $lines.Add("non installata") }

$lines | Set-Content -Path $out -Encoding UTF8
Write-Host "Rapporto salvato in: $((Resolve-Path $out).Path)"
