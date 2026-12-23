"""prove/confronta_modelli.py contro un servizio finto che si comporta male in tutti i modi previsti."""
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE / "prove"))

import confronta_modelli as cm  # noqa: E402

from bolle.motori import impronta  # noqa: E402

CHIAVE = "sk-segretissima-123456"
RISPOSTE = {}
for _g in ("giro-3", "nuove-2", "email"):
    RISPOSTE |= json.loads((RADICE / "prove" / "risultati" / _g / "risposte-registrate.json").read_text("utf-8"))["risposte"]
GIUSTA_PROVA = json.dumps({
    "fornitore": "Bulloneria Esempio Srl", "numero": "77", "data": "03/12/2026", "riferimento_ordine": "OA-2026/900",
    "righe": [{"codice": "BX-0101", "descrizione": "Bullone di prova", "quantita": "25", "prezzo_unitario": None, "importo": None}],
    "imponibile": None, "aliquota_iva": None, "iva": None, "totale": None})


class Servizio:
    """`guasto(numero_richiesta, corpo)` ritorna (stato, intestazioni, testo) oppure None per rispondere bene."""

    def __init__(self):
        self.richieste, self.guasto, self.blocco = [], lambda n, corpo: None, threading.Lock()
        noi = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                corpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                with noi.blocco:
                    noi.richieste.append((corpo, self.headers.get("Authorization")))
                    n = len(noi.richieste)
                stato, testa, testo = noi.guasto(n, corpo) or (200, {}, noi.busta(noi.giusta(corpo)))
                try:
                    self.send_response(stato)
                    for k, v in testa.items():
                        self.send_header(k, v)
                    self.end_headers()
                    self.wfile.write(testo.encode())
                except OSError:
                    pass  # chi chiedeva si e' stancato di aspettare

            def log_message(self, *a):
                pass

        self.s = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.s.daemon_threads = True
        threading.Thread(target=self.s.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.s.server_port}/v1"

    @staticmethod
    def giusta(corpo):
        testo = corpo["messages"][1]["content"]
        return next((RISPOSTE[i] for t in ("ordine", "ddt", "fattura") if (i := impronta(t, testo)) in RISPOSTE), GIUSTA_PROVA)

    @staticmethod
    def busta(contenuto):
        return json.dumps({"model": "finto", "choices": [{"message": {"content": contenuto}}],
                           "usage": {"prompt_tokens": 100, "completion_tokens": 10}})


@pytest.fixture
def servizio(monkeypatch):
    monkeypatch.setenv("MODELLO_CHIAVE", CHIAVE)
    s = Servizio()
    yield s
    s.s.shutdown()


def lancia(s, cartella, *altro, pause=None):
    return cm.principale(["--base-url", s.url, "--modello", "finto", "--cartella", str(cartella), "--insieme", "8", *altro],
                         dormi=(pause if pause is not None else []).append)


def misure(cartella):
    return json.loads((cartella / "misure.json").read_text("utf-8"))


def test_tutto_bene_e_la_chiave_non_esce(servizio, tmp_path, capsys):
    assert lancia(servizio, tmp_path) == 0
    t = misure(tmp_path)["totale"]
    assert (t["documenti"], t["errori_trovati"], t["errori_attesi"]) == (77, 18, 18)
    assert (t["campi_giusti"], t["campi_totali"], t["falsi_allarmi"]) == (1287, 1288, 3)
    assert (t["token_entrata"], t["token_uscita"]) == (7700, 770)
    assert t == {**t, **{k: v for k, v in misure(tmp_path)["haiku_stesso_programma"].items() if k in cm.SOMME}}
    assert len(servizio.richieste) == 78  # una di prova, poi una per documento
    assert all(a == f"Bearer {CHIAVE}" for _, a in servizio.richieste)
    uscita = "".join(capsys.readouterr())
    assert CHIAVE not in uscita
    assert not any(CHIAVE.encode() in f.read_bytes() for f in tmp_path.rglob("*") if f.is_file())
    assert "<script" not in (tmp_path / "pagina.html").read_text("utf-8")


def test_servizio_che_ripete_la_chiave(servizio, tmp_path, capsys):
    servizio.guasto = lambda n, c: (200, {}, servizio.busta(CHIAVE)) if n > 1 else None
    assert lancia(servizio, tmp_path) == 0  # il modello sbaglia tutto, ma la prova e' completa
    assert CHIAVE not in "".join(capsys.readouterr())
    assert not any(CHIAVE.encode() in f.read_bytes() for f in tmp_path.rglob("*") if f.is_file())
    t = misure(tmp_path)["totale"]
    assert t["documenti_non_letti"] == 77 and t["campi_giusti"] == 0 and t["persi_per_il_servizio"] == 0


def test_429_500_e_risposta_non_json_si_riprovano(servizio, tmp_path):
    # La prima richiesta di quattro documenti va male, la seconda bene.
    testi = [x[3] for x in cm.documenti()][5:9]
    guasti = dict(zip(testi, [(429, {"Retry-After": "7"}, "piano"), (500, {}, "rotto"), (200, {}, "<html>ciao</html>"), (503, {}, "")]))
    servizio.guasto = lambda n, c: guasti.pop(c["messages"][1]["content"], None)
    pause = []
    assert lancia(servizio, tmp_path, pause=pause) == 0
    t = misure(tmp_path)["totale"]
    assert t["riprove"] == 4 and t["campi_giusti"] == 1287 and sorted(pause) == [2, 2, 2, 7]


@pytest.mark.parametrize("accettato", ["json_object", None])
def test_modello_senza_formato_strutturato(servizio, tmp_path, accettato):
    def guasto(n, corpo):
        formato = corpo.get("response_format", {}).get("type")
        return None if formato == accettato else (400, {}, "response_format non supportato")
    servizio.guasto = guasto
    assert lancia(servizio, tmp_path) == 0
    assert misure(tmp_path)["totale"]["campi_giusti"] == 1287
    assert len(servizio.richieste) == 78 + (1 if accettato else 2)  # il formato si cerca una volta sola


def test_ragionamento_e_testo_intorno_al_json(servizio, tmp_path):
    servizio.guasto = lambda n, c: (200, {}, servizio.busta(
        "<think>forse {\"numero\": \"9\"}?</think>\nEcco:\n```json\n" + servizio.giusta(c) + "\n```"))
    assert lancia(servizio, tmp_path) == 0
    assert misure(tmp_path)["totale"]["campi_giusti"] == 1287


def test_servizio_lento(servizio, tmp_path, capsys):
    servizio.guasto = lambda n, c: time.sleep(1.5)
    assert lancia(servizio, tmp_path, "--attesa", "0.3", "--riprove", "1") == 1
    assert "ReadTimeout" in capsys.readouterr().err and len(servizio.richieste) == 2


def test_si_ferma_e_riprende(servizio, tmp_path, capsys):
    servizio.guasto = lambda n, c: (500, {}, "") if n > 20 else None
    assert lancia(servizio, tmp_path, "--riprove", "0") == 1
    assert "INCOMPLETA" in capsys.readouterr().err
    assert "Prova incompleta" in (tmp_path / "pagina.html").read_text("utf-8")
    assert len(servizio.richieste) < 78  # non insiste contro un servizio caduto
    letti = 77 - misure(tmp_path)["totale"]["documenti_mancanti"] - misure(tmp_path)["totale"]["persi_per_il_servizio"]
    assert letti == 19
    prima, servizio.guasto = len(servizio.richieste), lambda n, c: None
    assert lancia(servizio, tmp_path) == 0
    assert len(servizio.richieste) - prima == 1 + 77 - letti  # la prova, poi solo quelli che mancano
    assert misure(tmp_path)["totale"]["campi_giusti"] == 1287
    assert "Prova incompleta" not in (tmp_path / "pagina.html").read_text("utf-8")


@pytest.mark.parametrize("stato,parola", [(401, "chiave"), (404, "indirizzo"), (400, "rifiuta")])
def test_la_prova_dice_cosa_non_va(servizio, tmp_path, capsys, stato, parola):
    servizio.guasto = lambda n, c: (stato, {}, f"errore per {CHIAVE}")
    assert lancia(servizio, tmp_path) == 1
    err = capsys.readouterr().err
    assert parola in err and CHIAVE not in err and not list(tmp_path.iterdir())


def test_solo_prova_non_scrive_niente(servizio, tmp_path):
    assert lancia(servizio, tmp_path, "--solo-prova") == 0
    assert len(servizio.richieste) == 1 and not list(tmp_path.iterdir())


def test_indirizzi_rifiutati_e_impostazioni_diverse(servizio, tmp_path, capsys):
    for url in ("http://servizio.it/v1", "https://u:p@servizio.it/v1", "https://servizio.it/v1?key=1", "servizio.it"):
        assert cm.principale(["--base-url", url, "--modello", "x"]) == 1
    assert cm.principale(["--base-url", "https://servizio.it/v1", "--modello", CHIAVE]) == 1
    assert CHIAVE not in "".join(capsys.readouterr())
    (tmp_path / "impostazioni.json").write_text(json.dumps(
        {"base_url": servizio.url, "modello": "altro", "extra": {}, "istruzioni": ""}), "utf-8")
    assert lancia(servizio, tmp_path) == 1 and not servizio.richieste


def test_la_parola_null_vale_come_vuoto():
    from bolle.schema import Documento
    d = Documento.model_validate_json(GIUSTA_PROVA.replace("null", '"null"'))
    assert d == Documento.model_validate_json(GIUSTA_PROVA)
