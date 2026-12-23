"""Otto pratiche fotografate male, con la soluzione. Tutto inventato, scritto prima della prova.

  python prove/crea_foto.py          crea dati/pratiche-foto e dati/soluzioni-foto
  python prove/crea_foto.py prova X  crea in X due pratiche di collaudo, che non contano nella misura

5 pratiche con un errore (41, 42, 44, 46, 47), 3 giuste (43, 45, 48).
Nella 46 l'errore si vede solo dalla scritta a mano sul DDT. Nella 48 c'e' una scritta a mano innocua: il
programma segnala ogni scritta a mano, quindi un falso allarme li' e' previsto dal metodo e conta come tale.
"""
import html
import json
import shutil
import sys
from pathlib import Path

import rovina as R
from crea_pratiche import COMPRATORE, RADICE, doc, err

NOMI = {"ordine": "Ordine di acquisto", "ddt": "Documento di trasporto", "fattura": "Fattura"}


def pagina(tipo, x, stile, sotto=""):
    """Tre impaginazioni: 0 riquadri, 1 gestionale a spaziatura fissa, 2 righe sottili."""
    e = lambda v: html.escape(v or "")
    prezzi = any(r["prezzo_unitario"] for r in x["righe"])
    tot = tipo == "fattura"
    carattere = ("Arial", "Courier New", "Georgia")[stile]
    bordo = ("1px solid #444", "0", "0")[stile]
    linea = ("1px solid #444", "1px dashed #555", "1px solid #bbb")[stile]
    intest = ["Codice", "Descrizione", "Q.tà"] + (["Prezzo"] if prezzi else []) + (["Importo"] if tot else [])
    righe = "".join("<tr>" + "".join(f"<td class={'n' if i > 1 else 't'}>{e(v)}</td>" for i, v in enumerate(
        [r["codice"], r["descrizione"], r["quantita"]] + ([r["prezzo_unitario"]] if prezzi else [])
        + ([r["importo"]] if tot else []))) + "</tr>" for r in x["righe"])
    piede = "" if not tot else (
        f"<table class=tot><tr><td>Imponibile<td class=n>{x['imponibile']}<tr><td>IVA {x['aliquota_iva']}%"
        f"<td class=n>{x['iva']}<tr><td><b>Totale fattura</b><td class=n><b>€ {x['totale']}</b></table>")
    if tipo == "ordine" and x["aliquota_iva"]:
        piede = f"<p>Prezzi in euro, IVA {x['aliquota_iva']}% esclusa.</p>"
    rif = f"<p>Vostro ordine n. {e(x['riferimento_ordine'])}</p>" if x["riferimento_ordine"] else ""
    da, a = (COMPRATORE, x["fornitore"]) if tipo == "ordine" else (x["fornitore"], COMPRATORE)
    return f"""<!doctype html><meta charset=utf-8><style>
body{{margin:0;padding:80px 85px;font:25px/1.45 "{carattere}";color:#151515;background:#fff;box-sizing:border-box}}
h1{{font-size:34px;margin:0}}h2{{font-size:29px;margin:44px 0 6px}}p{{margin:6px 0}}
.a{{margin-left:52%;border:{bordo};padding:12px}}
table{{border-collapse:collapse;width:100%;margin-top:36px}}td,th{{border:{bordo};border-bottom:{linea};padding:11px 10px;text-align:left}}
.n,th:nth-child(n+3){{text-align:right;white-space:nowrap}}.t{{white-space:nowrap}}
.tot{{width:48%;margin-left:52%}}</style><h1>{e(da)}</h1><p>Via dei Campi 7, 00000 Borgo Finto (RM)</p>
<div class=a>{"Al fornitore" if tipo == "ordine" else "Spett.le"}<br><b>{e(a)}</b></div>
<h2>{NOMI[tipo]} n. {e(x['numero'])}</h2><p>Data: {e(x['data'])}</p>{rif}
<table><tr>{"".join(f"<th>{i}</th>" for i in intest)}</tr>{righe}</table>{piede}{sotto}"""


def pratica(fornitore, n_ord, n_ddt, n_fat, giorni, ordinati, consegnati=None, fatturati=None, **forza):
    a, b, c = giorni
    consegnati = consegnati or [r[:3] for r in ordinati]
    o = doc(fornitore, n_ord, a, ordinati, iva=22)
    for r in o["righe"]:
        r["importo"] = None
    o.update(imponibile=None, iva=None, totale=None)
    return {"ordine": o, "ddt": doc(fornitore, n_ddt, b, [(*r, None) for r in consegnati], rif=n_ord),
            "fattura": doc(fornitore, n_fat, c, fatturati or ordinati, rif=n_ord, iva=22, **forza)}


def casi():
    """cartella: (nome, errori, documenti, {tipo: (stile, estensione, danni)})"""
    A = [("VTE-0835", "Vite testa esagonale 8x35", 400, "0.18"), ("DAD-M08", "Dado autobloccante M8", 400, "0.07"),
         ("RND-08L", "Rondella larga 8 mm", 800, "0.03"), ("PRF-4040", "Profilo alluminio 40x40 3 m", 16, "27.50")]
    A2 = A[:3] + [("PRF-4040", "Profilo alluminio 40x40 3 m", 16, "29.80")]
    yield "41-foto-storte", "Ferramenta Colle Alto, foto storte", [err("prezzo", "fattura", "36.80")], pratica(
        "Ferramenta Colle Alto Srl", "ACQ-2207", "918/T", "2026/1406", ("01/12/2026", "09/12/2026", "11/12/2026"),
        A, fatturati=A2), {
        "ordine": (0, "jpg", [("storta", 5, .05, 3)]),
        "ddt": (1, "jpg", [("storta", -6, .06, 5)]),
        "fattura": (0, "jpg", [("storta", 7, .07, 8), ("rumore", 5)])}

    B = [("GNT-L-NIT", "Guanti nitrile taglia L (100 pz)", 36, "8.90"), ("OCC-PRO2", "Occhiali protettivi", 15, "6.35"),
         ("CUF-SNR31", "Cuffie antirumore SNR 31", 8, "17.60")]
    B2 = [(*r[:2], 24 if r[0] == "GNT-L-NIT" else r[2]) for r in B]
    yield "42-con-ombra", "Antinfortunistica Sasso, foto con ombra", [err("quantita", "fattura", "106.80")], pratica(
        "Antinfortunistica Sasso Snc", "26-0553", "3071", "884/26", ("30/11/2026", "07/12/2026", "10/12/2026"),
        B, consegnati=B2), {
        "ordine": (2, "jpg", [("ombra", .5, 20)]),
        "ddt": (0, "jpg", [("ombra", .65, 60), ("storta", 2, .03, 2)]),
        "fattura": (2, "png", [("ombra", .6, -30), ("rumore", 6)])}

    C = [("LMP-E27-9", "Lampadina LED E27 9 W", 60, "1.95"), ("PLF-60N", "Plafoniera 60 cm neutra", 12, "23.40"),
         ("CVO-3G15", "Cavo 3G1,5 matassa 100 m", 5, "48.75"), ("SCT-503", "Scatola incasso 503", 120, "0.38")]
    yield "43-sfocate", "Elettroforniture Pieve, foto sfocate", [], pratica(
        "Elettroforniture Pieve Srl", "OF/1183", "DT-5530", "FT-2968", ("03/12/2026", "11/12/2026", "14/12/2026"), C), {
        "ordine": (0, "jpg", [("sfoca", 3.2)]),
        "ddt": (1, "jpg", [("sfoca", 3.4), ("rumore", 5)]),
        "fattura": (2, "jpg", [("sfoca", 3.0), ("storta", 2, .02, 4)])}

    D = [("CRT-A4-80", "Carta A4 80 g (risma)", 50, "4.15"), ("TNR-HX12", "Toner nero HX12", 4, "61.00"),
         ("ETC-7037", "Etichette 70x37 (100 fg)", 10, "7.80")]
    D2 = D + [("SPD-EXPR", "Contributo consegna urgente", 1, "18.50")]
    yield "44-con-timbro", "Cancelleria Torre, timbro sopra i dati", [err("riga_in_piu", "fattura", "18.50")], pratica(
        "Cancelleria Torre Srl", "UA-0916", "2264", "V-7719", ("02/12/2026", "04/12/2026", "07/12/2026"),
        D, fatturati=D2), {
        "ordine": (1, "jpg", [("timbro", "INVIATO\n02 DIC 2026", 800, 500, 14)]),
        "ddt": (0, "jpg", [("timbro", "MERCE RICEVUTA\nMAGAZZINO", 760, 560, -10), ("rumore", 4)]),
        "fattura": (0, "jpg", [("timbro", "REGISTRATA\nPROT. 4417", 850, 790, 18), ("storta", -3, .03, 6)])}

    F = [("TUB-PVC110", "Tubo PVC diametro 110 2 m", 25, "9.45"), ("GOM-110-45", "Gomito 110 45 gradi", 40, "2.60"),
         ("CLL-PVC1K", "Colla PVC 1 kg", 6, "14.20"), ("GRN-110", "Guarnizione 110", 80, "0.85")]
    yield "45-con-piega", "Idraulica Fontanile, foglio piegato", [], pratica(
        "Idraulica Fontanile Srl", "1290/2026", "B-664", "1571/A", ("27/11/2026", "04/12/2026", "05/12/2026"), F), {
        "ordine": (2, "jpg", [("piega", 592), ("ombra", .3, 80)]),
        "ddt": (0, "jpg", [("piega", 640, .5, 8), ("storta", 3, .03, 7)]),
        "fattura": (1, "png", [("piega", 625, .45, 7), ("piega", 900, .4, -6)])}

    G = [("PLT-EPAL", "Pallet EPAL usato", 40, "9.20"), ("FLM-500", "Film estensibile 500 mm", 24, "6.75"),
         ("RGG-PP12", "Reggetta PP 12 mm", 6, "21.30")]
    yield "46-scritta-a-mano", "Imballaggi Crinale, scritta a mano sul DDT", [
        err("scritta_a_mano", "ddt")], pratica(
        "Imballaggi Crinale Srl", "OA-0777", "4459", "3120/26", ("04/12/2026", "10/12/2026", "15/12/2026"), G), {
        "ordine": (1, "jpg", [("storta", 2, .02, 9)]),
        "ddt": (2, "jpg", [("penna", "arrivati 36, mancano 4 pallet", 330, 1010, 50), ("penna", "G. Riva", 850, 1130, 54),
                           ("storta", -2, .03, 11)]),
        "fattura": (0, "jpg", [("rumore", 6)])}

    H = [("OLI-IDR46", "Olio idraulico 46 20 L", 7, "58.90"), ("GRS-LT2", "Grasso al litio 400 g", 48, "3.95"),
         ("FLT-H210", "Filtro idraulico H210", 9, "32.40")]
    # Imponibile 893,50: IVA giusta 196,57, scritta 214,57.
    yield "47-scansione-pdf", "Lubrificanti Valsenio, scansioni in PDF", [err("iva", "fattura", "18.00")], pratica(
        "Lubrificanti Valsenio Spa", "AC/26/341", "77-1182", "77-2054", ("24/11/2026", "01/12/2026", "03/12/2026"), H,
        iva_scritta="214.57"), {
        "ordine": (0, "pdf", [("sfoca", 1.2), ("rumore", 10)]),
        "ddt": (2, "pdf", [("sfoca", 1.4), ("rumore", 14)]),
        "fattura": (1, "pdf", [("sfoca", 1.3), ("rumore", 12)])}

    L = [("SMT-RAL9010", "Smalto bianco RAL 9010 2,5 L", 14, "26.80"), ("RLL-25", "Rullo pelo corto 25 cm", 18, "5.45"),
         ("NST-50M", "Nastro carta 50 mm", 72, "1.65"), ("PNN-06", "Pennello piatto 60 mm", 20, "3.15")]
    yield "48-tutto-insieme", "Colorificio Rupe, foto con tutti i difetti", [], pratica(
        "Colorificio Rupe Srl", "PO-6618", "DDT/808", "2026-0390", ("05/12/2026", "12/12/2026", "16/12/2026"), L), {
        "ordine": (0, "jpg", [("penna", "chiamare Paolo", 700, 1180, 48), ("storta", 4, .04, 12), ("ombra", .5, 30),
                              ("sfoca", 2.2)]),
        "ddt": (1, "jpg", [("timbro", "RICEVUTO", 900, 560, 9), ("piega", 850, .4, 6), ("storta", -5, .05, 13),
                           ("ombra", .55, 100), ("sfoca", 2.3)]),
        "fattura": (0, "jpg", [("piega", 900, .4, -5), ("storta", 5, .05, 14), ("ombra", .6, -40), ("sfoca", 2.4),
                               ("rumore", 6)])}


def casi_di_collaudo():
    r = [("ZZZ-100", "Morsetto di collaudo", 12, "3.40"), ("ZZZ-205B", "Staffa di collaudo", 30, "1.15")]
    s = [(*r[0][:3], "3.90"), r[1]]
    danni = [("penna", "manca 1 staffa", 500, 1000, 50), ("timbro", "VISTO", 700, 640, 10), ("storta", 4, .05, 1),
             ("ombra", .5, 40), ("sfoca", 1.8)]
    yield "01-collaudo", "Collaudo", [err("prezzo", "fattura", "6.00"), err("scritta_a_mano", "ddt")], pratica(
        "Collaudo Srl", "C-1", "C-2/T", "C-3", ("01/12/2026", "02/12/2026", "03/12/2026"), r, fatturati=s), {
        "ordine": (0, "jpg", danni[2:]), "ddt": (1, "jpg", danni), "fattura": (2, "pdf", [("rumore", 10)])}


def main(base, coda, elenco):
    pratiche, soluzioni = base / f"pratiche{coda}", base / f"soluzioni{coda}"
    for c in (pratiche, soluzioni):
        shutil.rmtree(c, ignore_errors=True)
        c.mkdir(parents=True)
    elenco = list(elenco)
    lavori = [(c, t, aspetto) for c, _, _, _, a in elenco for t, aspetto in a.items()]
    puliti = R.fogli([pagina(t, d[t], a[t][0]) for _, _, _, d, a in elenco for t in a])
    for (cartella, tipo, (_, est, danni)), im in zip(lavori, puliti):
        for nome, *misure in danni:
            im = getattr(R, nome)(im, *misure)
        dove = pratiche / cartella / f"{tipo}.{est}"
        dove.parent.mkdir(exist_ok=True)
        R.salva_pdf([im], dove) if est == "pdf" else R.salva(im, dove)
    for cartella, nome, errori, documenti, aspetto in elenco:
        (pratiche / cartella / "nome.txt").write_text(nome + "\n", "utf-8", newline="\n")
        (soluzioni / f"{cartella}.json").write_text(json.dumps(
            {"errori": errori, "documenti": documenti, "danni": {t: a[2] for t, a in aspetto.items()}},
            ensure_ascii=False, indent=1) + "\n", "utf-8", newline="\n")


if __name__ == "__main__":
    if sys.argv[1:2] == ["prova"]:
        main(Path(sys.argv[2]), "-foto", casi_di_collaudo())
    else:
        main(RADICE / "dati", "-foto", casi())
