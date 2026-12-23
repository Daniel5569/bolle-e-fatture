"""Quello che serve prima di usare documenti veri: modelli che rifiutano `temperature`, solo https."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from bolle.motori import ErroreMotore, MotoreApi, crea_motore


# ---- modelli che rifiutano `temperature` ----
@pytest.fixture
def servizio():
    """Rifiuta `temperature` come i modelli che ragionano. "vecchio" rifiuta anche json_schema, "chiuso" rifiuta tutto."""
    ricevute = []

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            corpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            ricevute.append(corpo)
            stato, d = 200, {"choices": [{"message": {"content": "{}"}}]}
            if "temperature" in corpo or corpo["model"] == "chiuso":
                stato, d = 400, {"error": {"message": "Unsupported value: 'temperature' does not support 0 with this model.",
                                           "param": "temperature", "code": "unsupported_value"}}
            elif corpo["model"] == "vecchio" and corpo.get("response_format", {}).get("type") == "json_schema":
                stato, d = 400, {"error": {"message": "response_format not supported"}}
            self.send_response(stato)
            self.end_headers()
            self.wfile.write(json.dumps(d).encode())

        def log_message(self, *a):
            pass

    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, args=(0.01,), daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}/v1", ricevute
    s.shutdown()


def test_temperature_rifiutata_si_riprova_una_volta_e_si_ricorda(servizio):
    url, ricevute = servizio
    assert MotoreApi(url, "nuovo").chiedi("i", "t", {}) == "{}"
    assert ["temperature" in c for c in ricevute] == [True, False]
    assert ricevute[1]["response_format"]["type"] == "json_schema"  # il formato non c'entrava: resta il migliore
    MotoreApi(url, "nuovo").chiedi("i", "t", {})  # la pagina crea un motore per ogni pratica
    assert ["temperature" in c for c in ricevute] == [True, False, False]


def test_temperature_e_formato_rifiutati_insieme(servizio):
    url, ricevute = servizio
    assert MotoreApi(url, "vecchio").chiedi("i", "t", {}) == "{}"
    assert [("temperature" in c, c["response_format"]["type"]) for c in ricevute] == [
        (True, "json_schema"), (False, "json_schema"), (False, "json_object")]


def test_se_rifiuta_anche_senza_ci_si_ferma(servizio):
    url, ricevute = servizio
    with pytest.raises(ErroreMotore, match="400"):
        MotoreApi(url, "chiuso").chiedi("i", "t", None)
    assert len(ricevute) == 2


# ---- solo https, e niente riga di comando `claude` ----
@pytest.mark.parametrize("url", ["http://servizio.it/v1", "http://192.168.1.5:8000/v1", "http://localhost.servizio.it/v1",
                                 "http://localhost@servizio.it/v1", "ftp://127.0.0.1/v1", "servizio.it/v1", "http://[rotto/v1"])
def test_indirizzi_del_modello_rifiutati(url):
    with pytest.raises(ErroreMotore, match="https"):
        MotoreApi(url, "m")


def test_indirizzi_del_modello_accettati():
    for url in ("https://servizio.it/v1", "http://localhost:1234/v1", "http://127.0.0.1:1234/v1", "http://[::1]:1234/v1"):
        assert MotoreApi(url, "m").url == url


def test_claude_solo_con_documenti_dichiarati_inventati(monkeypatch):
    monkeypatch.setattr("bolle.motori.shutil.which", lambda _: "claude")
    monkeypatch.setenv("MOTORE", "claude")
    monkeypatch.delenv("DOCUMENTI_INVENTATI", raising=False)
    with pytest.raises(ErroreMotore, match="inventati"):
        crea_motore()
    monkeypatch.setenv("DOCUMENTI_INVENTATI", "si")
    assert crea_motore().nome.startswith("claude")
