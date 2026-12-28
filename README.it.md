# Bolle e fatture

*[Read in English](README.md)*

Confronta l'ordine, la bolla, la fattura e l'eventuale nota di credito di un fornitore e dice **cosa non torna e di quanti euro**. Prepara la mail di contestazione, ma decide sempre una persona.

![La pagina con una differenza di prezzo: ordinato a 79,00 euro, fatturato a 86,50](docs/schermata.png)

## Come funziona

1. **Legge** testo, e-mail, PDF, foto e fatture elettroniche (`.xml` e `.xml.p7m`).
2. **Controlla la lettura**: ogni valore viene cercato nel testo originale. Se non si ritrova diventa "da controllare" e resta fuori dai conti.
3. **Confronta** quantità, prezzi netti dopo gli sconti, IVA per aliquota, totali e note di credito. I conti li fa il codice, non l'IA.
4. **Prepara la mail** al fornitore, con le cifre e la riga del documento.
5. **Una persona approva, corregge o rifiuta.** Le righe approvate si scaricano in Excel.

## Come provarlo

Servono Git e Python (le prove automatiche girano con il 3.13). Nessuna chiave, nessun abbonamento.

```
git clone https://github.com/Daniel5569/bolle-e-fatture.git
python -m pip install -r bolle-e-fatture/requirements.txt
python bolle-e-fatture/avvia.py
```

Si apre `http://127.0.0.1:8010` con 12 pratiche di prova. Per fermarlo: Ctrl+C.

## I numeri

| Prova con un modello vero (`claude-haiku-5-5`) | Risultato |
|---|---|
| Pratiche di prova | 26 |
| Errori trovati | **18 su 18** |
| Falsi allarmi | 11 |
| Test automatici | 247, su Linux e Windows |

La prova col modello vero è del 22/12/2026, prima di sconti, aliquote per riga e note di credito: dopo, le istruzioni al modello sono cambiate e non è stata rifatta.

## Fatto con

Python, FastAPI, Pydantic, SQLite. In più, se servono: LangGraph e un flusso n8n.

## Cosa non fa ancora

- Aziende, documenti e prezzi degli esempi sono di fantasia: su documenti veri va ancora misurato.
- Per leggere ordini e bolle nuovi serve un modello di IA ([come si collega](docs/DETTAGLI.md#collegare-un-modello)). Le fatture elettroniche le legge il codice da solo.
- Uno sconto in euro (non in percentuale) lo guarda una persona. La nota di credito va caricata insieme alla sua fattura.
- Non converte unità di misura e non permette di correggere un campo letto male.
- Non ha password: risponde solo dal computer su cui gira.

## Per chi vuole i dettagli

- [Dettagli tecnici, tutte le prove e i limiti](docs/DETTAGLI.md): modelli, foto, fattura elettronica, n8n, cancellazione dei dati
- [Il flusso con LangGraph](LANGGRAPH.md)

## Licenza

Il codice si può leggere e provare. Per usarlo in un'azienda o in un altro prodotto, scrivere a Daniel Ciafro.
