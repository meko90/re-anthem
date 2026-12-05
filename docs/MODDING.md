# Modding e patch di Re-Anthem

## Cosa si può modificare, e dove

| Livello | Cosa | Come | Stato |
|---|---|---|---|
| **Server: dati di gioco** | Loot, ricette, infusioni, recupero materiali, bilanciamento (`tuning`), modificatori, meteo, ricompense delle missioni e delle fazioni, testi live | JSON in `data/gameconfig/` e `data/localization/`, sovrascritti dai mod | ✅ pronto (manca il formato reale dei file, vedi sotto) |
| **Server: configurazione client** | Valori che il client riceve via `fetchClientConfig` (timeout, URL, flag) | `data/client_config/<CFID>.json` e mod | ✅ pronto |
| **Server: giocatori** | Javelin, loadout, inventario, valute, livello | Pannello `/admin`, profilo iniziale in `data/starter_profile.json` | ✅ pronto |
| **Server: regole** | Matchmaking, sessioni, ricompense calcolate dal server | Codice Python in `reanthem/` | 🚧 da sviluppare sulle catture |
| **Client** | Grafica, modelli, mappe, codice di gioco | Modifica dei file del gioco | ⚠️ vedi "Limiti" |

## Come funziona un mod

Un mod è una cartella dentro `data/mods/` che ripete la struttura di `data/`:

```
data/
  gameconfig/loottables.json            <- base del server
  mods/
    reanthem-1.0/
      mod.json                          <- nome, versione, descrizione
      gameconfig/loottables.json        <- solo i campi da cambiare
      client_config/AnthemMainConfig.json
```

In `config.json` si sceglie quali mod attivare e in che ordine:

```json
{ "mods": ["reanthem-1.0", "evento-natale"] }
```

I file vengono fusi a strati: si parte dalla base, poi il primo mod, poi il secondo.
- Gli **oggetti JSON** vengono uniti campo per campo, anche quelli annidati.
- Le **liste** e i **valori semplici** vengono sostituiti per intero.

Così un mod contiene solo le differenze e più mod si combinano.
La scheda **Stato** del pannello `/admin` mostra i mod installati e quelli attivi.

## Rilasciare una patch

Una patch di Re-Anthem è una cartella di mod con numero di versione in `mod.json`.
Lo strumento `tools/patch.py` gestisce tutto il ciclo:

```powershell
python tools\patch.py nuova mia-patch --nome "La mia patch" --versione 1.0.0
```

Il comando crea `data/mods/mia-patch/`. Modifica i JSON, poi:

```powershell
python tools\patch.py crea mia-patch
```

Il risultato è `dist/mia-patch-1.0.0.zip`, il file da pubblicare. Per controllarlo e installarlo:

```powershell
python tools\patch.py verifica dist\mia-patch-1.0.0.zip
python tools\patch.py installa dist\mia-patch-1.0.0.zip --attiva
```

**Garanzie di sicurezza**, controllate sia quando si crea la patch sia quando la si installa:
- dentro ci sono solo file `.json` validi: niente eseguibili, script o file del gioco;
- c'è un `MANIFEST.json` con lo SHA-256 di ogni file: una patch manomessa o con
  file aggiunti viene rifiutata;
- nessun percorso assoluto o con `..`, e limiti di dimensione;
- l'installazione è atomica: un aggiornamento sostituisce la versione precedente.

Le patch si attivano e si ordinano anche dal pannello, nella scheda **Mod e patch**,
con effetto immediato e senza riavviare il server.
Arrivano a tutti i giocatori senza che installino niente, e **non contengono file di EA**.

## Cosa manca per un modding completo dei dati di gioco

**Il formato reale dei file `gameconfig`.** Il client li richiede, ma la struttura
dei JSON che si aspetta non è documentata pubblicamente. Per ricavarla ci sono due fonti:

1. **Le catture:** quali file chiede il client, quando, e come reagisce se ne manca uno.
2. **I dati del client che possiedi:** i file di installazione contengono
   definizioni di oggetti e missioni da cui ricostruire gli identificativi
   (per esempio le `item_key` reali del profilo iniziale).

## Limiti delle modifiche al client

- **Per uso personale** puoi modificare la tua copia del gioco: è la strada
  necessaria anche per il TLS, vedi [RICERCA.md](RICERCA.md).
- **Distribuire file del gioco modificati** (eseguibili, archivi di dati, asset)
  vuol dire distribuire materiale protetto da copyright di EA, anche se modificato.
  Le patch del client vanno distribuite in una forma che **non contenga file di EA**,
  per esempio uno strumento che applica le modifiche alla copia che l'utente già possiede.
  Prima di pubblicarne una conviene informarsi sul piano legale.
