"""Foto e scansioni: due letture che devono coincidere. Modello finto, nessuna rete."""
import copy
import json
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from bolle.app import crea_app
from bolle.archivio import Archivio
from bolle.estrai import leggi_file
from bolle.foto import LATO, Foto, a_mano, solo_stampato
from bolle.motori import ErroreMotore, crea_motore
from bolle.pratica import elabora

from .test_bolle import caso, gravi, server  # noqa: F401


class DueLetture:
    nome = "finto"

    def __init__(self, trascrizioni, campi):
        self.trascrizioni, self.campi, self.chieste = trascrizioni, campi, []

    def chiedi(self, istruzioni, testo, schema, tipo=None, immagini=()):
        self.chieste.append((istruzioni, testo, schema, immagini))
        return self.trascrizioni[tipo] if schema is None else json.dumps(self.campi[tipo])


def jpg(misura=(60, 80)):
    b = BytesIO()
    Image.new("RGB", misura, "white").save(b, "JPEG")
    return b.getvalue()


FOTO = {t: Foto([b"x"]) for t in ("ordine", "ddt", "fattura")}


def test_due_letture_uguali_stesse_differenze_del_testo():
    testi, sol = caso("05")
    m = DueLetture(testi, sol["documenti"])
    e = elabora(m, FOTO)
    assert [(d["tipo"], d["euro"]) for d in gravi(e)] == [(x["tipo"], x["euro"]) for x in sol["errori"]]
    assert e["documenti"]["fattura"]["foto"] == 1 and e["documenti"]["fattura"]["testo"] == testi["fattura"]
    # Sei richieste, tutte con la foto; chi compila i campi non riceve la trascrizione.
    assert len(m.chieste) == 6 and all(c[3] == [b"x"] for c in m.chieste)
    assert not any(t.strip() in c[0] + c[1] for t in testi.values() for c in m.chieste)


def test_letture_diverse_da_controllare_e_fuori_dai_conti():
    testi, sol = caso("01")
    campi = copy.deepcopy(sol["documenti"])
    campi["fattura"]["righe"][0]["prezzo_unitario"] = "9,99"
    e = elabora(DueLetture(testi, campi), FOTO)
    assert [d["tipo"] for d in gravi(e)] == ["valore_non_verificato"] and e["mail"] == ""
    assert "due letture non coincidono" in gravi(e)[0]["spiegazione"]


def test_stesso_errore_due_volte_passa():
    """Il limite del metodo, scritto come prova: due letture sbagliate uguali non si scoprono."""
    testi, sol = caso("01")
    d = sol["documenti"]
    giusto = d["ordine"]["fornitore"]
    d["ordine"]["fornitore"] = giusto[:-1] + "X"
    testi["ordine"] = testi["ordine"].replace(giusto, giusto[:-1] + "X")
    assert elabora(DueLetture(testi, d), FOTO)["esito"] == "ok"


def test_penna_e_timbri_non_confermano_lo_stampato():
    t = "A1 | 1[?] | [a mano: 12]\n[timbro: PAGATO\n15/12]\n[firma]\nfine"
    assert solo_stampato(t).count("\n") == t.count("\n") and "12" not in solo_stampato(t)
    assert a_mano(t) == [(1, "12")]


def test_scritta_a_mano_segnalata():
    testi, sol = caso("01")
    testi["ddt"] += "\n[a mano: mancano 2 pezzi]"
    e = elabora(DueLetture(testi, sol["documenti"]), FOTO)
    assert [d["tipo"] for d in gravi(e)] == ["scritta_a_mano"] and e["esito"] == "da_controllare"
    assert "mancano 2 pezzi" in gravi(e)[0]["fonti"][0]["testo"]


def test_campo_illeggibile_non_finisce_nella_mail():
    testi, sol = caso("01")
    sol["documenti"]["fattura"]["totale"] = None
    e = elabora(DueLetture(testi, sol["documenti"]), FOTO)
    assert [d["tipo"] for d in gravi(e)] == ["campo_non_letto"] and e["mail"] == ""


def test_file_immagine_e_scansione():
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas
    f = leggi_file("Foto.JPG", jpg((4000, 3000)))
    assert Image.open(BytesIO(f.pagine[0])).size == (LATO, LATO * 3 // 4)
    b = BytesIO()
    c = canvas.Canvas(b)
    for _ in range(2):
        c.drawImage(ImageReader(BytesIO(jpg())), 0, 0, 500, 700)
        c.showPage()
    c.save()
    assert len(leggi_file("scansione.pdf", b.getvalue()).pagine) == 2
    with pytest.raises(ValueError):
        leggi_file("rotta.jpg", b"\xff\xd8\xff niente")


def test_foto_nella_pagina(tmp_path):
    testi, sol = caso("05")
    with TestClient(crea_app(Archivio(tmp_path / "p.db"), DueLetture(testi, sol["documenti"]), esempi=False)) as c:
        r = c.post("/api/pratiche/file", data={"nome": "x"}, files={"fattura": ("f.jpg", jpg())}).json()
        u = f"/api/pratiche/{r['id']}/foto/fattura/"
        assert c.get(u + "0").content[:3] == b"\xff\xd8\xff" and c.get(u + "1").status_code == 404


def test_api_manda_le_immagini(server):  # noqa: F811
    from bolle.motori import MotoreApi
    url, ricevute = server
    MotoreApi(url, "nuovo").chiedi("i", "t", None, "ddt", [b"x"])
    corpo = ricevute[0][2]
    assert "response_format" not in corpo
    assert corpo["messages"][1]["content"][0]["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_esempi_non_leggono_foto():
    with pytest.raises(ErroreMotore):
        crea_motore("esempi").chiedi("i", "t", None, "ddt", [b"x"])


@pytest.mark.parametrize("tipo", ["ordine", "ddt", "fattura"])
def test_codice_dubbio_non_diventa_un_accusa(tipo):
    """Trovato con la prova sulle foto: un codice letto male nel DDT faceva sembrare la merce non consegnata."""
    testi, sol = caso("01")
    sol["documenti"][tipo]["righe"][0]["codice"] = "QWK-999"
    e = elabora(DueLetture(testi, sol["documenti"]), FOTO)
    assert {d["livello"] for d in gravi(e)} == {"controllare"} and e["mail"] == ""


def test_firma_detta_a_chi_decide():
    testi, sol = caso("01")
    testi["ddt"] += "\n[firma]"
    e = elabora(DueLetture(testi, sol["documenti"]), FOTO)
    assert e["esito"] == "ok" and [d["tipo"] for d in e["differenze"] if d["tipo"] == "firma"] == ["firma"]
