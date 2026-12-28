"""Note di credito collegate alla fattura. I casi sono stati scritti prima del codice.

Il programma toglie dalle differenze di un articolo quello che la nota accredita per lo stesso articolo,
e solo se la nota cita quella fattura.
"""
import io
import re
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from bolle.app import crea_app
from bolle.archivio import Archivio
from bolle.estrai import leggi_file
from bolle.motori import crea_motore
from bolle.pratica import elabora
from tests.casi import Finto, doc, esito, gravi, riga

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "prove"))
from crea_fatture_xml import CASI  # noqa: E402
from prova_xml import PRATICHE  # noqa: E402
from prova_xml import testi_di as documenti_di  # noqa: E402  (pytest non lo prenda per un test)

# Ordinati 100 pezzi a 2,00, fatturati a 2,60: 60,00 di troppo.
ORDINE = doc("OA-1", [riga("AB-100", "100", "2,00")], aliquota="22")
FATTURA = doc("F-9", [riga("AB-100", "100", "2,60", "260,00")], "260,00", "22", "57,20", "317,20", ordine="OA-1")
DDT = doc("D-5", [riga("AB-100", "100")], ordine="OA-1")


def nota(importo="60,00", prezzo="0,60", quantita="100", codice="AB-100", fattura="F-9", imponibile=None,
         iva="13,20", totale="73,20"):
    return doc("NC-3", [riga(codice, quantita, prezzo, importo)], imponibile or importo, "22", iva, totale,
               fattura=fattura)


def caso(n, **altri):
    return esito(**{"ordine": ORDINE, "ddt": DDT, "fattura": FATTURA, "nota": n, **altri})


def per_tipo(r):
    return {d["tipo"]: d for d in r["differenze"]}


def test_nota_che_copre_tutto():
    r = caso(nota())
    assert gravi(r) == [] and r["esito"] == "ok" and r["mail"] == ""
    d = per_tipo(r)["prezzo"]
    assert d["livello"] == "nota" and "nota di credito NC-3" in d["spiegazione"]


def test_senza_nota_la_differenza_resta():
    assert gravi(esito(ordine=ORDINE, fattura=FATTURA)) == [("prezzo", "errore", "60.00")]


def test_nota_che_copre_solo_una_parte():
    r = caso(nota("40,00", "0,40", iva="8,80", totale="48,80"))
    assert gravi(r) == [("prezzo", "errore", "20.00")]
    assert "40,00" in per_tipo(r)["prezzo"]["spiegazione"] and "20,00" in r["mail"]


def test_reso_di_merce_in_piu():
    r = esito(ordine=doc("OA-1", [riga("AB-100", "10", "5,00")], aliquota="22"),
              fattura=doc("F-9", [riga("AB-100", "12", "5,00", "60,00")], "60,00", "22", "13,20", "73,20", ordine="OA-1"),
              nota=nota("10,00", "5,00", "2", iva="2,20", totale="12,20"))
    assert gravi(r) == []


def test_nota_di_un_altra_fattura_non_toglie_niente():
    r = caso(nota(fattura="F-7"))
    assert gravi(r) == [("prezzo", "errore", "60.00"), ("nota_altra_fattura", "errore", None)]


def test_nota_che_non_cita_la_fattura_la_guarda_una_persona():
    r = caso(nota(fattura=None))
    assert gravi(r) == [("prezzo", "errore", "60.00"), ("nota_non_collegata", "controllare", None)]


def test_nota_piu_grande_della_differenza():
    r = caso(nota("80,00", "0,80", iva="17,60", totale="97,60"))
    assert gravi(r) == [("nota_oltre", "controllare", "20.00")]


def test_nota_su_un_articolo_che_in_fattura_non_c_e():
    r = caso(nota(codice="ZZ-999"))
    assert gravi(r) == [("prezzo", "errore", "60.00"), ("nota_articolo_estraneo", "controllare", None)]


def test_nota_scritta_con_il_meno():
    r = caso(nota("-60,00", "-0,60", iva="-13,20", totale="-73,20"))
    assert gravi(r) == []


def test_nota_con_i_conti_sbagliati():
    r = caso(nota(totale="83,20"))
    assert gravi(r) == [("totale_nota", "errore", "10.00")]


def test_nota_senza_righe_non_toglie_niente():
    r = caso(doc("NC-3", [], "60,00", "22", "13,20", "73,20", fattura="F-9"))
    assert ("prezzo", "errore", "60.00") in gravi(r) and ("campo_mancante", "controllare", None) in gravi(r)


def test_nota_senza_fattura():
    r = esito(ordine=ORDINE, nota=nota())
    assert ("nota_non_collegata", "controllare", None) in gravi(r)


def test_importo_accreditato_non_verificato_non_si_toglie():
    testo, campi = nota()
    campi = {**campi, "righe": [{**campi["righe"][0], "importo": "66,00", "quantita": "110"}]}
    r = caso((testo, campi))
    assert ("prezzo", "errore", "60.00") in gravi(r)


# ---- nota di credito elettronica (TD04) ----
def xml_nota(fattura="2026/876"):
    x = CASI["51-xml-tutto-torna"][2].replace("TD24", "TD04")
    return x.replace("<DatiDDT>", f"<DatiFattureCollegate><IdDocumento>{fattura}</IdDocumento></DatiFattureCollegate><DatiDDT>")


def test_nota_elettronica_letta_dal_codice():
    f = leggi_file("nota.xml", xml_nota().encode(), "nota")
    assert f.letto["tipo"] == "nota" and f.letto["dati"]["riferimento_fattura"] == "2026/876"
    assert re.search(r"NOTA DI CREDITO .*TD04", f.testo)
    fattura = next(c for c in PRATICHE if c.name.startswith("51"))
    r = elabora(crea_motore("esempi"), {**documenti_di(fattura), "nota": f})
    oltre = [d["euro"] for d in r["differenze"] if d["tipo"] == "nota_oltre"]
    assert oltre == ["90.00", "45.00", "30.00"]  # tutta la fattura stornata, senza differenze: articolo per articolo


def test_ogni_tipo_di_documento_al_suo_posto():
    with pytest.raises(ValueError, match="nota di credito"):
        leggi_file("fattura.xml", xml_nota().encode())
    with pytest.raises(ValueError, match="non è una nota di credito"):
        leggi_file("nota.xml", CASI["51-xml-tutto-torna"][2].encode(), "nota")


# ---- pagina e Excel ----
def test_dalla_pagina_fino_a_excel(tmp_path):
    documenti = {"ordine": ORDINE, "ddt": DDT, "fattura": FATTURA, "nota": nota()}
    app = crea_app(Archivio(tmp_path / "a.db"), Finto(documenti), esempi=False)
    with TestClient(app) as web:
        r = web.post("/api/pratiche/file", data={"nome": "con nota"},
                     files={t: (f"{t}.txt", testo.encode()) for t, (testo, _) in documenti.items()})
        assert r.status_code == 201 and r.json()["esito"] == "ok" and "nota" in r.json()["documenti"]
        web.post(f"/api/pratiche/{r.json()['id']}/decisione", json={"azione": "approva", "chi": "Prova"})
        ws = load_workbook(io.BytesIO(web.get("/api/approvate.xlsx").content))["Note di credito"]
        assert ws.max_row == 2 and ws.cell(2, 9).value == "AB-100" and ws.cell(2, 15).value == 60


def test_copertura_parziale_con_due_problemi_nessuno_sparisce():
    # Prezzo (+0,60 x 110 = 66,00) e quantità (+10 x 2,00 = 20,00): 86,00 di troppo, la nota ne rende 40,00.
    fattura = doc("F-9", [riga("AB-100", "110", "2,60", "286,00")], "286,00", "22", "62,92", "348,92", ordine="OA-1")
    r = caso(nota("40,00", "0,40", iva="8,80", totale="48,80"), fattura=fattura)
    assert gravi(r) == [("prezzo", "errore", "46.00"), ("quantita", "errore", None)]
    assert "Quantità diversa" in r["mail"] and "Prezzo diverso" in r["mail"]


def test_la_nota_elettronica_non_si_chiama_fattura_nei_suoi_avvisi():
    x = xml_nota().replace("<PrezzoTotale>90.00</PrezzoTotale>", "<PrezzoTotale>90.00</PrezzoTotale>", 1)
    x = x.replace("<ImportoTotaleDocumento>201.30</ImportoTotaleDocumento>", "")
    fattura = next(c for c in PRATICHE if c.name.startswith("51"))
    r = elabora(crea_motore("esempi"), {**documenti_di(fattura), "nota": leggi_file("nota.xml", x.encode(), "nota")})
    testi = [d["spiegazione"] for d in r["differenze"] if d["tipo"] == "totale_non_scritto"]
    assert testi and "Nella nota di credito elettronica" in testi[0]
