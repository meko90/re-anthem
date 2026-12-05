# Crediti

## anthem-serv, di KingSplugorf

<https://github.com/KingSplugorf/anthem-serv>

Re-Anthem usa le conoscenze sul protocollo di Anthem ricavate da anthem-serv:
host e porte, redirector, comandi Blaze, servizi BIGS. Usa anche, dove indicato
nei file, parti adattate del suo codice e dei suoi dati.

**Permesso di riutilizzo**
- Il README di anthem-serv dice testualmente: "You are free to build upon, use,
  or improve this project as you see fit."
- Il proprietario ha inoltre confermato direttamente a meko90 il permesso di
  usare tutti i suoi file e il suo codice. La data di registrazione è il 5 dicembre 2026.
- Il repository non ha ancora un file di licenza formale. Prima di rendere pubblico
  Re-Anthem conviene chiedere all'autore di aggiungerne uno (per esempio MIT),
  oppure di confermare il permesso per iscritto in una issue pubblica, così il
  permesso resta documentato per tutti i contributori.

Ogni file di Re-Anthem che contiene codice o dati adattati da anthem-serv lo
dichiara in testa con la riga `Adattato da anthem-serv (KingSplugorf)`.

**Cosa copre il permesso e cosa no**
- **Coperto:** il codice e gli strumenti scritti dall'autore (Rust, Python, script,
  e le patch in assembly che ha scritto lui).
- **Non coperto:** i file in `data/game/` di anthem-serv (`cosmetics.json`,
  `root_description.json`, `weapon_damage.json`, `rootquestinfocollection.json`...).
  Sono dati **estratti dal gioco**: asset con GUID e percorsi interni di Frostbite,
  e il loro proprietario è EA, non l'autore di anthem-serv. Re-Anthem non li include e
  non li ridistribuisce. Ogni giocatore deve ricavarli dalla propria installazione.

## Altri riferimenti

Vedi [docs/RIFERIMENTI.md](docs/RIFERIMENTI.md): BlazeSDK (MIT), fifa17-ps3-online (MIT),
Frostbite-3 (GPL-3.0, usato solo come fonte di fatti, senza codice).
