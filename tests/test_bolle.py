import json
import sqlite3
import threading
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bolle.app import crea_app
from bolle.archivio import Archivio
from bolle.estrai import leggi, leggi_file, leggi_percorso
from bolle.fonte import controlla, posizioni
from bolle.motori import ErroreMotore, MotoreApi, crea_motore
from bolle.numeri import data, euro, in_parole, numero
from bolle.pratica import elabora
from bolle.schema import TIPI, Documento

RADICE = Path(__file__).resolve().parent.parent
CARTELLE = sorted((RADICE / "dati" / "pratiche").iterdir()) + sorted((RADICE / "dati" / "pratiche-nuove").iterdir())


class Finto:
    """Il modello finto dei test: risponde con quello che gli si dice."""
    nome = "finto"

    def __init__(self, risposte):
        self.risposte, self.chiamate = risposte, 0

    def chiedi(self, istruzioni, testo, schema, tipo=None, immagini=()):
        self.chiamate += 1
        r = self.risposte[tipo]
        r = r.pop(0) if isinstance(r, list) else r
        return r if isinstance(r, str) else json.dumps(r)


def caso(prefisso):
    c = next(c for c in CARTELLE if c.name.startswith(prefisso))
    testi = {p.stem: leggi_percorso(p) for p in c.iterdir() if p.stem in TIPI}
    return testi, json.loads((Path(str(c.parent).replace("pratiche", "soluzioni")) / f"{c.name}.json").read_text("utf-8"))


def gravi(esito):
    return [d for d in esito["differenze"] if d["livello"] != "nota"]


# ---- numeri e date ----
@pytest.mark.parametrize("t,v", [("1.250,00", "1250"), ("€ 12,50", "12.5"), ("0,18", "0.18"), ("22%", "22"),
                                 ("1.000", "1000"), ("12.50", "12.5"), ("n. 10 pz", "10")])
def test_numeri(t, v):
    assert numero(t) == Decimal(v)


def test_numeri_ambigui_e_date():
    assert numero("10 o 12") is None and numero("dieci") is None and numero(None) is None
    assert data("4 dicembre 2026") == data("04/12/2026") == data("2026-12-04")
    assert data("31/02/2026") is None and data(None) is None
    assert euro(Decimal("1250.5")) == "1.250,50 €"


# ---- il valore deve stare davvero nel testo ----
def test_posizioni_non_accetta_pezzi_di_numero():
    assert posizioni("10", "sono 100 pezzi\ne 10 scatole") == [2]
    assert posizioni("12,50", "112,50") == [] and posizioni("12", "12,50") == []
    assert posizioni("2026", "01/12/2026") == []


def test_valore_inventato_segnalato_e_fuori_dai_conti():
    testi, sol = caso("01")
    d = sol["documenti"]
    d["fattura"]["righe"][0]["prezzo_unitario"] = "9,99"
    e = elabora(Finto(d), testi)
    assert [x["tipo"] for x in gravi(e)] == ["valore_non_verificato"]
    assert e["esito"] == "da_controllare" and '"9,99"' in gravi(e)[0]["spiegazione"]


def test_valore_preso_dalla_riga_di_un_altro_articolo():
    testi, sol = caso("05")
    d = sol["documenti"]
    d["fattura"]["righe"][0]["prezzo_unitario"] = "86,50"
    fonte = controlla(Documento(**d["fattura"]), testi["fattura"])
    assert fonte["righe.0.prezzo_unitario"]["stato"] == "fuori_riga"
    assert [x["tipo"] for x in gravi(elabora(Finto(d), testi))] == ["valore_non_verificato", "prezzo"]


# ---- le 18 pratiche con un lettore perfetto: qui si prova solo il confronto ----
@pytest.mark.parametrize("cartella", CARTELLE, ids=lambda c: c.name)
def test_confronto_con_lettura_perfetta(cartella):
    testi, sol = caso(cartella.name)
    trovati = [(d["tipo"], d["euro"]) for d in gravi(elabora(Finto(sol["documenti"]), testi))]
    assert trovati == [(e["tipo"], e["euro"]) for e in sol["errori"]]


def test_quantita_a_parole_convertita_e_originale_mostrato():
    testi, sol = caso("26")
    e = elabora(Finto(sol["documenti"]), testi)
    assert e["esito"] == "ok"
    note = [d["spiegazione"] for d in e["differenze"] if d["tipo"] == "numero_in_parole"]
    assert len(note) == 2 and '"quindici"' in note[0] and "contato come 15" in note[0]
    assert e["documenti"]["ordine"]["dati"]["righe"][0]["quantita"] == "quindici"


def test_quantita_a_parole_diversa_dalla_fattura():
    """Il numero convertito entra davvero nei conti."""
    testi, sol = caso("26")
    testi["ordine"] = testi["ordine"].replace("quindici", "dodici")
    sol["documenti"]["ordine"]["righe"][0]["quantita"] = "dodici"
    assert [(d["tipo"], d["euro"]) for d in gravi(elabora(Finto(sol["documenti"]), testi))] == [("quantita", "126.00")]


@pytest.mark.parametrize("t,v", [
    ("quindici", "15"), ("Ventuno", "21"), ("ventitré", "23"), ("centottanta", "180"), ("cento venti", "120"),
    ("milleduecento", "1200"), ("dodicimilacinquecento", "12500"), ("una dozzina", "12"), ("mezza dozzina", "6"),
    ("un paio", "2"), ("un", "1"), ("tre euro e cinquanta", "3.5"), ("dodici euro", "12")])
def test_numeri_in_parole(t, v):
    assert in_parole(t) == Decimal(v)


@pytest.mark.parametrize("t", ["una decina", "un centinaio", "dieci o dodici", "tre euro e cinque", "qualche", "",
                               None, "15", "unomila", "circa venti"])
def test_numeri_in_parole_dubbi_restano_a_una_persona(t):
    assert in_parole(t) is None


def test_numero_ordine_finito_fra_i_riferimenti():
    testi, sol = caso("22")
    o = sol["documenti"]["ordine"]
    o["numero"], o["riferimento_ordine"] = None, "448-26"
    e = elabora(Finto(sol["documenti"]), testi)
    assert e["esito"] == "ok" and e["documenti"]["ordine"]["dati"]["numero"] == "448-26"
    assert [d["tipo"] for d in e["differenze"]] == ["numero_spostato"]


def test_numero_non_spostato_in_ddt_e_fattura():
    """Li' il riferimento e' davvero un altro documento: il numero che manca resta mancante."""
    testi, sol = caso("22")
    sol["documenti"]["fattura"]["numero"] = None
    e = elabora(Finto(sol["documenti"]), testi)
    assert [d["tipo"] for d in gravi(e)] == ["campo_mancante"]


def test_nome_di_chi_compra_nelle_istruzioni(monkeypatch):
    class Spia(Finto):
        def chiedi(self, istruzioni, *a):
            self.viste = istruzioni
            return super().chiedi(istruzioni, *a)
    testi, sol = caso("05")
    m = Spia(sol["documenti"])
    monkeypatch.setenv("MIA_AZIENDA", "Officine Bellandi Srl")
    leggi(m, "ordine", testi["ordine"])
    assert "Officine Bellandi Srl: non e' mai il fornitore" in m.viste


def test_ogni_differenza_cita_il_punto_del_documento():
    testi, sol = caso("05")
    f = gravi(elabora(Finto(sol["documenti"]), testi))[0]["fonti"]
    assert [x["documento"] for x in f] == ["ordine", "fattura"]
    assert "79,00" in f[0]["testo"] and "86,50" in f[1]["testo"]


def test_mail_solo_se_serve():
    testi, sol = caso("01")
    assert elabora(Finto(sol["documenti"]), testi)["mail"] == ""
    testi, sol = caso("05")
    assert "60,00 €" in elabora(Finto(sol["documenti"]), testi)["mail"]


# ---- risposte del modello fuori formato ----
def test_json_sbagliato_riprova_una_volta_poi_errore():
    testi, sol = caso("01")
    buono = json.dumps(sol["documenti"]["ddt"])
    m = Finto({"ddt": ["non lo so", f"```json\n{buono}\n```"]})
    assert leggi(m, "ddt", testi["ddt"])["tentativi"] == 2
    with pytest.raises(ErroreMotore):
        leggi(Finto({"ddt": ["{}", "{}"]}), "ddt", testi["ddt"])


# ---- motore API compatibile OpenAI, contro un server finto in locale ----
@pytest.fixture
def server():
    ricevute = []

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            corpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            ricevute.append((self.path, self.headers.get("Authorization"), corpo))
            vecchio = corpo["model"] == "vecchio" and corpo.get("response_format", {}).get("type") == "json_schema"
            stato = 400 if vecchio else 500 if corpo["model"] == "rotto" else 200
            self.send_response(stato)
            self.end_headers()
            self.wfile.write(json.dumps({"choices": [{"message": {"content": "{\"a\": 1}"}}]}).encode())

        def log_message(self, *a):
            pass

    s = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}/v1", ricevute
    s.shutdown()


def test_api_compatibile_openai(server):
    url, ricevute = server
    assert MotoreApi(url, "nuovo", "prova").chiedi("i", "t", {}) == '{"a": 1}'
    assert ricevute[0][0] == "/v1/chat/completions" and ricevute[0][1] == "Bearer prova"
    MotoreApi(url, "vecchio").chiedi("i", "t", {})
    assert [r[2]["response_format"]["type"] for r in ricevute[1:]] == ["json_schema", "json_object"]
    with pytest.raises(ErroreMotore, match="500"):
        MotoreApi(url, "rotto").chiedi("i", "t", {})


def test_motore_da_configurazione(monkeypatch):
    monkeypatch.delenv("MODELLO_URL", raising=False)
    with pytest.raises(ErroreMotore):
        crea_motore("api")
    with pytest.raises(ErroreMotore):
        crea_motore("boh")


# ---- file ----
def test_file_non_leggibili():
    with pytest.raises(ValueError):
        leggi_file("rotto.pdf", b"%PDF-rotto")
    assert leggi_file("a.txt", "Quantità".encode("cp1252")) == "Quantità"


# ---- pagina e registro ----
@pytest.fixture
def web(tmp_path):
    testi, sol = caso("05")
    arch = Archivio(tmp_path / "p.db")
    with TestClient(crea_app(arch, Finto(sol["documenti"]), esempi=False)) as c:
        yield c, testi, arch


def test_giro_completo_e_registro(web):
    c, testi, arch = web
    p = c.post("/api/pratiche", json={"nome": "prova", **testi}).json()
    assert p["stato"] == "in_attesa" and p["esito"] == "differenze" and p["registro"] == []
    u = f"/api/pratiche/{p['id']}/decisione"
    assert c.post(u, json={"azione": "approva", "chi": "  "}).status_code == 422
    assert c.post(u, json={"azione": "paga", "chi": "Anna"}).status_code == 422
    c.post(u, json={"azione": "correggi", "chi": "Anna", "mail": "testo mio"})
    p = c.post(u, json={"azione": "approva", "chi": "Anna", "nota": "ok"}).json()
    assert p["stato"] == "approvata" and p["mail"] == "testo mio"
    assert [(r["prima"], r["dopo"]) for r in p["registro"]] == [("in_attesa", "corretta"), ("corretta", "approvata")]
    with sqlite3.connect(arch.file) as db, pytest.raises(sqlite3.DatabaseError):
        db.execute("delete from registro")


def test_file_caricati_e_richieste_sbagliate(web):
    c, testi, _ = web
    pdf = next(p for p in CARTELLE if p.name.startswith("05")) / "fattura.pdf"
    r = c.post("/api/pratiche/file", data={"nome": "x"}, files={
        "ordine": ("o.txt", testi["ordine"].encode()), "ddt": ("d.txt", testi["ddt"].encode()),
        "fattura": ("f.pdf", pdf.read_bytes())})
    assert r.status_code == 201 and r.json()["esito"] == "differenze"
    assert c.post("/api/pratiche/file", data={"nome": "x"}, files={"fattura": ("f.pdf", b"%PDF-x")}).status_code == 422
    assert c.post("/api/pratiche", json={"nome": "vuota"}).status_code == 422
    assert c.get("/api/pratiche/999").status_code == 404
    assert c.post("/api/pratiche/999/decisione", json={"azione": "approva", "chi": "Anna"}).status_code == 404


def test_senza_modello_documenti_nuovi_errore_chiaro(tmp_path):
    with TestClient(crea_app(Archivio(tmp_path / "p.db"), crea_motore("esempi"), esempi=False)) as c:
        r = c.post("/api/pratiche", json={"nome": "nuova", "fattura": "FATTURA N. 1"})
        assert r.status_code == 503 and "MOTORE" in r.json()["detail"]
        assert c.get("/api/pratiche").json() == []


def test_primo_avvio_interrotto_non_lascia_esempi_a_meta(tmp_path, monkeypatch):
    import bolle.app as app
    vere, lette = app.elabora, []

    def si_ferma_alla_sesta(m, testi):
        lette.append(1)
        if len(lette) == 6:
            raise KeyboardInterrupt
        return vere(m, testi)

    arch = Archivio(tmp_path / "p.db")
    monkeypatch.setattr(app, "elabora", si_ferma_alla_sesta)
    with pytest.raises(KeyboardInterrupt):
        app.carica_esempi(arch)
    assert arch.elenco() == []
    monkeypatch.setattr(app, "elabora", vere)
    app.carica_esempi(arch)
    assert len(arch.elenco()) == 12
