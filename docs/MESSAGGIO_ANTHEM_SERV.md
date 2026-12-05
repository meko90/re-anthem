# Bozza di messaggio per l'autore di anthem-serv

Da pubblicare come *issue* su <https://github.com/KingSplugorf/anthem-serv>
(pulsante "New issue"), oppure da inviare in privato se l'autore indica un
contatto. Il codice del progetto ha commenti in francese, ma l'inglese è la
scelta più sicura. Sotto c'è anche una traduzione italiana per riferimento.

Prima di inviarlo, sostituisci `<IL TUO NOME / NICKNAME>`. Se vuoi, aggiungi il link
al repository di Re-Anthem quando sarà pubblico.

---

**Titolo:** License question and collaboration proposal (Re-Anthem)

Hi,

Thank you for anthem-serv. It's the most complete public effort to keep Anthem
playable since the January 2026 shutdown, and your work clarified a lot about
how the client talks to the backend (redirector, Blaze components, BIGS).

I'm working on **Re-Anthem**, a non-commercial private server project for Anthem
owners, written from scratch in Python. Our focus is server-side modding:
every piece of data the server sends (gameconfig, loot tables, tuning, client
config) goes through a layered mod/patch system, so the community can release
balance changes and events without distributing any EA files.

Two questions:

1. **License.** The repository currently has no license file, which by default
   means nobody can reuse the code. Would you consider adding an open-source
   license (for example MIT or GPL-3.0)? Until then we only rely on protocol
   facts (hostnames, ports, command IDs, field names), with credit, and we
   don't copy any code.
2. **Collaboration.** Would you be open to sharing findings? We would gladly
   contribute back what we learn: for example, packet captures from client
   build 1.7.0, response formats we confirm, and test tooling. One topic we
   would especially like to coordinate on is TLS. Your README says the client
   must accept the server certificate. We're testing whether installing a
   name-constrained local CA in the Windows user store is enough, which would
   avoid modifying the executable. We'll share the result either way.

Thanks again, and no pressure. I understand if you prefer to keep things as they are.

<IL TUO NOME / NICKNAME>

---

## Traduzione italiana (solo per riferimento)

**Titolo:** Domanda sulla licenza e proposta di collaborazione (Re-Anthem)

Ciao,

grazie per anthem-serv. È il tentativo pubblico più completo di mantenere Anthem
giocabile dopo la chiusura di gennaio 2026, e il tuo lavoro ha chiarito molto su
come il client comunica con il backend (redirector, componenti Blaze, BIGS).

Sto lavorando a **Re-Anthem**, un progetto di server privato non commerciale per
chi possiede Anthem, scritto da zero in Python. Ci concentriamo sul modding lato
server: ogni dato che il server invia (gameconfig, tabelle di loot, bilanciamento,
configurazione del client) passa da un sistema di mod e patch a strati. Così la
community può rilasciare modifiche al bilanciamento ed eventi senza distribuire
alcun file di EA.

Due domande:

1. **Licenza.** Il repository non ha un file di licenza, quindi per default
   nessuno può riutilizzarne il codice. Valuteresti di aggiungerne una open
   source (per esempio MIT o GPL-3.0)? Nel frattempo usiamo solo fatti sul
   protocollo (host, porte, ID dei comandi, nomi dei campi), citandoti, e non
   copiamo codice.
2. **Collaborazione.** Saresti disposto a condividere le scoperte? Restituiremmo
   volentieri ciò che scopriamo: per esempio catture del client 1.7.0, formati di
   risposta confermati e strumenti di test. Un tema su cui vorremmo
   coordinarci in particolare è il TLS. Il tuo README dice che il client deve
   accettare il certificato del server. Noi stiamo provando se basta installare
   una CA locale con name constraint nell'archivio certificati dell'utente
   Windows, cosa che eviterebbe di modificare l'eseguibile. Condivideremo il
   risultato in ogni caso.

Grazie ancora, e nessuna pressione. Capisco se preferisci lasciare le cose come stanno.
