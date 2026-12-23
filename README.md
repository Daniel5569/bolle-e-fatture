# Bolle e fatture: trova cosa non torna, una persona decide

Arrivano ordine, DDT e fattura di un fornitore. Il programma li legge, li confronta e dice cosa non torna, di quanti
euro e su quale riga. Prepara anche la mail al fornitore, ma non la manda: una persona approva, corregge o rifiuta.
Legge testo, e-mail, PDF, foto e la fattura elettronica italiana (`.xml` e `.xml.p7m`). Le righe approvate si scaricano in Excel.

![La pagina con una differenza di prezzo: ordinato a 79,00 euro, fatturato a 86,50](docs/schermata.png)

## Come provarlo in 3 comandi

Servono Git e Python 3.11 o più nuovo (provato con 3.13 su Windows 11). Nessuna chiave, nessun abbonamento.

```
git clone https://github.com/Daniel5569/bolle-e-fatture.git
python -m pip install -r bolle-e-fatture/requirements.txt
python bolle-e-fatture/avvia.py
```

Si apre `http://127.0.0.1:8010` con 12 pratiche di prova. Per fermarlo: Ctrl+C. Su Mac e Linux il comando può chiamarsi `python3`.

## Cosa aspettarsi

- **È un progetto dimostrativo** di Daniel Ciafro: aziende, documenti e prezzi sono inventati. Mai usato su documenti veri.
- **Nelle prove con un modello vero** (26 pratiche inventate, 18 errori messi apposta) ha trovato 18 errori su 18, con 11 falsi
  allarmi. [Numeri completi e limiti](#cosa-è-provato-22122026).
- **Senza un modello collegato** funzionano le 12 pratiche di prova (il programma rilegge le risposte vere del modello,
  registrate il 22/12/2026) e le fatture elettroniche, che legge il codice. Per ordini e DDT nuovi serve un modello.

## Collegare un modello

I comandi da qui in poi si lanciano dalla cartella del progetto (`cd bolle-e-fatture`).

Si sceglie con le variabili d'ambiente (esempio in `configurazione.esempio`; il file non viene letto da solo).

| `MOTORE` | Cosa usa | Altre variabili |
|---|---|---|
| `esempi` (di base) | nessun modello, solo le 12 pratiche registrate | |
| `api` | qualunque servizio compatibile con le API OpenAI, anche un modello su questo computer | `MODELLO_URL` (https, finisce con `/v1`), `MODELLO_NOME`, `MODELLO_CHIAVE` se serve |
| `claude` | la riga di comando `claude -p`, **solo per le prove** | `DOCUMENTI_INVENTATI=si`, `MODELLO_NOME` (di base `haiku`) |

`MIA_AZIENDA` è il nome di chi compra: va impostato, perché senza il modello a volte lo scambia per il fornitore.
Altre: `PORTA` (8010), `ARCHIVIO` (file SQLite), `CANCELLA_DOPO_MESI` (spento), `SENZA_BROWSER=1`.

Con `api` e `claude` il testo dei documenti, o la foto, viene mandato al servizio scelto.
Per le foto serve un modello che legge le immagini.

- L'indirizzo del modello deve essere https; in http si accetta solo un modello su questo stesso computer.
- Il programma non può sapere se un documento è vero. Per questo `claude` parte solo se chi lo usa dichiara che i documenti sono inventati.
- Alcuni modelli rifiutano il parametro `temperature`: si riprova una volta senza, e il programma se lo ricorda finché resta
  acceso. Senza quel parametro due letture dello stesso documento possono essere un po' diverse. Provato solo con un servizio finto.

### Rifare le prove con un altro modello

```
python prove/confronta_modelli.py --base-url https://indirizzo-del-servizio/v1 --modello nome-del-modello
```

Rilegge le 26 pratiche di testo (77 documenti) e scrive una pagina con i numeri accanto a quelli di Haiku, in
`prove/risultati/confronto/<modello>/`. La chiave si legge solo dalla variabile d'ambiente `MODELLO_CHIAVE`: non viene
stampata e non finisce nei file. Prima fa una lettura di prova e dice se tutto va (`--solo-prova` si ferma lì).
Se il servizio è occupato o cade riprova, poi si ferma; lo stesso comando riprende da dove era.
Se il modello non accetta il formato strutturato si passa al JSON semplice, poi al testo.
Per i modelli che ragionano: `--max-token` (8000) comprende il ragionamento; con Qwen si può spegnere con
`--extra '{"chat_template_kwargs": {"enable_thinking": false}}'`, se il servizio lo accetta.

## Come funziona

1. **Legge** (`bolle/estrai.py`). Il modello copia i campi come sono scritti e risponde in JSON. Lo schema è
   controllato; se la risposta non lo rispetta si riprova una volta, poi errore.
2. **Non si fida** (`bolle/fonte.py`). Ogni valore viene cercato nel testo originale. Se non c'è, o se non sta
   accanto al suo articolo, diventa "da controllare" e resta fuori dai conti.
3. **Confronta** (`bolle/confronta.py`). Quantità, prezzi, IVA e totali: solo codice, nessun modello.
   Ogni differenza indica la riga del documento.
4. **Prepara la mail** (`bolle/posta.py`). Testo composto dal codice, con le cifre del confronto.
5. **Una persona decide**. Nome obbligatorio; il registro non si può modificare, e se ne va solo insieme alla sua pratica.

## Cancellare una pratica

Il pulsante "Cancella questa pratica…" chiede il nome di chi cancella e una conferma. Non si torna indietro.

- **Se ne va**: documenti e foto, dati letti, differenze, mail preparata, decisioni e note del registro, lo stato salvato dal
  flusso LangGraph. La pratica non esce più nei prossimi Excel. Lo spazio nel file viene sovrascritto.
- **Resta una riga sola**: numero della pratica, data e ora, chi ha cancellato, se a mano o in automatico. Serve a dimostrare che la
  cancellazione è stata fatta e a spiegare il numero che manca. Il nome della pratica non c'è. Il numero non viene riusato.
- **Il programma non arriva** ai fogli Excel già scaricati, alle mail spedite, alle copie di sicurezza e alle tracce che il disco
  può conservare. Vanno tolti a mano.
- **Automatica**: `CANCELLA_DOPO_MESI=12` toglie ogni pratica 12 mesi dopo il caricamento, **anche se nessuno l'ha ancora decisa**.
  Spenta di base. Controlla all'avvio e ogni ora: se il programma resta spento, non cancella niente. La pagina dice se è accesa.
- I flussi LangGraph interrotti prima di arrivare in archivio non hanno una pratica: per toglierli si cancella `grafo.db`.

## Fattura elettronica (XML)

La legge il codice (`bolle/fatturapa.py`), senza modello: niente costi, niente dati che escono, nessun valore inventato.
Formato FatturaPA 1.2, `.xml` e `.xml.p7m`. Nomi dei campi dallo
[schema ufficiale 1.2.3](https://www.fatturapa.gov.it/export/documenti/fatturapa/v1.4/Schema_VFPR12_v1.2.3.xsd), regole di calcolo
dall'[elenco controlli SdI 2.0](https://www.fatturapa.gov.it/export/documenti/fatturapa/v1.4/Elenco-Controlli-versione-2.0.pdf).

- **Legge**: fornitore, partita IVA, numero, data, righe (codici, descrizione, quantità, unità, prezzo, sconti, totale, IVA),
  riepilogo IVA, totale, ordini e DDT citati. Con più codici per riga usa quello che si ritrova nell'ordine o nel DDT.
- **Controlla in più**: il numero del DDT citato, i conti degli sconti, i conti di ogni aliquota IVA.
- **Passa a una persona**: sconti in riga (il prezzo scontato **non** viene confrontato con l'ordine), righe senza codice o
  senza quantità, più ordini o più DDT, più aliquote, operazioni senza IVA, bollo, ritenute, cassa, spese accessorie.
- **Rifiuta con un errore**: più fatture nello stesso file, note di credito e altri tipi (accetta TD01, TD24, TD25), fattura
  semplificata, valute diverse dall'euro.
- **La firma del `.p7m` non viene controllata**: la fattura viene solo estratta, e la pagina lo dice.
- **Sicurezza**: ogni XML con un DOCTYPE viene rifiutato (quindi niente entità, interne o esterne); massimo 5 MB e 1000 righe.
- Se l'XML dice che un ordine o un DDT riguarda solo alcune righe, lo mostra ma non lo usa nel confronto.

**Prova del 23/12/2026**: 8 fatture inventate, valide per lo schema ufficiale, soluzioni in git prima del programma. 232 campi
giusti su 232, 7 segnalazioni attese su 7, nessuna di troppo. Vale meno di quanto sembra: le ha scritte la stessa mano che ha
scritto il programma. **Nessuna fattura vera è stata provata.** Si rifà con `python prove/prova_xml.py`.

## Excel delle righe approvate

Il pulsante "Scarica Excel" (`/api/approvate.xlsx`) dà una riga per articolo, solo delle pratiche approvate adesso: fogli
Fatture, Ordini e DDT, colonne in italiano. I testi restano testo anche se iniziano con `=`, `+`, `-` o `@`.

- **Approvare non corregge**: se la fattura ha un prezzo sbagliato, nel foglio c'è quel prezzo, e una colonna dice che cosa non tornava.
- I valori non confermati restano vuoti e sono elencati nella loro riga.
- Se il foglio viene salvato in CSV e riaperto, la protezione dalle formule si perde.
- Non è stato provato con nessun gestionale.

## Foto e scansioni

Si possono caricare JPG, PNG e PDF senza testo (massimo 10 MB, 5 pagine). In una foto non c'è un testo in cui cercare
i valori, quindi il modello la legge due volte, in due richieste che non si vedono fra loro: prima trascrive la pagina,
poi compila i campi guardando di nuovo la foto. Il codice confronta. Dove le due letture non coincidono il campo è
"da controllare" e resta fuori dai conti. Le scritte a penna vengono segnalate e mai usate nei conti.

**È un controllo più debole di quello sul testo.** Il modello è lo stesso: se sbaglia due volte nello stesso modo,
l'errore passa. Nella prova è successo una volta. Per questo la foto resta accanto ai dati.

**Prova del 22/12/2026**, `claude-haiku-5-5`: 8 pratiche nuove (24 documenti), 5 con un errore e 3 giuste, soluzioni in git
prima della prova. Le foto sono costruite al computer: storte, con ombra, sfocate, con un timbro, piegate, con scritte a mano.

| Una misura sola | |
|---|---|
| Campi giusti | 527 su 532 |
| Campi sbagliati o non letti, fermati | 4 |
| Campi sbagliati **passati per buoni** | **1** (numero d'ordine OF/1193 invece di OF/1183, foto sfocata) |
| Errori trovati | 5 su 5 |
| Falsi allarmi | **7**, in 3 pratiche |
| Tempo medio per documento | 4,7 s |

- Sulle 3 pratiche giuste, 2 hanno dato falsi allarmi (3 ciascuna). Il settimo è una firma letta come scritta a mano.
- **Una scritta a mano è sfuggita**: "chiamare Paolo", in una foto scura e sfocata, è stata presa per una firma.
- Due correzioni fatte dopo: un codice "da controllare" faceva sembrare la merce non consegnata, con 45,60 euro di
  differenza dati per certi; e adesso anche una firma viene detta a chi decide. Con le stesse risposte i falsi allarmi
  sono 6: non vale come prova nuova.
- Per vedere le 8 pratiche senza modello: `python prove/mostra_foto.py`.

## Vecchi cataloghi

`python -m bolle.catalogo CARTELLA_FOTO CARTELLA_USCITA` legge le pagine fotografate di un catalogo e scrive un foglio
Excel e una pagina web con ricerca: codice, nome, misure, anno, e per ogni riga la pagina da cui viene, con la foto accanto.
Serve `MOTORE=claude` oppure `MOTORE=api`. Il controllo è lo stesso delle foto, con gli stessi limiti.

**Prova del 22/12/2026** su 10 pagine di un catalogo di ricambi inventato: 124 articoli, 490 dati stampati leggibili e 6
coperti da una macchia o assenti.

| | Prima e unica prova | Stesse risposte, confronto corretto dopo |
|---|---|---|
| Dati giusti | 480 su 490 | 489 su 490 |
| Sbagliati o non letti, fermati | 10 | 1 |
| Sbagliati passati per buoni | 0 | 0 |
| Segnati "da controllare" | 56, di cui 40 erano giusti | 7 |

La seconda colonna non è una prova: il confronto è stato corretto dopo aver visto quelle pagine (schede trascritte su più
righe, virgolette "come sopra"). Su pagine nuove ci si può aspettare qualcosa fra le due.

![Il catalogo con la foto accanto](docs/catalogo.png)

## Cosa è provato (22/12/2026)

**Con un modello vero**, `claude-haiku-5-5` tramite `claude -p`. Le soluzioni sono state scritte prima di ogni prova.

| | 12 pratiche, primo giro | 6 pratiche nuove, più difficili | 8 pratiche nuove, 6 con l'ordine in una mail |
|---|---|---|---|
| Programma | prima versione | dopo la 1ª correzione | dopo la 2ª correzione |
| Documenti | 35 | 18 | 24 |
| Campi giusti | 586 su 588 | 297 su 300 | 399 su 400 |
| Errori trovati | 8 su 8 | 5 su 5 | 5 su 5 |
| Falsi allarmi | **4**, in 2 pratiche | **4**, in 2 pratiche | **3**, in 2 pratiche |
| Valori che nel testo non ci sono | 0 su 541 | 0 su 243 | 1 su 329 |
| Tempo medio per documento | 3,9 s | 4,0 s | 4,0 s |

Ogni colonna è la prima e unica lettura di pratiche mai viste prima dal programma.

- **Prima correzione.** In due ordini il modello ha preso chi compra per il fornitore: ora c'è `MIA_AZIENDA`.
- **Seconda correzione**, sugli ordini scritti come e-mail. Il numero d'ordine: una volta era finito fra i riferimenti,
  una volta non era stato letto. Le quantità a parole ("quindici", "due"): ora le converte il codice
  (`bolle/numeri.py`), e accanto al numero resta sempre scritto l'originale. Se c'è un dubbio ("una decina") non converte.
- **I tre falsi allarmi rimasti.** In una mail con le frasi spezzate, la quantità sta sulla riga *sopra* il codice e il
  controllo guarda solo da lì in giù (2; il limite era noto prima della prova). In un'altra il modello ha copiato
  "due e cinquanta" invece di "due euro e cinquanta" (1): è il valore che nel testo non c'è, e il programma l'ha fermato.
  Non sono stati corretti.
- **Pratiche rilette dopo le correzioni**: le 12 danno 588 campi su 588 e nessun falso allarme, le 6 danno 300 su 300 e
  nessun falso allarme. Vale poco come prova, perché le correzioni sono nate da lì: dice solo che niente si è rotto.
- **Con un modello open source piccolo**, Qwen3 4B compresso a 4 bit, su un computer di casa (scheda RX 580 da 4 GB,
  llama.cpp di LM Studio, ragionamento spento), una lettura sola delle stesse 26 pratiche: 946 campi giusti su 1288,
  16 errori trovati su 18, **306 falsi allarmi** in 25 pratiche su 26, 18,8 secondi a documento. I campi scritti nei
  documenti li copia bene (925 su 948); il guaio sono quelli vuoti, che riempie 319 volte su 340 con conti suoi o pezzi di altre
  colonne. Il controllo ne ferma la maggior parte, ma 83 campi sbagliati passano per buoni. **Così non è utilizzabile.**
  Dopo la prova il programma tratta la parola "null" come vuoto: sulle stesse risposte darebbe 961 campi e 291 falsi
  allarmi, quindi cambia poco. I numeri salvati sono quelli di prima.
- Un documento conteneva istruzioni per ingannare il programma: il modello le ha ignorate. È un caso solo.
- Risposte grezze, misure e campi sbagliati sono in `prove/risultati/`.

**Test automatici**: `python -m pytest`, 212 superati su 212 (23 richiedono `requirements-langgraph.txt`, senza si saltano). Usano un modello finto e un server API finto.

**A mano, nel browser**: approvazione, correzione, registro, errore senza nome, vista da telefono, una pratica
nuova caricata da file e letta dal modello.

## Cosa NON è provato

- **Il motore `api` con un servizio a pagamento su internet.** Provato con un modello vero sullo stesso computer e contro un
  server finto. I numeri valgono per il modello usato: con un altro vanno rifatti (`prove/confronta_modelli.py`).
- **Il flusso n8n fuori dal mio computer**: con un server di posta vero, aperto da un'altra rete, con l'editor aperto.
- **Foto vere.** Quelle della prova sono costruite al computer, con carattere stampato e tabelle ordinate. Niente telefoni
  veri, carta termica, moduli compilati a penna, pagine di libro curve.
- **Il motore `api` con le foto**: provato solo contro un server finto.
- Documenti veri. Quelli di prova sono pochi, corti e scritti dalla stessa mano che ha scritto il programma.

## Cosa NON fa

- Non controlla la firma digitale e non divide i lotti di fatture elettroniche. Non legge le foto HEIC dell'iPhone: vanno salvate in JPG.
- Non interpreta le scritte a mano: le segnala, quando le vede.
- Non si accorge da solo se in una foto salta un'intera riga: di solito lo mostrano i totali o il confronto fra i documenti.
- Non gestisce sconti in riga, più aliquote IVA, spese di trasporto, note di credito, unità di misura diverse. Nelle fatture
  elettroniche sconti, aliquote e spese vengono segnalati, le note di credito rifiutate; le unità di misura non sono confrontate.
- Non controlla che la fattura sia intestata all'azienda giusta.
- Non permette di correggere un campo letto male: si può correggere solo la mail.
- Non converte quantità vaghe ("una decina") né prezzi dubbi ("tre euro e cinque"): li lascia a una persona.
- Non manda la mail e non parla con il gestionale: dà un file Excel.
- Non ha password: risponde solo dal computer su cui gira. Il nome di chi decide è scritto a mano.

## n8n

![Disegno del flusso](docs/flusso-n8n-disegno.png)

Cinque nodi, con le note dentro il flusso (`n8n/bolle-e-fatture.json`). L'immagine è un disegno: l'editor di n8n
chiede di creare un utente, e per la prova non è stato creato.

**Eseguito il 22/12/2026 con n8n 2.50.18** (Node 26.14, Windows 11), importato e attivato da riga di comando, con il
modello vero e un server di posta finto in locale:

| Prova | Esito |
|---|---|
| Prezzo sbagliato, clic su Approva | mail con i 60,00 euro di differenza; pratica "approvata" nel registro |
| Prezzo sbagliato, clic su Rifiuta | mail con i 16,50 euro di differenza; pratica "rifiutata" nel registro |
| Tutto torna, clic su Approva | mail "nessuna differenza da segnalare"; pratica "approvata" |
| Secondo clic sullo stesso link | nessun effetto |
| Richiesta senza documenti | il flusso si ferma con un errore, nessuna mail |

La copia provata aveva due differenze dal file: il programma sulla porta 8020 (la 8010 era occupata) e le credenziali
del server di posta finto. Mail ricevute, registro e script sono in `prove/risultati/n8n/`.

**Per usarlo**: importare il file, mettere indirizzi e credenziali SMTP nel nodo "Chiedi a una persona", attivarlo.

**Limiti da conoscere prima**
- Se la lettura fallisce nessuno viene avvisato: chi ha mandato i documenti ha già ricevuto "Workflow was started".
  Serve un flusso di errore di n8n che scriva a qualcuno.
- Chi ha il link può approvare: nel registro finisce l'indirizzo scritto nel flusso, non chi ha davvero cliccato.
- Il webhook non ha protezione: aggiungerla prima di esporlo. I link della mail funzionano solo da dove n8n è raggiungibile.
- Dalla mail si approva o si rifiuta; per correggere il testo si usa la pagina del programma.
- Se n8n gira in un contenitore, `127.0.0.1` va cambiato con l'indirizzo del programma.
- Con Node 26 su Windows `npm install n8n` si è fermato su un modulo per Kafka. Ha funzionato
  `npm ci --ignore-scripts` seguito da `npm rebuild sqlite3 better-sqlite3 isolated-vm`.


## Licenza

Il codice si può leggere e provare. Per usarlo in un'azienda o in un altro prodotto, scrivere a Daniel Ciafro.
