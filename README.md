# Re-Anthem: server privato per Anthem (sperimentale)

Progetto **non ufficiale** e non affiliato a EA o BioWare. Non contiene asset,
codice o dati del gioco. È pensato per chi possiede legalmente una copia di
Anthem e vuole continuare a giocarci dopo la chiusura dei server ufficiali
(12 gennaio 2026), con la possibilità di modificare il gioco lato server
tramite mod e patch.

> **Stato:** redirector, login Blaze, servizi web BIGS e sistema di mod funzionano
> con il nostro client di prova. **Non è ancora stato provato con il gioco vero.**
> Prima serve risolvere il TLS (vedi [docs/RICERCA.md](docs/RICERCA.md)).
> Il protocollo implementato è documentato in [docs/PROTOCOLLO_ANTHEM.md](docs/PROTOCOLLO_ANTHEM.md).

## Architettura

```
                         client Anthem (PC)
     │ 1. HTTPS + XML              │ 2. TCP + TLS (Fire2)         │ 3. HTTP/JSON
     ▼                             ▼                              ▼
┌─────────────────────┐   ┌──────────────────────┐   ┌──────────────────────────┐
│ Redirector  :42230  │   │ Blaze        :10041  │   │ BIGS + Admin   :8080     │
│ spring18.gosredir…  │──►│ Util · Auth ·        │──►│ token · personaggi ·     │
│ getServerInstance   │   │ UserSessions ·       │   │ salvataggi · gameconfig  │
└─────────────────────┘   │ Association · GameMgr│   │ /admin (pannello)        │
                          └──────────┬───────────┘   └────────────┬─────────────┘
                                     ▼                            ▼
                     ┌────────────────────────┐   ┌──────────────────────────────┐
                     │ SQLite: account,       │   │ data/ + data/mods/  (JSON)   │
                     │ personaggi, Javelin,   │   │ loot, bilanciamento, meteo…  │
                     │ inventario, valute     │   │ ← patch di Re-Anthem         │
                     └────────────────────────┘   └──────────────────────────────┘
                     Tutto il traffico → captures/*.jsonl (base della ricerca)
```

| Modulo | Ruolo |
|---|---|
| `reanthem/redirector.py` | Redirector HTTPS/XML: indica al client dove si trova il server Blaze |
| `reanthem/blaze/` | Framing Fire2/legacy, codec TDF, router, catalogo dei comandi Anthem |
| `reanthem/blaze/handlers/` | Util, Authentication, UserSessions, Association, GameManager (fase iniziale) |
| `reanthem/bigs.py` | Servizi web BioWare: token, personaggi, salvataggi, gameconfig, testi live |
| `reanthem/mods.py` | Dati JSON a strati, base più mod: il meccanismo delle patch |
| `reanthem/profile.py` | Javelin, loadout, inventario, valute, profilo iniziale |
| `reanthem/admin.py` | Pannello `/admin`: giocatori, analisi delle catture, mod |
| `reanthem/capture.py` | Registra ogni scambio Blaze e HTTP |
| `tools/test_client.py` | Simula la sequenza del client: redirector, Blaze, BIGS |
| `tools/diagnostica.ps1` | Rapporto su processo, versione, connessioni, DNS, file `hosts` e certificati |
| `tools/tls_kit.py` | CA locale (vincolata ai soli host di Re-Anthem) e certificato del server |
| `tools/ca.ps1` | Installa e rimuove la CA nell'archivio certificati dell'utente |
| `tools/hosts.ps1` | Aggiunge e rimuove la riga del file `hosts`, con backup (come amministratore) |
| `tools/sanitize_capture.py` | Anonimizza le catture prima di condividerle: token, email, IP, nomi |
| `tools/patch.py` | Crea, verifica e installa le patch (zip con manifest e checksum) |
| `tools/decode_packet.py` | Decodifica dump esadecimali di pacchetti Blaze |
| `avvia-reanthem.bat` | Avvio con un clic: crea configurazione e certificati se mancano |

Usa solo la libreria standard di Python 3.10+. `cryptography` serve solo per i certificati.

**Per la prima prova con il gioco segui [docs/PRIMA_PROVA.md](docs/PRIMA_PROVA.md).**

## Avvio

```powershell
python -m unittest discover -s tests
python -m reanthem --write-default-config
python -m reanthem
```

In un secondo terminale:

```powershell
python tools/test_client.py
```

- Pannello di amministrazione: <http://127.0.0.1:8080/admin>
- Per il gioco vero servono questa riga nel file `hosts` (come amministratore) e il TLS attivo:

  ```
  127.0.0.1  spring18.gosredirector.ea.com
  ```

## Modding e patch

Vedi [docs/MODDING.md](docs/MODDING.md).

## Roadmap

| Fase | Stato |
|---|---|
| Infrastruttura: redirector, Blaze Fire2/TDF, BIGS, database, pannello | ✅ |
| Mod e patch server-side, strumenti di rilascio | ✅ |
| Strumenti per la prova: TLS, hosts, diagnostica, anonimizzazione delle catture | ✅ |
| Login e notifiche di sessione nel formato di anthem-serv (verificato col client) | ✅ |
| BIGS: token, piloti, salvataggi nel formato di anthem-serv | ✅ |
| Login completo con il client reale | 🔜 servono catture da chi ha un client funzionante |
| BIGS: inventario, loadout, gameconfig, sblocchi, playercard | 🔜 da anthem-serv e dalle catture |
| GameManager: Fort Tarsis, matchmaking, missioni | 🔜 |
| Estrattore dei dati dalla copia dell'utente (identificativi degli oggetti) | 🔜 |

**Vuoi contribuire?** Leggi [CONTRIBUTING.md](CONTRIBUTING.md).

## Note legali

- Serve una copia del gioco acquistata legalmente. Non distribuire file del client,
  nemmeno modificati.
- Il progetto non contiene codice di altri progetti: da
  [anthem-serv](https://github.com/KingSplugorf/anthem-serv), che non ha licenza,
  sono stati presi solo fatti sul protocollo (vedi [docs/RIFERIMENTI.md](docs/RIFERIMENTI.md)).
- Uso non commerciale. Le norme su interoperabilità e reverse engineering cambiano
  da paese a paese (nell'UE, per esempio, l'art. 6 della Direttiva 2009/24/CE).
