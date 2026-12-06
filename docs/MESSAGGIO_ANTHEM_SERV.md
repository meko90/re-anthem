# Messaggio di follow-up per l'autore di anthem-serv

L'autore ha già dato il permesso di usare il suo codice. Questo messaggio lo
ringrazia, chiede di formalizzare il permesso e propone una collaborazione concreta.
Va inviato sul canale dove avete già parlato, oppure come issue su
<https://github.com/KingSplugorf/anthem-serv>.

Prima di inviarlo sostituisci `<LINK>`: con il repository privato, invita l'autore
come collaboratore da Settings → Collaborators, oppure rendilo pubblico.

---

Hi again, and thank you for letting us use anthem-serv's code and files. It means a lot.

A quick update on **Re-Anthem** (<LINK>): it's a Python server with the redirector
(HTTPS/XML), Blaze Fire2/TDF, the main Util/Auth/UserSessions/Association commands
based on your findings, BIGS services, an admin panel, and a layered mod/patch system
for server-side data. We credit you in `CREDITS.md` and in every adapted file.

Two small requests:

1. **License file.** Could you add a LICENSE (for example MIT) to the repo? Your
   README already says people are free to build on it, but a license file makes it
   unambiguous for every future contributor.
2. **Collaboration.** EA removed Anthem from my library at the shutdown (August 2025),
   so my own client can't launch any more, and I won't work around that. Since your
   setup runs the client, would you be up for:
   - pointing your client at Re-Anthem once and sharing an anonymized capture?
     We wrote `tools/sanitize_capture.py`, which strips tokens, emails, IPs and names;
   - or telling us which BIGS/GameManager formats you consider stable, so we can
     port them first?

   In return, anything useful on our side is yours to take: the mod/patch system,
   the capture anonymizer, the TLS kit with a name-constrained local CA, and the tests.

Thanks again!

meko90

---

## Traduzione italiana (solo per riferimento)

Ciao di nuovo, e grazie per averci permesso di usare il codice e i file di anthem-serv.
Significa molto.

Un breve aggiornamento su **Re-Anthem**: è un server in Python con il redirector
(HTTPS/XML), Blaze Fire2/TDF, i principali comandi Util/Auth/UserSessions/Association
basati sulle tue scoperte, i servizi BIGS, un pannello di amministrazione e un sistema
di mod e patch a strati per i dati lato server. Ti citiamo in `CREDITS.md` e in ogni
file adattato.

Due piccole richieste:

1. **File di licenza.** Potresti aggiungere una LICENSE (per esempio MIT)? Il README
   dice già che chiunque può usarlo, ma un file di licenza rende la cosa chiara per
   tutti i futuri contributori.
2. **Collaborazione.** Alla chiusura (agosto 2025) EA ha tolto Anthem dalla mia
   libreria, quindi il mio client non parte più, e non intendo aggirare la cosa.
   Visto che il tuo setup avvia il client, ti andrebbe di:
   - collegare una volta il tuo client a Re-Anthem e condividere una cattura
     anonimizzata? Abbiamo scritto `tools/sanitize_capture.py`, che toglie token,
     email, IP e nomi;
   - oppure dirci quali formati BIGS e GameManager consideri stabili, così li
     trasferiamo per primi?

   In cambio, tutto ciò che ti è utile dalla nostra parte è tuo: il sistema di mod e
   patch, l'anonimizzatore delle catture, il kit TLS con CA locale vincolata e i test.

Grazie ancora!
