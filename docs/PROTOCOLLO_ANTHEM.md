# Protocollo di Anthem: cosa si sa (dicembre 2026)

Fonte principale: il progetto della community
[KingSplugorf/anthem-serv](https://github.com/KingSplugorf/anthem-serv), scritto in Rust.
È l'unico emulatore pubblico specifico per Anthem e risulta già piuttosto avanzato.
**Il repository non ha una licenza:** il suo codice non si può copiare né
riutilizzare senza il permesso dell'autore. Qui sono riportati solo i fatti sul
protocollo, riscritti con parole nostre, a fini di interoperabilità.

Da verificare sul nostro client: il loro eseguibile è identificato con un hash
SHA-256 nel loro `tools/windows/README.md`, e non c'è conferma che sia la stessa
build 1.7.0.

## Il nostro client (verificato il 5 dicembre 2026)

- **Build:** `Anthem.exe` del 18 febbraio 2020, changelist 4222355, Frostbite 2017.7.
  È l'ultima patch, la 1.7.x. SHA-256 `A4459EAFF47D6C4764FA6831BBC785FA094CCAB367768F858F0A4AE65F389091`.
- **Build diversa da quella analizzata da anthem-serv** (`63cbc85f…`): i loro
  indirizzi di memoria (caricatore CA, patch) vanno riadattati.
- **Confermato nell'eseguibile:** `spring18.gosredirector.ea.com` (produzione, più
  le varianti scert/sdev/stest), il percorso `redirector/getServerInstance`, le chiavi
  `bigs_auth_url`, `bigs_default_url`, `bigs_ebs_url` e `bigs_env_name`, e
  `nucleusConnectTrusted`. Coincide con quanto documentato qui sotto.

## Servizi e indirizzi

| Servizio | Host | Porta | Protocollo |
|---|---|---|---|
| Redirector | `spring18.gosredirector.ea.com` | **42230** | **HTTPS + XML**, non Blaze TCP |
| Blaze | quello indicato dal redirector | 10041 (scelta loro) | TCP + TLS 1.2, framing Fire2 |
| BIGS (servizi BioWare: personaggi, inventario, config) | URL comunicati via `fetchClientConfig` | 8080 (scelta loro) | HTTP/JSON |
| Missioni ospitate | — | UDP 25200 (lato server), 3659 (lato client) | peer-to-peer / host |

Nel file `hosts` basta una riga: `127.0.0.1 spring18.gosredirector.ea.com`.
Tutti gli altri indirizzi il client li riceve dal server stesso.

## Redirector (HTTPS)

- Richiesta: `POST /redirector/getServerInstance` con un corpo XML che contiene
  `name`, `clientversion` e `connectionprofile`.
- Risposta XML con radice `serverinstanceinfo`, che contiene:
  - un `address` (member 0) con al suo interno `valu`, che porta `hostname`, `ip`
    (IPv4 come intero decimale) e `port`;
  - poi `secure` (0/1), `trialservicename` vuoto e `defaultdnsaddress` 0.

→ **Il nostro redirector Blaze su TCP è sbagliato per Anthem**: va sostituito con un endpoint HTTPS.

## Blaze

- **Framing:** Fire2 a 16 byte, confermato. Coincide con la nostra implementazione.
  I byte 14 e 15 valgono zero.
- **TDF:** tipi 0–0xA come i nostri. **0x7 è IntegerList** (confermato). 0xB non viene usato.
  **0xC è "Generic"**, che a noi manca.
- **Versione del server:** `SVER` = "Blaze 15.1.1.7.5". Versione di protocollo del gioco: "17000".

### Comandi noti

| Componente | Comandi (hex) |
|---|---|
| Util 0x0009 | fetchClientConfig 0x01, ping 0x02, 0x05 (conferma vuota), preAuth 0x07, postAuth 0x08, setClientMetrics 0x16 |
| Authentication 0x0001 | login **0x0A**, listEntitlements 0x1D, getUserAccessToken 0x46 |
| UserSessions 0x7802 | updateHardwareFlags 0x08, lookupUsers 0x0D, updateNetworkInfo 0x14 |
| Association 0x0019 | getLists 0x06; 0x01–0x05, 0x07, 0x08, 0x0A come conferme vuote |
| GameManager 0x0004 | destroyGame 0x02, advanceGameState 0x03, setGameAttributes 0x07, setPlayerAttributes 0x08, joinGame 0x09, createGameTemplate 0x0A, removePlayer 0x0B, finalizeGameCreation 0x0F, startMatchmakingScenario 0x10, cancelMatchmakingScenario 0x11, leaveGameByGroup 0x16, createOrJoinGame 0x2D, meshEndpoints* 0x41–0x43, getGameDataByUser 0x71, telemetryReport 0xAB |

**Correzioni per il nostro codice:**
- il login di Anthem è 0x0A, non 0x28;
- 0x6E e 0x98 non risultano usati.

### Punti chiave delle risposte

- **preAuth:** deve dichiarare in `CIDS` (IntegerList) i componenti supportati e
  la piattaforma "pc". In `CONF` va anche l'URL "nucleusConnectTrusted", che punta a BIGS.
- **fetchClientConfig:** per le configurazioni `IdentityParams` e `AnthemMain*` restituisce
  gli URL dei servizi BIGS (auth, default, ebs, nucleus) e l'ambiente "prod".
  **È così che il client scopre i servizi web.**
- **listEntitlements:** restituisce i diritti di accesso online del gioco base.
  Senza questi il client probabilmente rifiuta di continuare.
- **postAuth:** risponde e invia anche alcune notifiche.

## BIGS: i servizi web BioWare

- **Autenticazione:** scambio di token (`/token`, `/connect/token`) con token in stile JWT.
- **Personaggi:** `/api/character/{persona}/characters` (elenco, attivo, nome, genere, aspetto).
- **Salvataggi:** `GET`/`PUT /api/character/{id}/persistence`. Il client salva un
  blob JSON e il server risponde con un id di transazione e l'ora.
- **Configurazione del gioco:** `/api/gameconfig/...`, che comprende tabelle di loot,
  ricette, infusioni, recupero materiali, bilanciamento, modificatori, meteo e ricompense delle missioni.
- **Altro:** inventario, attività, sblocchi, microtransazioni, playercard, gilde,
  classifiche e spedizioni sotto `/api/...`.

Lo stato dichiarato dal loro README: il loot delle missioni non viene conservato,
il catalogo delle ricette è vuoto e il crafting non è implementato.

## Già portato in Re-Anthem da anthem-serv (dicembre 2026)

- **Login (0x0A):** prima della risposta parte la notifica UserSessions 0x08 con i flag
  hardware. La risposta contiene `SESS` con `PDTL`, dove `PLAT` vale 4 (PC).
- **postAuth (0x08):** la notifica 0x7802/0x05 (attributo) arriva prima della risposta,
  la 0x7802/0x02 (dati estesi con `USER`) arriva dopo.
- **updateNetworkInfo (0x14):** risposta vuota, poi la notifica 0x7802/0x01 con la chiave
  di sessione.
- **Notifiche:** usano `msg_num` 0.
- **preAuth:** `CIDS` è l'elenco fisso dei componenti, come nel server originale.
- **BIGS `/connect/token`:** il client cerca nel testo `"access_token" : "` e
  `"expires_in" : `, **con gli spazi attorno ai due punti**. La risposta va scritta così,
  a mano.
- **BIGS `/token` e `/` (scambio):** campi `access_token`, `refresh_token`, `id_token`;
  per lo scambio `token`, `expires` ed `expiresInSec`.
- **Piloti:** `{"characters": [{"character": {...}, "characterId": "1"}]}`, più piloti
  per persona, con i campi skills, name, gender, xp, level, playTime, appearanceData e lancerName.
- **Salvataggi:** GET restituisce `persistenceJsonData`, cioè un array JSON in forma di
  stringa. PUT riceve `persistenceJsonProp` con le modifiche, unite in base a `DefinitionId`.
- **Soglie XP dei livelli:** sono dati del gioco, quindi Re-Anthem non le include. Ogni
  giocatore può fornirle in `data/gameconfig/pilot_levels.json`.

## TLS: il blocco confermato

Il loro README dice chiaramente che `Anthem.exe` **deve essere già modificato**
per accettare il certificato del server, ma non spiega come farlo. La guida per
Windows descrive un metodo facoltativo basato su un debugger, che importa solo un
certificato di sviluppo pubblico. La pista ProtoSSL di
[RIFERIMENTI.md](RIFERIMENTI.md) quindi **non basta** per Anthem: il client verifica i certificati.

## Altre ricerche

- **And799** (YouTube, gennaio 2026) ha mostrato una prova con due giocatori nello
  stesso spazio, in configurazione peer-to-peer. L'ha definita una ricerca personale,
  non il progetto di revival vero e proprio. Dopo gennaio non risultano aggiornamenti pubblici.
- Non ho trovato emulatori per altri giochi Frostbite dello stesso periodo
  (Mass Effect Andromeda, Battlefield 1, Battlefield V).
