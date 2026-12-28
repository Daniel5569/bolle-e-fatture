"""Le righe delle pratiche approvate in un foglio Excel, da portare in un altro programma.

Escono solo le pratiche che una persona ha approvato. Un dato "da controllare" resta vuoto e viene detto nella sua riga.
"""
import io
import re
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .confronta import ETICHETTE
from .numeri import data, in_parole, numero

FOGLI = (("fattura", "Fatture"), ("ordine", "Ordini"), ("ddt", "DDT"), ("nota", "Note di credito"))
COLONNE = (("Pratica", 34), ("Fornitore", 30), ("Partita IVA", 17), ("Numero documento", 18), ("Data documento", 16),
           ("Ordine citato", 18), ("DDT citato", 14), ("Riga", 7), ("Codice articolo", 18), ("Descrizione", 38),
           ("Unità di misura", 16), ("Quantità", 11), ("Prezzo unitario", 15), ("Sconti", 18), ("Importo riga", 14),
           ("Aliquota IVA %", 14), ("Dati da controllare", 34), ("Punti segnalati nella pratica", 50),
           ("Approvata da", 22), ("Approvata il", 18))
NUMERI = {"quantita", "prezzo_unitario", "importo", "aliquota_iva"}
BUONI = ("ok", "facoltativo", "assente")
CONTROLLO = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def _righe(p, tipo):
    doc = p["documenti"][tipo]
    fonte, xml = doc["fonte"], doc.get("xml")
    ultima = [r for r in p["registro"] if r["azione"] == "approva"][-1]
    aperti = "; ".join(d["titolo"] for d in p["differenze"] if d["livello"] != "nota")

    def leggi(percorso, dubbi):
        f, campo = fonte[percorso], percorso.split(".")[-1]
        if f["stato"] not in BUONI:
            dubbi.append(ETICHETTE[campo])
            return None
        v = f["valore"]
        if not v:
            return None
        if campo in NUMERI or campo == "data":
            n = data(v) if campo == "data" else numero(v) if numero(v) is not None else in_parole(v)
            if n is None:
                dubbi.append(ETICHETTE[campo])
            return n
        return v

    for i, _ in enumerate(doc["dati"]["righe"]):
        dubbi, x = [], xml["righe"][i] if xml else {}
        testata = [leggi(c, dubbi) for c in ("fornitore", "numero", "data", "riferimento_ordine")]
        riga = {c: leggi(f"righe.{i}.{c}", dubbi) for c in ("codice", "descrizione", "quantita", "prezzo_unitario", "importo")}
        if xml:
            sconti, iva = x.get("sconti"), numero(x["aliquota_iva"])
        else:
            sconti = leggi(f"righe.{i}.sconto", dubbi) if f"righe.{i}.sconto" in fonte else None
            sua = f"righe.{i}.aliquota_iva"
            iva = leggi(sua if fonte.get(sua, {}).get("valore") else "aliquota_iva", dubbi)
        yield [p["nome"], testata[0], xml and xml["partita_iva"], *testata[1:],
               xml and ("; ".join(d["numero"] for d in xml["ddt"]) or None),
               int(x["linea"]) if x.get("linea", "").isdigit() else i + 1, riga["codice"], riga["descrizione"], x.get("unita"),
               riga["quantita"], riga["prezzo_unitario"], sconti, riga["importo"], iva,
               ", ".join(dict.fromkeys(dubbi)) or None, aperti or None, ultima["chi"],
               datetime.fromisoformat(ultima["quando"]).replace(tzinfo=None)]


def scrivi(pratiche: list[dict]) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    testa, giallo = PatternFill("solid", fgColor="0F3D3A"), PatternFill("solid", fgColor="FFEAA3")
    for tipo, titolo in FOGLI:
        ws = wb.create_sheet(titolo)
        ws.append([c for c, _ in COLONNE])
        for p in pratiche:
            for riga in _righe(p, tipo) if tipo in p["documenti"] else ():
                n = ws.max_row + 1
                for i, v in enumerate(riga, 1):
                    c = ws.cell(n, i)
                    if isinstance(v, str):
                        # I testi vengono da estranei. Restano testo anche se iniziano con = + - @: mai formule.
                        c.value = CONTROLLO.sub("", v)[:32_000]
                        c.data_type, c.quotePrefix = "s", True
                    else:
                        c.value = v
                ws.cell(n, 5).number_format, ws.cell(n, 20).number_format = "dd/mm/yyyy", "dd/mm/yyyy hh:mm"
                for i in (17, 18):
                    if riga[i - 1]:
                        ws.cell(n, i).fill = giallo
        for i, (_, largo) in enumerate(COLONNE, 1):
            ws.column_dimensions[get_column_letter(i)].width = largo
            ws.cell(1, i).fill, ws.cell(1, i).font = testa, Font(color="FFFFFF", bold=True)
        ws.freeze_panes, ws.auto_filter.ref = "A2", ws.dimensions
    wi = wb.create_sheet("Come leggere")
    wi.column_dimensions["A"].width = 110
    for t in ("Qui ci sono solo le pratiche approvate da una persona. Una riga per ogni articolo.",
              "Approvare una pratica non corregge il documento: se la fattura ha un prezzo sbagliato, qui c'è il prezzo sbagliato. "
              "La colonna \"Punti segnalati nella pratica\" dice che cosa non tornava.",
              "\"Dati da controllare\": valori che il programma non ha potuto confermare. La cella è lasciata vuota.",
              "Partita IVA, unità di misura e DDT citato ci sono solo per le fatture elettroniche.",
              "Il prezzo unitario è quello scritto nel documento, prima degli sconti. L'importo di riga è dopo gli sconti.",
              "Il file non è stato provato con un gestionale: prima di importarlo controllare colonne e formati."):
        wi.append([t])
        wi.cell(wi.max_row, 1).alignment = Alignment(wrap_text=True, vertical="top")
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()
