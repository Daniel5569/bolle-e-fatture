"""Scrive le 12 pratiche inventate e la loro soluzione. Nessun modello coinvolto.

Aziende, codici, prezzi e numeri sono tutti inventati.
La soluzione (campi attesi ed errori attesi) nasce qui, prima di ogni prova.
"""
import json
import shutil
from decimal import Decimal
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
COMPRATORE = "Officine Bellandi Srl"


def it(v):
    return f"{Decimal(v):,.2f}".replace(",", "§").replace(".", ",").replace("§", ".")


def doc(fornitore, numero, data, righe, rif=None, iva=None, **forza):
    """righe: (codice, descrizione, quantita, prezzo o None). forza: valori sbagliati apposta."""
    r, imp = [], Decimal(0)
    for c, d, q, p in righe:
        tot = Decimal(q) * Decimal(p) if p else None
        imp += tot or 0
        r.append({"codice": c, "descrizione": d, "quantita": str(q),
                  "prezzo_unitario": it(p) if p else None, "importo": it(tot) if p else None})
    x = {"fornitore": fornitore, "numero": numero, "data": data, "riferimento_ordine": rif, "righe": r,
         "imponibile": None, "aliquota_iva": None, "iva": None, "totale": None}
    if iva is not None:
        val_iva = Decimal(forza.get("iva_scritta") or (imp * iva / 100).quantize(Decimal("0.01")))
        x.update(imponibile=it(imp), aliquota_iva=str(iva), iva=it(val_iva),
                 totale=it(forza.get("totale") or imp + val_iva))
    return x


# ---------- impaginazioni ----------
def tabella(titolo, x, extra=()):
    prezzi = any(r["prezzo_unitario"] for r in x["righe"])
    t = [x["fornitore"], "Via dei Campi 7 - 00000 Borgo Finto (RM)   P.IVA 00000000000", "",
         f"{titolo} N. {x['numero']}" + (f"   DEL {x['data']}" if x["data"] else ""),
         f"Spett.le {COMPRATORE}, Via della Prova 12, 00000 Borgo Finto (RM)"]
    if x["riferimento_ordine"]:
        t.append(f"Rif. vostro ordine {x['riferimento_ordine']}")
    t += ["", f"{'CODICE':<14}{'DESCRIZIONE':<36}{'UM':<4}{'QTA':>6}" + (f"{'PREZZO':>12}{'IMPORTO':>14}" if prezzi else "")]
    for r in x["righe"]:
        t.append(f"{r['codice']:<14}{r['descrizione']:<36}{'PZ':<4}{r['quantita']:>6}"
                 + (f"{r['prezzo_unitario']:>12}{r['importo']:>14}" if prezzi else ""))
    if x["totale"]:
        t += ["", f"{'Totale imponibile':<30}{x['imponibile']:>14}",
              f"{'IVA ' + x['aliquota_iva'] + '%':<30}{x['iva']:>14}", f"{'TOTALE DOCUMENTO':<30}EUR {x['totale']:>10}"]
    return "\n".join([*t, "", *extra]) + "\n"


def schede(titolo, x, extra=()):
    t = [f"{titolo}", f"Numero: {x['numero']}"] + ([f"Data: {x['data']}"] if x["data"] else []) + [
         f"Mittente: {x['fornitore']}", f"Destinatario: {COMPRATORE}"]
    if x["riferimento_ordine"]:
        t.append(f"Vs. ordine n. {x['riferimento_ordine']}")
    t.append("")
    for n, r in enumerate(x["righe"], 1):
        t.append(f"{n}) {r['descrizione']} - art. {r['codice']}")
        t.append(f"   Q.tà {r['quantita']} pz" + (f"   Prezzo unit. € {r['prezzo_unitario']}   Importo € {r['importo']}"
                                                   if r["prezzo_unitario"] else ""))
    if x["totale"]:
        t += ["", f"Imponibile € {x['imponibile']}", f"IVA {x['aliquota_iva']}% € {x['iva']}",
              f"Totale da pagare € {x['totale']}"]
    return "\n".join([*t, "", *extra]) + "\n"


def email(x, extra=()):
    """Ordine incollato da una e-mail: senza importi di riga e senza totali."""
    t = [f"Da: acquisti@bellandi.example", f"A: vendite@fornitore.example", f"Data: {x['data']}",
         f"Oggetto: Ordine {x['numero']}", "", f"Buongiorno {x['fornitore']},", "vi confermiamo l'ordine:", ""]
    for r in x["righe"]:
        t.append(f"- {r['quantita']} pezzi di {r['descrizione']} (cod. {r['codice']}) a {r['prezzo_unitario']} euro l'uno")
        r["importo"] = None
    for c in ("imponibile", "aliquota_iva", "iva", "totale"):
        x[c] = None
    return "\n".join([*t, "", *extra, "Grazie,", "Ufficio acquisti", COMPRATORE]) + "\n"


# ---------- le 12 pratiche ----------
def err(tipo, documento=None, euro=None):
    return {"tipo": tipo, "documento": documento, "euro": euro}


def pratiche():
    F = "Ferramenta Monteverde Srl"
    r = [("VT-0830", "Vite testa esagonale 8x30", 500, "0.18"), ("DD-0008", "Dado autobloccante M8", 500, "0.09"),
         ("RN-0816", "Rondella piana 8x16", 1000, "0.03")]
    yield "01-tutto-torna", "Ferramenta Monteverde, viteria", {
        "ordine": (tabella, "ORDINE", doc(F, "OA-2026/101", "02/12/2026", r, iva=22), ["Consegna entro il 11/12/2026."]),
        "ddt": (tabella, "DOCUMENTO DI TRASPORTO", doc(F, "1187", "09/12/2026", r, "OA-2026/101"),
                ["Colli 3   Peso kg 24,5   Porto franco"]),
        "fattura": (tabella, "FATTURA", doc(F, "2026/876", "11/12/2026", r, "OA-2026/101", 22),
                    ["Pagamento: bonifico 30 gg, scadenza 10/01/2027"])}, []

    F = "Idraulica Sorgente Snc"
    r = [("TB-22R", "Tubo rame 22 mm barra 5 m", 40, "31.50"), ("RC-22", "Raccordo a pressare 22 mm", 120, "2.35")]
    rp = [("TB-22R", "Tubo rame 22 mm barra 5 m", 25, "31.50"), r[1]]
    yield "02-consegna-parziale", "Idraulica Sorgente, consegna parziale", {
        "ordine": (schede, "ORDINE DI ACQUISTO", doc(F, "OA-2026/104", "03/12/2026", r, iva=22), []),
        "ddt": (schede, "DDT", doc(F, "554/26", "10/12/2026", rp, "OA-2026/104"),
                ["Nota: restano da consegnare 15 barre, previste a gennaio."]),
        "fattura": (schede, "FATTURA IMMEDIATA", doc(F, "318/B", "10/12/2026", rp, "OA-2026/104", 22),
                    ["Fatturata la sola merce consegnata."])}, []

    F = "Carta & Ufficio Tevere Srl"
    r = [("A4-80", "Carta A4 80 g, risma", 60, "4.10"), ("TN-1550", "Toner nero compatibile 1550", 4, "38.90"),
         ("RC-DL", "Raccoglitore dorso largo", 24, "2.75")]
    yield "03-ordine-via-email", "Carta & Ufficio Tevere, ordine via e-mail", {
        "ordine": (email, None, doc(F, "OA-2026/109", "4 dicembre 2026", r, iva=22),
                   ["Il toner ci serve prima del 15 dicembre, chiamate il 06 0000000 per lo scarico."]),
        "ddt": (schede, "Documento di trasporto", doc(F, "D-2210", "11 dicembre 2026", [r[2], r[0], r[1]], "OA-2026/109"), []),
        "fattura": (tabella, "FATTURA", doc(F, "FT-1904", "14 dicembre 2026", [r[1], r[2], r[0]], "OA-2026/109", 22),
                    ["Vi ricordiamo il nuovo listino: risma A4 a 4,35 dal 1 gennaio 2027."], "pdf")}, []

    F = "Legnami Alta Valle Spa"
    r = [("PN-MULT18", "Pannello multistrato 18 mm", 75, "46.80"), ("TR-ABE100", "Trave abete 100x100x4000", 110, "28.00")]
    yield "04-importi-grandi", "Legnami Alta Valle, importi grandi", {
        "ordine": (tabella, "CONFERMA D'ORDINE", doc(F, "2026-0115", "01/12/2026", r, iva=22), ["Sconto già compreso nei prezzi."]),
        "ddt": (tabella, "D.D.T.", doc(F, "3021", "12/12/2026", r, "2026-0115"),
                ["Peso lordo kg 4.180   Colli 6   Vettore: Trasporti Finti Srl, targa XX000XX"]),
        "fattura": (schede, "Fattura differita", doc(F, "V1/2290", "15/12/2026", r, "2026-0115", 22),
                    ["Acconto già versato € 1.000,00 da detrarre al saldo.", "Scadenza 31/01/2027"])}, []

    F = "Elettroforniture Lario Srl"
    r = [("IN-MT16", "Interruttore magnetotermico 16 A", 30, "11.40"), ("CV-3G25", "Cavo 3G2,5 matassa 100 m", 8, "79.00")]
    r2 = [r[0], ("CV-3G25", "Cavo 3G2,5 matassa 100 m", 8, "86.50")]
    yield "05-prezzo-cambiato", "Elettroforniture Lario, materiale elettrico", {
        "ordine": (tabella, "ORDINE", doc(F, "OA-2026/112", "04/12/2026", r, iva=22), []),
        "ddt": (tabella, "DOCUMENTO DI TRASPORTO", doc(F, "778", "10/12/2026", r and [(c, d, q, None) for c, d, q, _ in r], "OA-2026/112"), []),
        "fattura": (tabella, "FATTURA", doc(F, "1533/2026", "14/12/2026", r2, "OA-2026/112", 22),
                    ["Pagamento a 60 gg data fattura."], "pdf")}, [err("prezzo", "fattura", "60.00")]

    F = "Imballaggi Pontino Srl"
    r = [("SC-403030", "Scatola cartone 40x30x30", 400, "0.92"), ("NA-50T", "Nastro adesivo trasparente 50 mm", 72, "1.65")]
    rd = [("SC-403030", "Scatola cartone 40x30x30", 350, None), ("NA-50T", "Nastro adesivo trasparente 50 mm", 72, None)]
    yield "06-quantita-diversa", "Imballaggi Pontino, scatole e nastro", {
        "ordine": (email, None, doc(F, "OA-2026/115", "07/12/2026", r, iva=22), []),
        "ddt": (tabella, "DDT", doc(F, "2026/3391", "11/12/2026", rd, "OA-2026/115"), ["Bancali 2   Peso kg 210"]),
        "fattura": (schede, "FATTURA", doc(F, "2026/2047", "15/12/2026", r, "OA-2026/115", 22), [])}, [
        err("quantita", "fattura", "46.00")]

    F = "Detergenti Aurelia Sas"
    r = [("DP-5L", "Detergente pavimenti 5 L", 20, "9.80"), ("CM-800", "Carta mani 800 strappi", 36, "3.20")]
    yield "07-riga-in-piu", "Detergenti Aurelia, prodotti per pulizie", {
        "ordine": (schede, "ORDINE", doc(F, "OA-2026/118", "09/12/2026", r, iva=22), []),
        "ddt": (schede, "Documento di trasporto (DDT)", doc(F, "0912", "14/12/2026", [(c, d, q, None) for c, d, q, _ in r], "OA-2026/118"), []),
        "fattura": (tabella, "FATTURA", doc(F, "661", "16/12/2026", r + [("DS-SAP", "Dispenser sapone a muro", 6, "14.50")],
                                            "OA-2026/118", 22), [])}, [err("riga_in_piu", "fattura", "87.00")]

    F = "Vernici Colle Oppio Srl"
    r = [("SM-BI25", "Smalto bianco 2,5 L", 18, "27.90"), ("PR-UNI5", "Primer universale 5 L", 10, "41.00")]
    # imponibile 912,20: il 22% e' 200,68, in fattura c'e' 218,93
    yield "08-iva-sbagliata", "Vernici Colle Oppio, smalti e primer", {
        "ordine": (tabella, "ORDINE", doc(F, "OA-2026/121", "09/12/2026", r, iva=22), []),
        "ddt": (schede, "DDT", doc(F, "DT-448", "14/12/2026", [(c, d, q, None) for c, d, q, _ in r], "OA-2026/121"), []),
        "fattura": (tabella, "FATTURA", doc(F, "FV-1021", "16/12/2026", r, "OA-2026/121", 22, iva_scritta="218.93"),
                    ["Pagamento: ricevuta bancaria 30 gg"], "pdf")}, [err("iva", "fattura", "18.25")]

    F = "Cuscinetti Meridiana Srl"
    r = [("CU-6204-2RS", "Cuscinetto a sfere 20x47x14", 50, "3.60"), ("CU-6305-ZZ", "Cuscinetto a sfere 25x62x17", 30, "5.20")]
    rf = [("CU-6240-2RS", "Cuscinetto a sfere 20x47x14", 50, "3.60"), r[1]]
    yield "09-codice-scritto-male", "Cuscinetti Meridiana, ricambi", {
        "ordine": (tabella, "ORDINE", doc(F, "OA-2026/124", "10/12/2026", r, iva=22), []),
        "ddt": (tabella, "DDT", doc(F, "1450", "15/12/2026", [(c, d, q, None) for c, d, q, _ in r], "OA-2026/124"), []),
        "fattura": (schede, "FATTURA", doc(F, "905/26", "17/12/2026", rf, "OA-2026/124", 22), [])}, [
        err("codice_diverso", "fattura", "0.00")]

    F = "Tessuti da Lavoro Ombrone Srl"
    r = [("GU-NIT9", "Guanto nitrile taglia 9", 200, "1.15"), ("TU-BLU-L", "Tuta blu cotone taglia L", 12, "24.60")]
    yield "10-data-mancante", "Tessuti da Lavoro Ombrone, abbigliamento", {
        "ordine": (schede, "ORDINE", doc(F, "OA-2026/127", "10/12/2026", r, iva=22), []),
        "ddt": (tabella, "DOCUMENTO DI TRASPORTO", doc(F, "87/2026", "15/12/2026", [(c, d, q, None) for c, d, q, _ in r], "OA-2026/127"), []),
        "fattura": (schede, "FATTURA", doc(F, "430", None, r, "OA-2026/127", 22),
                    ["Merce consegnata con DDT 87/2026 del 15/12/2026.", "Scadenza pagamento: 31/01/2027"])}, [
        err("campo_mancante", "fattura")]

    F = "Gomma e Plastica Ticino Srl"
    r = [("OR-3218", "Anello OR 32x1,8 NBR", 300, "0.22"), ("TP-PVC20", "Tubo PVC 20 mm rotolo 50 m", 9, "33.00")]
    # imponibile 363,00 + IVA 79,86 = 442,86, in fattura c'e' 462,86
    yield "11-totale-che-non-torna", "Gomma e Plastica Ticino, guarnizioni", {
        "ordine": (email, None, doc(F, "OA-2026/130", "11 dicembre 2026", r, iva=22), ["Consegna al magazzino 2, portone verde."]),
        "ddt": (schede, "DDT", doc(F, "5520", "16/12/2026", [(c, d, q, None) for c, d, q, _ in r], "OA-2026/130"), []),
        "fattura": (tabella, "FATTURA", doc(F, "7718", "18/12/2026", r, "OA-2026/130", 22, totale="462.86"), [], "pdf")}, [
        err("totale", "fattura", "20.00")]

    F = "Utensileria Pratomagno Srl"
    r = [("PU-HSS10", "Punta HSS 10 mm", 25, "4.40"), ("DT-125", "Disco taglio 125 mm", 100, "1.05")]
    yield "12-ddt-mancante", "Utensileria Pratomagno, punte e dischi", {
        "ordine": (tabella, "ORDINE", doc(F, "OA-2026/133", "11/12/2026", r, iva=22), []),
        "fattura": (schede, "FATTURA", doc(F, "FA/3300", "18/12/2026", r, "OA-2026/133", 22), [])}, [
        err("documento_mancante", "ddt")]


def scrivi_pdf(percorso, testo):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(percorso), pagesize=A4, invariant=1)
    c.setFont("Courier", 8.5)
    for i, riga in enumerate(testo.split("\n")):
        c.drawString(40, 790 - i * 13, riga)
    c.save()


def main():
    base = RADICE / "dati"
    for d in ("pratiche", "soluzioni"):
        shutil.rmtree(base / d, ignore_errors=True)
        (base / d).mkdir(parents=True)
    for cartella, nome, documenti, errori in pratiche():
        dove = base / "pratiche" / cartella
        dove.mkdir()
        (dove / "nome.txt").write_text(nome + "\n", "utf-8", newline="\n")
        soluzione = {"errori": errori, "documenti": {}}
        for tipo, (stile, titolo, x, extra, *formato) in documenti.items():
            # Nel DDT i prezzi non ci sono mai.
            if tipo == "ddt":
                for r in x["righe"]:
                    r["prezzo_unitario"] = r["importo"] = None
            testo = stile(x, extra) if stile is email else stile(titolo, x, extra)
            if formato:
                scrivi_pdf(dove / f"{tipo}.pdf", testo)
            else:
                (dove / f"{tipo}.txt").write_text(testo, "utf-8", newline="\n")
            soluzione["documenti"][tipo] = x
        (base / "soluzioni" / f"{cartella}.json").write_text(
            json.dumps(soluzione, ensure_ascii=False, indent=1) + "\n", "utf-8", newline="\n")


if __name__ == "__main__":
    main()
