# Contribuire a Re-Anthem / Contributing to Re-Anthem

*English below.*

## Italiano

Re-Anthem è un server privato non commerciale per chi possiede Anthem. Sono utili
contributi di tre tipi.

### 1. Catture dal client (il contributo più prezioso)

Serve un client che si avvii sul tuo PC. Re-Anthem **non** fornisce né accetta
metodi per aggirare la licenza o il DRM di EA.

1. Segui [docs/PRIMA_PROVA.md](docs/PRIMA_PROVA.md) per collegare il client a Re-Anthem.
2. Gioca fino al punto in cui si blocca. Le catture finiscono in `captures/`.
3. **Anonimizza prima di condividere:**

   ```powershell
   python tools\sanitize_capture.py captures\session-XXXX.jsonl
   ```

4. Apri una issue con il modello **"Cattura dal client"** e allega il file `.anon.jsonl`,
   insieme all'impronta SHA-256 del tuo `Anthem.exe`, che trovi nel rapporto di
   `tools\diagnostica.ps1`.

### 2. Codice

- Python 3.10+, solo libreria standard nel server.
- Ogni modifica va accompagnata dai test: `python -m unittest discover -s tests`.
- Un comando Blaze nuovo va in `reanthem/blaze/handlers/` e va registrato in
  `reanthem/blaze/components.py`, specificando la fonte (cattura, anthem-serv...).
- Il codice adattato da anthem-serv va segnato in testa al file, vedi [CREDITS.md](CREDITS.md).

### 3. Mod e patch

Vedi [docs/MODDING.md](docs/MODDING.md). Una patch contiene solo JSON scritti da noi.

### Cosa NON accettiamo

- File del gioco o dati estratti dal gioco: eseguibili, archivi, asset, JSON estratti
  dai dati di Frostbite. Appartengono a EA. Gli strumenti che li estraggono dalla
  copia dell'utente invece sono benvenuti.
- Metodi per aggirare licenza, DRM o verifica della proprietà del gioco.
- Catture non anonimizzate.

---

## English

Re-Anthem is a non-commercial private server for people who own Anthem.

**Client captures** (most valuable): you need a client that launches on your PC.
Re-Anthem does **not** provide or accept ways around EA's licensing or DRM.
Connect your client following `docs/PRIMA_PROVA.md`, then anonymize the capture with
`python tools/sanitize_capture.py <file>`. Open a "Client capture" issue with the
`.anon.jsonl` file and the SHA-256 of your `Anthem.exe`.

**Code:** Python 3.10+, standard library only in the server, tests required.
Code adapted from anthem-serv must be credited (see `CREDITS.md`).

**Not accepted:** game files or data extracted from the game (they belong to EA),
licence or DRM bypasses, and captures that haven't been anonymized.
