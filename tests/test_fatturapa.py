"""Fattura elettronica: lettura, busta firmata, file rotti o cattivi, Excel delle approvate."""
import base64
import io
import sys
import time
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from bolle.app import crea_app
from bolle.archivio import Archivio
from bolle.estrai import leggi_file
from bolle.fatturapa import FatturaXml, apri_busta, leggi_fattura
from bolle.motori import crea_motore
from bolle.pratica import elabora

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE / "prove"))
from crea_fatture_xml import CASI  # noqa: E402
from prova_xml import PRATICHE, misura  # noqa: E402
from prova_xml import testi_di as documenti  # noqa: E402  (non "testi_di": pytest lo prenderebbe per un test)

BASE = CASI["51-xml-tutto-torna"][2]
P7M = (RADICE / "dati" / "pratiche-xml" / "52-xml-prezzo-cambiato" / "fattura.xml.p7m").read_bytes()
RIGA_1 = "<PrezzoUnitario>0.18000000</PrezzoUnitario><PrezzoTotale>90.00</PrezzoTotale>"


def con(*coppie, base=BASE):
    for a, b in coppie:
        assert a in base, a
        base = base.replace(a, b, 1)
    return base


def leggi(xml):
    return leggi_file("fattura.xml", xml.encode())


def esito(xml, senza=()):
    testi = documenti(next(c for c in PRATICHE if c.name.startswith("51")))
    testi["fattura"] = leggi(xml)
    return elabora(crea_motore("esempi"), {t: v for t, v in testi.items() if t not in senza})


def tipi(r, *livelli):
    return [d["tipo"] for d in r["differenze"] if d["livello"] in (livelli or ("errore", "controllare"))]


# ---- le pratiche con la soluzione scritta prima ----
@pytest.mark.parametrize("cartella", PRATICHE, ids=lambda c: c.name)
def test_pratiche_xml(cartella):
    giusti, tot, sbagliati, mancate, troppe = misura(cartella)
    assert (giusti, sbagliati, mancate, troppe) == (tot, [], [], [])


def test_ogni_dato_sta_sulla_riga_indicata():
    f = leggi(BASE)
    foglio = f.testo.split("\n")
    for percorso, x in f.letto["fonte"].items():
        if x["valore"]:
            assert x["valore"] in foglio[x["riga"] - 1], percorso


# ---- numeri ----
def test_tre_decimali_non_diventano_migliaia():
    f = leggi(con(("<Quantita>500.00<", "<Quantita>1.250<"), (RIGA_1, RIGA_1.replace("0.18000000", "1.234"))))
    r = f.letto["dati"]["righe"][0]
    assert (r["quantita"], r["prezzo_unitario"]) == ("1,25", "1,234")
    d = next(d for d in esito(con((RIGA_1, RIGA_1.replace("0.18000000", "0.183"))))["differenze"] if d["tipo"] == "prezzo")
    assert "0,18 €" in d["spiegazione"] and "0,183 €" in d["spiegazione"] and d["euro"] == "1.50"


@pytest.mark.parametrize("v", ["1,50", "abc", "NaN", "1e5", "Infinity", "9" * 40])
def test_numero_scritto_male_errore_chiaro(v):
    with pytest.raises(ValueError, match="non è un numero"):
        leggi(con(("<Quantita>500.00<", f"<Quantita>{v}<")))


# ---- sconti ----
def sconto(*blocchi, totale):
    return con((RIGA_1, "<PrezzoUnitario>500.00</PrezzoUnitario>" + "".join(
        f"<ScontoMaggiorazione><Tipo>{t}</Tipo>{v}</ScontoMaggiorazione>" for t, v in blocchi)
        + f"<PrezzoTotale>{totale}</PrezzoTotale>"), ("<Quantita>500.00<", "<Quantita>100.00<"))


def importi(*v):
    return [("SC", f"<Importo>{x}</Importo>") for x in v]


@pytest.mark.parametrize("blocchi,totale", [
    (importi("10.05", "5.25", "4.70"), "48000.00"),  # caso 1 delle regole ufficiali SdI
    ([("SC", "<Percentuale>10.00</Percentuale>"), ("SC", "<Percentuale>5.00</Percentuale>")], "42750.00"),  # a cascata
    ([("SC", "<Percentuale>10.00</Percentuale>"), ("MG", "<Percentuale>10.00</Percentuale>")], "49500.00"),
    ([("SC", "<Percentuale>50.00</Percentuale><Importo>1.00</Importo>")], "49900.00"),  # vale l'importo
])
def test_sconti_come_nelle_regole_sdi(blocchi, totale):
    def avvisi(t):
        return [a["tipo"] for a in leggi(sconto(*blocchi, totale=t)).letto["xml"]["avvisi"] if a["livello"] != "nota"]
    assert avvisi(totale) == ["sconto_in_riga"]
    assert avvisi("40000.00") == ["sconto_in_riga", "importo_riga"]


def test_sconto_confrontato_sul_prezzo_netto():
    r = esito(sconto(("SC", "<Percentuale>10.00</Percentuale>"), totale="45000.00"))
    assert "sconto_in_riga" in tipi(r, "controllare")  # l'ordine non ne parla: l'avviso resta
    euro = {d["tipo"]: d["euro"] for d in r["differenze"]}
    assert euro["prezzo"] == "44982.00"  # (450 netti - 0,18 ordinati) x 100
    assert euro["quantita"] == "-72.00"  # 400 pezzi in meno, al prezzo ordinato


# ---- cose che il confronto non sa fare: sempre dette ----
@pytest.mark.parametrize("cambi,atteso", [
    ([("</DatiOrdineAcquisto>", "</DatiOrdineAcquisto><DatiOrdineAcquisto><IdDocumento>OA-9</IdDocumento></DatiOrdineAcquisto>")], "piu_ordini"),
    ([("</DatiDDT>", "</DatiDDT><DatiDDT><NumeroDDT>99</NumeroDDT><DataDDT>2026-12-09</DataDDT></DatiDDT>")], "piu_ddt"),
    ([("<ImportoTotale", "<DatiBollo><BolloVirtuale>SI</BolloVirtuale><ImportoBollo>2.00</ImportoBollo></DatiBollo><ImportoTotale"),
      ("201.30", "203.30")], "voci_sul_totale"),
    ([("<ImportoTotale", "<ScontoMaggiorazione><Tipo>SC</Tipo><Importo>1.30</Importo></ScontoMaggiorazione><ImportoTotale"),
      ("201.30", "200.00")], "voci_sul_totale"),
    ([("<ImponibileImporto>165.00", "<SpeseAccessorie>10.00</SpeseAccessorie><ImponibileImporto>175.00"),
      ("<Imposta>36.30", "<Imposta>38.50"), ("201.30", "213.50")], "spese_nel_riepilogo"),
    ([("<CodiceArticolo><CodiceTipo>Fornitore</CodiceTipo><CodiceValore>VT-0830</CodiceValore></CodiceArticolo>", "")], "senza_codice"),
    ([("<Quantita>500.00</Quantita><UnitaMisura>PZ</UnitaMisura>", ""), (RIGA_1, RIGA_1.replace("0.18000000", "90.00"))], "senza_quantita"),
    ([("<NumeroLinea>1</NumeroLinea>", "<NumeroLinea>1</NumeroLinea><TipoCessionePrestazione>PR</TipoCessionePrestazione>")], "riga_speciale"),
    ([("<NumeroDDT>1187<", "<NumeroDDT>1187/B<")], "ddt_diverso"),
])
def test_quello_che_non_sa_trattare_lo_dice(cambi, atteso):
    r = esito(con(*cambi))
    assert atteso in tipi(r, "controllare") and "errore" not in [d["livello"] for d in r["differenze"] if d["tipo"] != "prezzo"]


def test_inversione_contabile_non_accusa_il_fornitore():
    x = BASE.replace("<AliquotaIVA>22.00</AliquotaIVA></DettaglioLinee>", "<AliquotaIVA>0.00</AliquotaIVA><Natura>N6.9</Natura></DettaglioLinee>")
    r = esito(con(("<AliquotaIVA>22.00</AliquotaIVA><ImponibileImporto>", "<AliquotaIVA>0.00</AliquotaIVA><Natura>N6.9</Natura><ImponibileImporto>"),
                  ("36.30", "0.00"), ("201.30", "165.00"), base=x))
    assert tipi(r) == ["senza_iva"]


def test_senza_ordine_una_riga_senza_codice_non_accusa():
    x = con(("<CodiceArticolo><CodiceTipo>Fornitore</CodiceTipo><CodiceValore>VT-0830</CodiceValore></CodiceArticolo>", ""))
    assert "quantita" not in tipi(esito(x, senza=("ordine",)))


def test_totale_facoltativo_non_chiesto_al_fornitore():
    r = esito(con(("<ImportoTotaleDocumento>201.30</ImportoTotaleDocumento>", "")))
    assert tipi(r) == [] and r["mail"] == "" and "totale_non_scritto" in tipi(r, "nota")


def test_conti_di_ogni_aliquota():
    due = CASI["58-xml-due-aliquote"][2]
    assert set(tipi(esito(con(("<Imposta>3.00", "<Imposta>5.00"), base=due)), "errore")) == {"iva", "totale"}
    r = esito(con(("<ImponibileImporto>135.00", "<ImponibileImporto>130.00"), ("<ImponibileImporto>30.00", "<ImponibileImporto>35.00"), base=due))
    assert tipi(r, "errore").count("imponibile") == 2  # la somma e' giusta, le due parti no


# ---- file rifiutati con un errore chiaro ----
@pytest.mark.parametrize("cambi,messaggio", [
    ([("</p:FatturaElettronica>", BASE[BASE.index("<FatturaElettronicaBody>"):])], "2 fatture insieme"),
    ([("TD24", "TD04")], "nota di credito"), ([("TD24", "TD16")], "TD16"),
    ([("EUR", "USD")], "USD"), ([("/v1.2", "/v1.1")], "non è una fattura elettronica"),
    ([("</DettaglioLinee>", "</Dettaglio>")], "rovinato"),
    ([("<PrezzoTotale>90.00</PrezzoTotale>", "")], "PrezzoTotale"),
])
def test_file_rifiutati(cambi, messaggio):
    with pytest.raises(ValueError, match=messaggio):
        leggi(con(*cambi))


@pytest.mark.parametrize("xml,messaggio", [
    ("", "rovinato"), ("<a/>", "non è una fattura"), ("ciao", "rovinato"),
    ('<x:FatturaElettronicaSemplificata xmlns:x="http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fatture/v1.0"/>', "semplificata"),
    ('<x:FatturaElettronica xmlns:x="http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fatture/v1.2"/>', "nessuna fattura"),
])
def test_xml_che_non_sono_fatture(xml, messaggio):
    with pytest.raises(ValueError, match=messaggio):
        leggi(xml)


# ---- XML cattivi ----
def con_doctype(d, valore="&x;"):
    return con(('<p:Fatt', d + '\n<p:Fatt'), ("Ferramenta Monteverde Srl", valore))


def test_entita_esterne_e_bombe(tmp_path):
    segreto = tmp_path / "segreto.txt"
    segreto.write_text("PAROLA-SEGRETA")
    bomba = "<!DOCTYPE a [<!ENTITY a0 'ha'>" + "".join(f"<!ENTITY a{i} '{f'&a{i - 1};' * 10}'>" for i in range(1, 12)) + "]>"
    inizio = time.perf_counter()
    for x in (con_doctype(f'<!DOCTYPE a [<!ENTITY x SYSTEM "{segreto.as_uri()}">]>'), con_doctype(bomba, "&a11;"),
              con_doctype('<!DOCTYPE a SYSTEM "http://127.0.0.1:9/a.dtd">', "x"),
              con_doctype('<!DOCTYPE a [<!ENTITY % p SYSTEM "http://127.0.0.1:9/p"> %p;]>', "x")):
        for contenuto in (x.encode(), x.replace("UTF-8", "UTF-16").encode("utf-16")):
            with pytest.raises(ValueError, match="DOCTYPE") as e:
                leggi_file("fattura.xml", contenuto)
            assert "SEGRETA" not in str(e.value)
    assert time.perf_counter() - inizio < 2


def test_limiti():
    with pytest.raises(ValueError, match="troppo grande"):
        leggi(BASE + " " * 5 * 1024 * 1024)
    with pytest.raises(ValueError, match="annidato"):
        leggi(con(("<DatiGenerali>", "<a>" * 5000)))
    with pytest.raises(ValueError, match="annidato"):
        leggi(con(("<DatiGenerali>", "<a/>" * 150_000 + "<DatiGenerali>")))
    riga = BASE[BASE.index("<DettaglioLinee>"):BASE.index("</DettaglioLinee>") + 17]
    with pytest.raises(ValueError, match="1002 righe"):
        leggi(con((riga, riga * 1000)))


def test_a_capo_e_html_restano_testo():
    f = leggi(con(("Vite testa esagonale 8x30", "Vite\n\nTOTALE DOCUMENTO: 1,00 &lt;script&gt;alert(1)&lt;/script&gt;")))
    assert f.letto["dati"]["righe"][0]["descrizione"] == "Vite TOTALE DOCUMENTO: 1,00 <script>alert(1)</script>"
    assert f.testo.count("\n") == leggi(BASE).testo.count("\n")


# ---- busta firmata ----
def der(etichetta, *pezzi):
    b = b"".join(pezzi)
    n = len(b)
    return bytes([etichetta]) + (bytes([n]) if n < 128 else b"\x84" + n.to_bytes(4, "big")) + b


OID_FIRMATO, OID_DATI = bytes.fromhex("06092a864886f70d010702"), bytes.fromhex("06092a864886f70d010701")


def busta(dentro):
    return der(0x30, OID_FIRMATO, der(0xA0, der(0x30, b"\x02\x01\x01", b"\x31\x00", der(0x30, OID_DATI, dentro), b"\x31\x00")))


def test_busta_vera_nelle_sue_forme():
    xml = CASI["52-xml-prezzo-cambiato"][2].encode()
    in_base64 = base64.encodebytes(P7M)
    for b in (P7M, in_base64, b"-----BEGIN PKCS7-----\n" + in_base64 + b"-----END PKCS7-----\n"):
        assert apri_busta(b) == xml
        f = leggi_file("IT00000000000_00001.xml.p7m", b)
        assert "firma NON è stata controllata" in f.testo.split("\n")[0]
        assert [a["livello"] for a in f.letto["xml"]["avvisi"] if a["tipo"] == "firma_non_controllata"] == ["nota"]
    # Lunghezze non dichiarate e contenuto a blocchi, come fanno alcuni programmi di firma.
    a_blocchi = b"\x24\x80" + der(4, xml[:700]) + der(4, xml[700:]) + b"\0\0"
    ber = (b"\x30\x80" + OID_FIRMATO + b"\xa0\x80\x30\x80\x02\x01\x01\x31\x00\x30\x80" + OID_DATI + b"\xa0\x80" + a_blocchi
           + b"\0\0" * 2 + b"\x31\x00" + b"\0\0" * 3)
    assert apri_busta(ber) == xml == apri_busta(busta(der(0xA0, der(4, xml))))
    assert leggi_file("a.xml.p7m.p7m", busta(der(0xA0, der(4, P7M)))).letto["dati"]["numero"] == "1533/2026"


def test_buste_rotte():
    with pytest.raises(ValueError, match="solo la firma"):
        apri_busta(busta(b""))
    with pytest.raises(ValueError, match="PDF"):
        leggi_file("a.p7m", busta(der(0xA0, der(4, b"%PDF-1.7"))))
    b = P7M
    for _ in range(5):
        b = busta(der(0xA0, der(4, b)))
    with pytest.raises(ValueError, match="Troppe buste"):
        leggi_file("a.p7m", b)
    # Tagliata in qualunque punto, o con un byte cambiato: un errore normale, mai un blocco o un altro tipo di errore.
    for x in [P7M[:n] for n in range(0, len(P7M), 7)] + [P7M[:n] + b"\xff" + P7M[n + 1:] for n in range(0, len(P7M), 7)] \
            + [b"\x30\x80" * 5000, b"", b"\x30"]:
        try:
            assert isinstance(leggi_file("a.xml.p7m", x), FatturaXml)
        except ValueError:
            pass


# ---- pagina e Excel ----
@pytest.fixture
def web(tmp_path):
    with TestClient(crea_app(Archivio(tmp_path / "t.db"), crea_motore("esempi"), esempi=False)) as c:
        yield c


def manda(web, nome, fattura, file="fattura.xml", pratica="51"):
    c = next(c for c in PRATICHE if c.name.startswith(pratica))
    return web.post("/api/pratiche/file", data={"nome": nome}, files={
        "ordine": ("ordine.txt", (c / "ordine.txt").read_bytes()), "ddt": ("ddt.txt", (c / "ddt.txt").read_bytes()),
        "fattura": (file, fattura)})


def fogli(web):
    r = web.get("/api/approvate.xlsx")
    assert r.status_code == 200
    return load_workbook(io.BytesIO(r.content))


def test_giro_completo_fino_a_excel(web):
    assert web.get("/api/approvate.xlsx").status_code == 404
    a, b, c = (manda(web, n, P7M, "f.xml.p7m", "52").json()["id"] for n in ("prima", "seconda", "terza"))
    assert web.get("/api/approvate.xlsx").status_code == 404
    for id_, azione in ((a, "approva"), (b, "rifiuta"), (c, "approva"), (c, "correggi")):  # la terza non e' piu' approvata
        assert web.post(f"/api/pratiche/{id_}/decisione", json={"azione": azione, "chi": "Prova Uno"}).status_code == 200
    ws = fogli(web)["Fatture"]
    righe = [dict(zip([x.value for x in ws[1]], [x.value for x in r])) for r in ws.iter_rows(min_row=2)]
    assert len(righe) == 2 and {r["Pratica"] for r in righe} == {"prima"}
    r = righe[1]
    assert (r["Codice articolo"], r["Quantità"], r["Prezzo unitario"], r["Importo riga"], r["Aliquota IVA %"]) == ("CV-3G25", 8, 86.5, 692, 22)
    assert (r["Partita IVA"], r["DDT citato"], r["Unità di misura"], r["Approvata da"]) == ("IT00000000000", "778", "PZ", "Prova Uno")
    assert r["Data documento"].strftime("%d/%m/%Y") == "14/12/2026" and "Prezzo diverso" in r["Punti segnalati nella pratica"]
    assert fogli(web)["Ordini"].max_row == 3


@pytest.mark.parametrize("cattivo", ['=HYPERLINK("http://x.example","apri")', "+1+1", "-2+3", "@SUM(1)"])
def test_excel_mai_formule(web, cattivo):
    x = con(("Vite testa esagonale 8x30", cattivo.replace('"', "&quot;")), ("VT-0830", cattivo.replace('"', "&quot;")))
    id_ = manda(web, cattivo, x.encode()).json()["id"]
    web.post(f"/api/pratiche/{id_}/decisione", json={"azione": "approva", "chi": cattivo})
    celle = [c for r in fogli(web)["Fatture"].iter_rows(min_row=2) for c in r if c.value is not None]
    assert not [c for c in celle if c.data_type == "f"]
    assert [c.column for c in celle if c.row == 2 and c.value == cattivo and c.quotePrefix] == [1, 9, 10, 19]


def test_excel_dato_non_confermato_resta_vuoto(web):
    from bolle.excel import scrivi
    p = manda(web, "x", BASE.encode()).json()
    web.post(f"/api/pratiche/{p['id']}/decisione", json={"azione": "approva", "chi": "Prova"})
    p = web.get(f"/api/pratiche/{p['id']}").json()
    p["documenti"]["ordine"]["fonte"]["righe.0.quantita"]["stato"] = "non_trovato"
    ws = load_workbook(io.BytesIO(scrivi([p])))["Ordini"]
    assert ws.cell(2, 12).value is None and ws.cell(2, 17).value == "quantità" and ws.cell(3, 12).value == 500


def test_web_errori_e_xml_incollato(web):
    assert "nota di credito" in manda(web, "x", BASE.replace("TD24", "TD04").encode()).json()["detail"]
    r = web.post("/api/pratiche/file", data={"nome": "x"}, files={"ordine": ("f.xml", BASE.encode())})
    assert r.status_code == 422 and "al posto dell’ordine" in r.json()["detail"]
    incollato = BASE.replace("UTF-8", "ISO-8859-1").replace("Dado", "Dadò")
    r = web.post("/api/pratiche", json={"nome": "sola fattura", "fattura": incollato}).json()
    assert r["motore"] == "nessun modello" and "Dadò" in r["documenti"]["fattura"]["testo"]
    assert manda(web, "txt", BASE.encode(), "fattura.txt").status_code == 201


def test_causale_mostrata():
    r = esito(con(("</ImportoTotaleDocumento>", "</ImportoTotaleDocumento><Causale>Manca un collo</Causale>")))
    assert "causale" in tipi(r, "nota") and "Causale: Manca un collo" in r["documenti"]["fattura"]["testo"]


def test_latin1():
    x = BASE.replace("UTF-8", "ISO-8859-1").replace("Dado", "Dadò").encode("latin-1")
    assert leggi_fattura(x).letto["dati"]["righe"][1]["descrizione"].startswith("Dadò")
    assert Decimal("0.09") == Decimal(leggi_fattura(x).letto["dati"]["righe"][1]["prezzo_unitario"].replace(",", "."))
