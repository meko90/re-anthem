# Piano di ricerca

Questi sono i problemi aperti, in ordine di dipendenza. Finché non si risolvono
i primi tre, il client non arriva nemmeno al menu.

## 1. Quali host contatta il client? (risolto in teoria, da confermare)

Secondo anthem-serv, testato col client reale, il primo contatto è
`spring18.gosredirector.ea.com:42230` (HTTPS). Gli altri indirizzi arrivano
dal server stesso. Nel file `hosts`
(`C:\Windows\System32\drivers\etc\hosts`, da modificare come amministratore):

```
127.0.0.1  spring18.gosredirector.ea.com
```

**Da confermare sul nostro client 1.7.0:** avvia il gioco senza server e controlla
la cache DNS con `Get-DnsClientCache`, per verificare che contatti proprio questo host.

## 2. TLS: l'ostacolo principale (confermato)

anthem-serv conferma che `Anthem.exe` **verifica il certificato** del server: un
certificato self-signed viene rifiutato se il client non è stato modificato.

Strade possibili, dalla meno alla più invasiva:

1. **Livello di sistema:** controllare se il client si appoggia all'archivio
   certificati di Windows. In quel caso basterebbe aggiungere una CA locale a
   "Autorità di certificazione radice attendibili", senza toccare il gioco.
   È la prima cosa da provare.
2. **Modifica della propria copia del client**, che fa accettare il certificato di
   Re-Anthem. È la strada di anthem-serv, che però non la documenta. Per uso
   personale sulla propria copia è la soluzione pratica. Per distribuirla serve una
   forma che non contenga file di EA, per esempio uno strumento che applica la
   modifica in locale (vedi [MODDING.md](MODDING.md)).

## 3. Header dei pacchetti: legacy o fire2?

Quando ricevi i primi byte in chiaro (dopo TLS, o con un proxy):

```powershell
python tools/decode_packet.py --file primo_pacchetto.hex --framing auto
```

Imposta il framing che risulta `OK` in `config.json` (`"framing"`). Se nessuno
dei due funziona, scrivi una nuova classe in `packet.py`. Il resto del server
non dipende dall'header.

## 4. Sequenza di login

Con il server avviato, il client manda i comandi uno alla volta. I comandi
sconosciuti ricevono una risposta vuota e finiscono in `captures/`. Il ciclo è:

1. guarda il primo `NON GESTITO` nel log;
2. analizza i campi della richiesta (`decoded`);
3. scrivi l'handler, riavvia e ripeti.

Le aree da mappare, nell'ordine probabile, sono:
Util (preAuth/postAuth), Authentication, UserSessions, Association lists,
GameManager (sessioni e matchmaking delle spedizioni), Stats, GameReporting.

## 5. Servizi BioWare (dati del giocatore)

Le cronache hanno riportato che i dati dei personaggi stavano su servizi BioWare
separati da Blaze. Probabilmente si tratta di HTTP(S): il catch-all di `http_server.py`
registra ogni chiamata. Per ogni endpoint scoperto:

- aggiungi una route in `data/http_routes.json`;
- se l'endpoint deve leggere o scrivere dati del giocatore, sostituisci la route
  statica con codice che usa `db.py`.

**I dati originali (inventario, progressi) sono andati persi con lo spegnimento:**
un server privato può solo ricrearli da zero, per esempio con un profilo di
partenza configurabile.

## 6. Multiplayer

Anthem usava server dedicati per le missioni o host peer-to-peer? È **da scoprire**.
Se servono server di gioco dedicati, si tratta di un progetto molto più grande
del backend: il GameManager dovrebbe avviare e gestire istanze di simulazione.
Molti revival partono quindi dalla modalità a un giocatore.

## Risorse utili

- Emulatori Blaze open source per altri titoli EA (cerca su GitHub "Blaze emulator",
  "BlazeSDK", "PocketRelay"): sono il riferimento migliore per TDF e componenti.
- Il progetto della community `HeavyFirePower/anthem-revival-server` (oggi in fase iniziale).
- Wireshark, x64dbg / Ghidra per l'analisi, mitmproxy per HTTP(S).
