# Bolle e fatture

Confronta l'ordine, la bolla e la fattura di un fornitore e dice **cosa non torna e di quanti euro**. Prepara la mail di contestazione, ma decide sempre una persona.

*Progetto dimostrativo di Daniel Ciafro: aziende, documenti e prezzi sono inventati. Mai usato su documenti veri.*

![La pagina con una differenza di prezzo: ordinato a 79,00 euro, fatturato a 86,50](docs/schermata.png)

## Come funziona

1. **Legge** testo, e-mail, PDF, foto e fatture elettroniche (`.xml` e `.xml.p7m`).
2. **Controlla la lettura**: ogni valore viene cercato nel testo originale. Se non si ritrova diventa "da controllare" e resta fuori dai conti.
3. **Confronta** quantità, prezzi, IVA e totali. I conti li fa il codice, non l'IA.
4. **Prepara la mail** al fornitore, con le cifre e la riga del documento.
5. **Una persona approva, corregge o rifiuta.** Le righe approvate si scaricano in Excel.

## Come provarlo

Servono Git e Python 3.11 o più nuovo. Nessuna chiave, nessun abbonamento.

```
git clone https://github.com/Daniel5569/bolle-e-fatture.git
python -m pip install -r bolle-e-fatture/requirements.txt
python bolle-e-fatture/avvia.py
```

Si apre `http://127.0.0.1:8010` con 12 pratiche di prova. Per fermarlo: Ctrl+C.

## I numeri

| Prova con un modello vero (`claude-haiku-5-5`) | Risultato |
|---|---|
| Pratiche inventate | 26 |
| Errori trovati | **18 su 18** |
| Falsi allarmi | 11 |
| Test automatici | 212, tutti superati |

## Fatto con

Python, FastAPI, Pydantic, SQLite. In più, se servono: LangGraph e un flusso n8n.

## Cosa non fa ancora

- Non è mai stato provato su documenti o foto veri.
- Per leggere ordini e bolle nuovi serve un modello di IA ([come si collega](docs/DETTAGLI.md#collegare-un-modello)). Le fatture elettroniche le legge il codice da solo.
- Non gestisce sconti in riga, più aliquote IVA e note di credito. Nelle fatture elettroniche li segnala o li rifiuta.
- Non ha password: risponde solo dal computer su cui gira.

## Per chi vuole i dettagli

- [Dettagli tecnici, tutte le prove e i limiti](docs/DETTAGLI.md): modelli, foto, fattura elettronica, n8n, cancellazione dei dati
- [Il flusso con LangGraph](LANGGRAPH.md)

## Licenza

Il codice si può leggere e provare. Per usarlo in un'azienda o in un altro prodotto, scrivere a Daniel Ciafro.
