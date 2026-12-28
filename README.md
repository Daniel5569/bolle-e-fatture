# bolle-e-fatture

*[Leggi in italiano](README.it.md)*

## The problem

A small company orders goods, receives them with a delivery note, then gets an invoice. The three do not always agree: a price went up, fewer pieces arrived, a discount was not applied, the VAT is wrong. Somebody has to check line by line before paying.

This program reads the purchase order, the delivery note, the invoice and, if there is one, the credit note. It says **what does not match, by how many euros, and on which line**, and drafts the message to the supplier. A person approves, corrects or rejects. Nothing is sent on its own.

It is written for Italian documents, so the interface and the output are in Italian.

## An example

One of the sample cases: a cable ordered at 79.00 € and invoiced at 86.50 €, 8 pieces, so 60.00 € too much.

![The app showing a price difference, the highlighted invoice line and the draft message to the supplier](docs/schermata.png)

Two things it prints for invented cases from the tests:

| Situation | Output (in Italian) | In English |
|---|---|---|
| Ordered at 2.00 with a 10% discount, invoiced without it, 100 pieces | `Ordinato a 1,80 € netti (2,00 €, sconto 10%), fatturato a 2,00 €, quantità 100.` 20,00 € | 20 € too much: the discount is missing |
| Invoiced 60 € too much, a credit note gives back 40 € | `La nota di credito NC-3 ne copre 40,00 €, restano 20,00 €.` | 40 € covered, 20 € still open |

## Try it in 2 minutes

You need Git and Python (CI runs 3.13). No API key, no account.

```
git clone https://github.com/Daniel5569/bolle-e-fatture.git
python -m pip install -r bolle-e-fatture/requirements.txt
python bolle-e-fatture/avvia.py
```

It opens `http://127.0.0.1:8010` with 12 sample cases, using model answers recorded earlier. Stop it with Ctrl+C. Run the tests with `cd bolle-e-fatture`, `python -m pip install -r requirements-langgraph.txt`, `python -m pytest`.

Reading new documents needs a language model ([setup, in Italian](docs/DETTAGLI.md#collegare-un-modello)). Italian electronic invoices (FatturaPA XML) are read by code, with no model.

## How it works

1. **The model reads.** It copies each field as written (text, e-mail, PDF or photo) and returns JSON.
2. **The code does not trust it.** Every value is searched for in the source text, next to its item. If it is not there, it is marked "to check" and left out of the sums.
3. **The code compares and calculates.** Quantities, net prices after line discounts, VAT per rate, totals, credit notes. No model here.
4. **A person decides.** The decision goes into a log. Approved lines can be downloaded as Excel.

## Results

Measured on 22 December 2026 with `claude-haiku-5-5` on 26 invented text cases, each read once before the program had ever seen it:

| | |
|---|---|
| Planted errors found | 18 of 18 |
| False alarms | 11, spread over 6 cases |

Read these numbers with their limits:

- **All companies, documents and prices are invented**, written by the same person who built the program. No real company documents have been tested.
- The program was corrected twice between the three batches that make up the 26 cases.
- **Line discounts, per-line VAT and credit notes came later.** They changed the instructions sent to the model, and no real model has been run since. Their tests use a fake model: they prove the arithmetic, not the reading.
- Photos are a weaker check, because there is no source text to search: the model reads twice and code compares. In one test of 8 photo cases, 7 false alarms, and one wrong order number got through.
- A small local model (Qwen3 4B) on the same 26 cases gave 306 false alarms. It is not usable.

245 automated tests run on Linux and Windows.

## What it does not do yet

- A discount in euros (not a percentage) is shown to a person, not calculated.
- A credit note must be loaded together with its invoice. It cannot be added to a case already saved. It is matched by item code; credits for a lump sum are left to a person.
- With several VAT rates on a non-electronic invoice, only the total tax is checked, not the taxable amount of each rate.
- No unit conversion (boxes, pieces, kg), no transport costs, no manual correction of a misread field.
- No login: it only answers on the computer it runs on.

## How it is built

With an AI coding assistant in the terminal (Claude Code). I decide what to build and set the rules (the model reads, code calculates, a person decides); the agent writes code and tests; automated tests and measured runs are what I trust, not the agent's word. Commits written this way carry a `Co-Authored-By` line.

Stack: Python, FastAPI, Pydantic, SQLite. Optional: the same flow in [LangGraph](LANGGRAPH.md) and an n8n workflow.

More, in Italian: [technical details, every test run and its limits](docs/DETTAGLI.md).

## License

You may read and try the code. To use it in a company or in another product, write to Daniel Ciafro.
