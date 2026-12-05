# Prima prova con il gioco: guida passo passo

Durata prevista: circa 15 minuti. Ogni passo si può annullare.

## Passo 0: preparazione (già fatta)

- `config.json` con TLS attivo
- certificati in `data/certs/`: CA Re-Anthem più il certificato del server per
  `spring18.gosredirector.ea.com`

Per rigenerarli: `python tools\tls_kit.py crea --config`

## Passo 1: diagnosi senza server

1. Avvia Anthem **senza** Re-Anthem e senza toccare il file `hosts`.
2. Quando compare l'errore di connessione, lascia il gioco aperto e lancia:

   ```powershell
   powershell -ExecutionPolicy Bypass -File tools\diagnostica.ps1
   ```

3. Chiudi il gioco. Il rapporto finisce in `diagnostica\`: serve a confermare
   versione, eseguibile e host contattati.

## Passo 2: reindirizzare il gioco su Re-Anthem

In una PowerShell **avviata come amministratore**, nella cartella del progetto:

```powershell
powershell -ExecutionPolicy Bypass -File tools\hosts.ps1 -Aggiungi
```

Per annullare: `tools\hosts.ps1 -Rimuovi` (crea anche un backup del file `hosts`).

## Passo 3: prova TLS A (gioco senza modifiche)

1. Avvia il server con un doppio clic su `avvia-reanthem.bat`.
2. Avvia Anthem e lancia di nuovo `tools\diagnostica.ps1`.
3. Guarda il log del server:
   - **nessuna connessione** sul redirector: il gioco non contatta questo host
     (controlla il rapporto della diagnostica);
   - **connessione chiusa subito / errore SSL**: il gioco rifiuta il certificato → passo 4;
   - **`getServerInstance da ...`**: il TLS passa! Continua al passo 5.

## Passo 4: prova TLS B (CA nell'archivio di Windows)

```powershell
powershell -ExecutionPolicy Bypass -File tools\ca.ps1 -Installa
```

Windows chiede conferma: controlla che l'impronta coincida con quella stampata
dallo script. La CA vale solo per il tuo utente e può firmare **solo**
`spring18.gosredirector.ea.com`, `localhost` e 127.0.0.1: non è usabile per altri siti.

Riavvia Anthem e ricontrolla il log come al passo 3.
- **Funziona:** il TLS è risolto senza toccare il gioco. È il risultato migliore possibile.
- **Non funziona** (è il risultato più probabile): l'analisi di anthem-serv mostra
  che il client usa un proprio importatore di CA e un proprio elenco di certificati
  fidati, non l'archivio di Windows. Rimuovi la CA (`tools\ca.ps1 -Rimuovi`) e passa
  al passo 4b.

## Passo 4b: caricatore CA di anthem-serv

anthem-serv ha già risolto il problema con un **caricatore a runtime**. Mentre il gioco
è in esecuzione, il caricatore chiama l'importatore di certificati del gioco stesso e
gli aggiunge il nostro certificato pubblico.
- Non modifica i file del gioco.
- La verifica di certificato, hostname e firma resta attiva.

È documentato nel loro `tools/windows/README.md`, nella sezione
"Experimental local CA registration". Lo integreremo in Re-Anthem dopo aver
confermato con la diagnostica che il nostro eseguibile corrisponde al loro.

**Importante:** il redirector deve annunciare come hostname
`spring18.gosredirector.ea.com` e non un indirizzo IP, altrimenti il gioco rifiuta
l'handshake anche quando la CA è accettata. Re-Anthem lo fa già quando il TLS è attivo.

## Passo 5: se il TLS passa

- Apri <http://127.0.0.1:8080/admin>, scheda **Ricerca protocollo**: compaiono i
  comandi che il client invia e quelli a cui non sappiamo ancora rispondere.
- Inviami il file più recente di `captures\`: da lì si costruiscono le risposte mancanti.

## Pulizia a fine prova

```powershell
powershell -ExecutionPolicy Bypass -File tools\hosts.ps1 -Rimuovi
```

Il comando sopra va lanciato come amministratore. Poi:

```powershell
powershell -ExecutionPolicy Bypass -File tools\ca.ps1 -Rimuovi
```

Senza la riga nel file `hosts`, il gioco torna a cercare i server EA.
