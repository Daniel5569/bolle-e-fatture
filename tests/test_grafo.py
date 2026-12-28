"""Il flusso LangGraph, sulle risposte registrate del modello. Serve requirements-langgraph.txt."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("langgraph.checkpoint.sqlite")

from bolle.archivio import Archivio
from bolle.estrai import leggi_percorso
from bolle.grafo import ErroreFlusso, Flusso
from bolle.motori import ErroreMotore, crea_motore
from bolle.pratica import elabora
from bolle.schema import TIPI

RADICE = Path(__file__).resolve().parent.parent
CARTELLE = sorted((RADICE / "dati" / "pratiche").iterdir())


class Contato:
    """Le risposte registrate, contando le chiamate. `guasto`: il documento su cui dare errore."""

    def __init__(self, guasto=None):
        self.vero, self.guasto, self.letti = crea_motore("esempi"), guasto, []
        self.nome = self.vero.nome

    def chiedi(self, istruzioni, testo, schema, tipo=None, immagini=()):
        self.letti.append(tipo)
        if tipo == self.guasto:
            raise ErroreMotore("guasto di prova")
        return self.vero.chiedi(istruzioni, testo, schema, tipo)


def documenti_di(prefisso):
    c = next(c for c in CARTELLE if c.name.startswith(prefisso))
    return {p.stem: leggi_percorso(p) for p in c.iterdir() if p.stem in TIPI}


@pytest.fixture
def apri(tmp_path):
    """Ogni chiamata e' come riaprire il programma: stessi file, oggetti nuovi."""
    aperti = []

    def _apri(motore=None):
        f = Flusso(motore or Contato(), Archivio(tmp_path / "p.db"), tmp_path / "g.db")
        aperti.append(f)
        return f
    _apri.archivio = lambda: Archivio(tmp_path / "p.db")
    yield _apri
    for f in aperti:
        f.chiudi()


@pytest.mark.parametrize("cartella", CARTELLE, ids=lambda c: c.name)
def test_stesso_risultato_del_programma_di_prima(cartella, apri):
    testi = documenti_di(cartella.name)
    s = apri().avvia("x", testi)
    assert s["fase"] == "attende_persona"
    p, atteso = apri.archivio().pratica(s["domanda"]["pratica"]), elabora(crea_motore("esempi"), testi)
    assert {k: p[k] for k in atteso} == atteso
    assert p["stato"] == "in_attesa" and p["registro"] == []


@pytest.mark.parametrize("azione,stato", [("approva", "approvata"), ("rifiuta", "rifiutata")])
def test_chiudo_in_attesa_riapro_e_decido(azione, stato, apri):
    prima = apri()
    id_ = prima.avvia("x", documenti_di("05"))["id"]
    prima.chiudi()

    motore = Contato()
    dopo = apri(motore)
    assert dopo.stato(id_)["fase"] == "attende_persona"
    s = dopo.decidi(id_, azione, "Anna Prova", "nota")
    assert (s["fase"], s["stato"]) == ("finita", stato)
    assert motore.letti == []  # nessun documento riletto
    reg = apri.archivio().pratica(1)["registro"]
    assert [(r["chi"], r["azione"], r["dopo"], r["nota"]) for r in reg] == [("Anna Prova", azione, stato, "nota")]


def test_errore_su_un_documento_si_rilegge_solo_quello(apri):
    rotto = apri(Contato(guasto="fattura"))
    with pytest.raises(ErroreMotore):
        rotto.avvia("x", documenti_di("05"), "filo-1")
    rotto.chiudi()

    motore = Contato()
    f = apri(motore)
    assert f.stato("filo-1")["fase"] == "interrotta"
    assert f.riprendi("filo-1")["fase"] == "attende_persona"
    assert "fattura" in motore.letti and len(motore.letti) < 3


UCCIDI = """
import os, sqlite3, sys, time
from bolle.archivio import Archivio
from bolle.grafo import Flusso
from bolle.estrai import leggi_percorso
from bolle.motori import crea_motore
from pathlib import Path
punto, cartella, p, g = sys.argv[1:]
vero = crea_motore("esempi")
class M:
    nome = vero.nome
    def chiedi(self, i, testo, s, tipo=None, immagini=()):
        if punto == "lettura" and tipo == "fattura":
            fine = time.time() + 20          # aspetta che gli altri due documenti siano salvati
            while time.time() < fine:
                with sqlite3.connect(g) as c:
                    # tre: anche l'ingresso scrive "letti" (vuoto), prima dei due documenti
                    if c.execute("select count(*) from writes where channel='letti'").fetchone()[0] >= 3:
                        os._exit(9)
                time.sleep(0.05)
            os._exit(8)
        return vero.chiedi(i, testo, s, tipo)
class A(Archivio):
    def aggiungi(self, *a):
        n = super().aggiungi(*a)
        if punto == "archivia": os._exit(9)  # pratica scritta, passo non ancora segnato come fatto
        return n
    def decidi(self, *a):
        n = super().decidi(*a)
        if punto == "registra": os._exit(9)
        return n
f = Flusso(M(), A(p), g)
f.avvia("x", {q.stem: leggi_percorso(q) for q in Path(cartella).iterdir() if q.stem in ("ordine", "ddt", "fattura")}, "filo-1")
f.decidi("filo-1", "approva", "Anna Prova")
"""


@pytest.mark.parametrize("punto,riletti", [("lettura", ["fattura"]), ("archivia", []), ("registra", [])])
def test_processo_ucciso_a_meta_poi_ripreso(punto, riletti, apri, tmp_path):
    cartella = next(c for c in CARTELLE if c.name.startswith("05"))
    r = subprocess.run([sys.executable, "-c", UCCIDI, punto, str(cartella), str(tmp_path / "p.db"), str(tmp_path / "g.db")],
                       cwd=RADICE, env={**os.environ, "PYTHONPATH": str(RADICE)}, timeout=60)
    assert r.returncode == 9  # morto dove volevamo, senza chiudere niente

    motore = Contato()
    f = apri(motore)
    assert f.stato("filo-1")["fase"] == "interrotta"
    s = f.riprendi("filo-1")
    assert motore.letti == riletti
    if s["fase"] == "attende_persona":
        s = f.decidi("filo-1", "approva", "Anna Prova")
    assert (s["fase"], s["stato"]) == ("finita", "approvata")
    assert len(apri.archivio().elenco()) == 1  # nessuna pratica doppia
    assert len(apri.archivio().pratica(1)["registro"]) == 1  # nessuna decisione doppia


def test_richieste_sbagliate(apri):
    f = apri()
    with pytest.raises(ErroreFlusso):
        f.avvia("x", {"ordine": "  "})
    with pytest.raises(ErroreFlusso):
        f.stato("non-esiste")
    id_ = f.avvia("x", documenti_di("01"))["id"]
    for azione, chi in (("cancella", "Anna"), ("approva", " ")):
        with pytest.raises(ErroreFlusso):
            f.decidi(id_, azione, chi)
    with pytest.raises(ErroreFlusso):
        f.avvia("x", documenti_di("01"), id_)
    f.decidi(id_, "approva", "Anna")
    with pytest.raises(ErroreFlusso):  # gia' decisa
        f.decidi(id_, "rifiuta", "Anna")
    assert apri.archivio().pratica(1)["stato"] == "approvata"


def test_due_pratiche_non_si_mescolano(apri):
    f = apri()
    a, b = f.avvia("a", documenti_di("05"))["id"], f.avvia("b", documenti_di("08"))["id"]
    f.decidi(b, "rifiuta", "Anna")
    assert f.stato(a)["fase"] == "attende_persona"
    assert [p["stato"] for p in apri.archivio().elenco()] == ["in_attesa", "rifiutata"]


def test_valore_inventato_arriva_alla_persona(apri):
    class Inventa(Contato):
        def chiedi(self, i, testo, s, tipo=None, immagini=()):
            r = super().chiedi(i, testo, s, tipo)
            return json.dumps({**json.loads(r), "totale": "9.999,99"}) if tipo == "fattura" else r
    s = apri(Inventa()).avvia("x", documenti_di("01"))
    assert s["domanda"]["da_controllare"] == [
        {"documento": "fattura", "campo": "totale", "valore": "9.999,99", "motivo": "non_trovato"}]
    assert s["domanda"]["esito"] == "da_controllare"


def test_una_foto_viene_rifiutata_con_un_motivo(apri):
    from bolle.foto import Foto
    with pytest.raises(ErroreFlusso, match="foto"):
        apri(Contato()).avvia("con foto", {"ddt": Foto([b"x"])})
