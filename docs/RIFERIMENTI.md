# Riferimenti open source e cosa ne abbiamo ricavato

Sono emulatori Blaze per Anthem e per altri titoli EA, e servono a ridurre le
ipotesi. Il codice di Re-Anthem è scritto da zero: da questi progetti sono stati
ricavati solo fatti sul protocollo, cioè layout, numerazioni, nomi dei campi e percorsi.

| Progetto | Gioco | Licenza | Cosa abbiamo ricavato |
|---|---|---|---|
| [ZamboniDevelopment/BlazeSDK](https://github.com/ZamboniDevelopment/BlazeSDK) | BF3/BF4 e altri | MIT | Layout esatto del FireFrame legacy (msg_type/user_index, options, msg_num a 20 bit, jumbo, contesto) e numerazione dei tipi TDF 0–11 |
| [ceinydO/fifa17-ps3-online](https://github.com/ceinydO/fifa17-ps3-online) | FIFA 17 | MIT | Header Fire2 a 16 byte verificato su catture reali; tipi di messaggio PING (4) e PING_REPLY (5) |
| [KingSplugorf/anthem-serv](https://github.com/KingSplugorf/anthem-serv) | **Anthem** | **nessuna** (codice non riutilizzabile) | Host, porte, redirector HTTPS/XML, comandi Blaze, servizi BIGS: vedi [PROTOCOLLO_ANTHEM.md](PROTOCOLLO_ANTHEM.md) |
| [ByxkDev/Frostbite-3](https://github.com/ByxkDev/Frostbite-3) | Battlefield 4 | GPL-3.0 | Redirector su `gosredirector.ea.com:42127` con TLS 1.0–1.2; Blaze principale su 33152 per BF4 |

## Conclusioni applicate al codice

- **Fire2:** il layout che avevamo ipotizzato coincide con quello verificato su FIFA 17.
  Aggiunti PING/PING_REPLY: prima un PING (tipo 4) veniva scambiato per una richiesta.
- **Legacy:** riscritto secondo BlazeSDK. Prima user_index, i bit alti di msg_num e il
  contesto opzionale venivano persi.
- **TDF:** aggiunto TIME_VALUE (0xB). Il tipo 0x7 è ambiguo tra le implementazioni
  (lista di varint oppure "variable"): resta da verificare su Anthem.

## Pista TLS da verificare

Il progetto BF4 usa un certificato modificato, generato con una guida della community
basata su un difetto noto delle vecchie versioni di ProtoSSL, la libreria TLS di EA
(DirtySDK). Il difetto permetteva ai client di accettare certificati non firmati da EA.

**Domanda aperta per Anthem:** la versione di DirtySDK inclusa nel client del 2019
ha ancora quel difetto, o è stato corretto? Se è stato corretto, il TLS resta il blocco
principale descritto in [RICERCA.md](RICERCA.md).
