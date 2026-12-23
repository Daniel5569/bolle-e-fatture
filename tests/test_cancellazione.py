"""Cancellare una pratica con tutto quello che la riguarda, a mano o dopo i mesi scelti."""
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import openpyxl
import pytest
from fastapi.testclient import TestClient

from bolle import archivio as modulo
from bolle.app import crea_app
from bolle.archivio import Archivio
from bolle.motori import crea_motore

from .test_bolle import Finto, caso

SEGRETO = "Zanardelli Ferramenta 7731"


def riempi(arch, nome="pratica", quando=None):
    dati = {"documenti": {}, "differenze": [], "esito": "ok", "segno": SEGRETO}
    id_ = arch.aggiungi(f"{nome} {SEGRETO}", "finto", dati, f"mail {SEGRETO}", {"ddt": [b"JPEG " + SEGRETO.encode()]})
    if quando:
        with sqlite3.connect(arch.file) as c:
            c.execute("update pratiche set creata=? where id=?", (quando.isoformat(), id_))
        c.close()
    return id_


def conta(arch, tabella):
    c = sqlite3.connect(arch.file)
    try:
        return c.execute(f"select count(*) from {tabella}").fetchone()[0]
    finally:
        c.close()


def test_cancellare_una_pratica_toglie_tutto_e_lascia_una_riga(tmp_path):
    testi, sol = caso("05")
    arch = Archivio(tmp_path / "p.db", tmp_path / "g.db")
    with TestClient(crea_app(arch, Finto(sol["documenti"]), esempi=False)) as c:
        via, resta = (c.post("/api/pratiche", json={"nome": n, **testi}).json()["id"] for n in ("da togliere", "da tenere"))
        for i in (via, resta):
            c.post(f"/api/pratiche/{i}/decisione", json={"azione": "approva", "chi": "Anna", "nota": "nota mia"})
        u = f"/api/pratiche/{via}/cancella"
        for sbagliata in ({"chi": "Anna"}, {"chi": "Anna", "conferma": False}, {"chi": " ", "conferma": True}):
            assert c.post(u, json=sbagliata).status_code == 422
        assert c.get(f"/api/pratiche/{via}").status_code == 200  # senza conferma non succede niente

        assert c.post(u, json={"chi": "Bruno", "conferma": True}).status_code == 200
        assert c.get(f"/api/pratiche/{via}").status_code == 404 and c.post(u, json={"chi": "Bruno", "conferma": True}).status_code == 404
        assert [p["id"] for p in c.get("/api/pratiche").json()] == [resta]
        x = tmp_path / "a.xlsx"
        x.write_bytes(c.get("/api/approvate.xlsx").content)
        assert {r[0] for r in openpyxl.load_workbook(x)["Fatture"].iter_rows(min_row=2, values_only=True)} == {"da tenere"}
        assert len(c.get(f"/api/pratiche/{resta}").json()["registro"]) == 1 == conta(arch, "registro")
        riga, = c.get("/api/cancellate").json()
        assert {k: riga[k] for k in ("pratica", "chi", "motivo")} == {"pratica": via, "chi": "Bruno", "motivo": "a mano"}
        assert set(riga) == {"pratica", "quando", "chi", "motivo"}


def test_nel_file_non_restano_i_dati_cancellati(tmp_path):
    arch = Archivio(tmp_path / "p.db", tmp_path / "g.db")
    id_ = riempi(arch)
    arch.decidi(id_, "approva", "Anna", SEGRETO, f"mail nuova {SEGRETO}")
    assert SEGRETO.encode() in (tmp_path / "p.db").read_bytes()
    assert arch.cancella(id_, "Bruno")
    assert conta(arch, "immagini") == 0 == conta(arch, "registro")
    assert SEGRETO.encode() not in (tmp_path / "p.db").read_bytes()


def test_il_registro_resta_fisso_anche_in_un_archivio_vecchio(tmp_path):
    f = tmp_path / "p.db"
    vecchio = sqlite3.connect(f)  # un archivio fatto dal programma di prima, con il blocco totale
    vecchio.executescript(modulo.SCHEMA.split("create table if not exists cancellate")[0] + """
create trigger if not exists registro_fisso_u before update on registro begin select raise(abort,'registro fisso'); end;
create trigger if not exists registro_fisso_d before delete on registro begin select raise(abort,'registro fisso'); end;""")
    vecchio.close()
    arch = Archivio(f, tmp_path / "g.db")
    a, b = riempi(arch), riempi(arch)
    for i in (a, b):
        arch.decidi(i, "approva", "Anna")
    assert arch.cancella(a, "Bruno")
    c = sqlite3.connect(f)
    for vietato in ("delete from registro", "update registro set chi='x'", "delete from cancellate", "update cancellate set chi='x'"):
        with pytest.raises(sqlite3.DatabaseError, match="fisso"):
            c.execute(vietato)
    c.close()


def test_il_numero_di_una_pratica_cancellata_non_si_riusa(tmp_path):
    arch = Archivio(tmp_path / "p.db", tmp_path / "g.db")
    prima = riempi(arch)
    arch.cancella(prima, "Bruno")
    assert riempi(arch) == prima + 1


def test_svuotare_l_archivio_non_fa_tornare_gli_esempi(tmp_path):
    arch = Archivio(tmp_path / "p.db", tmp_path / "g.db")
    arch.cancella(riempi(arch), "Bruno")
    with TestClient(crea_app(arch, Finto({}))) as c:
        assert c.get("/api/pratiche").json() == []


def test_cancella_anche_lo_stato_salvato_dal_flusso_langgraph(tmp_path):
    pytest.importorskip("langgraph.checkpoint.sqlite")
    from bolle.grafo import ErroreFlusso, Flusso
    arch = Archivio(tmp_path / "p.db", tmp_path / "g.db")
    testi = {**caso("05")[0]}
    f = Flusso(crea_motore("esempi"), arch, tmp_path / "g.db")
    try:
        id_ = f.avvia("x", testi)["domanda"]["pratica"]
        filo = arch.pratica(id_)["filo"]
        assert arch.cancella(id_, "Bruno")
        with pytest.raises(ErroreFlusso, match="non esiste"):
            f.stato(filo)
    finally:
        f.chiudi()
    pezzo = testi["fattura"].strip().splitlines()[0].encode()
    assert all(pezzo not in x.read_bytes() for x in tmp_path.glob("g.db*"))


# ---- cancellazione automatica ----
def test_cancellazione_automatica_spenta_di_base(tmp_path, monkeypatch):
    monkeypatch.delenv("CANCELLA_DOPO_MESI", raising=False)
    arch = Archivio(tmp_path / "p.db", tmp_path / "g.db")
    riempi(arch, quando=datetime(2001, 1, 1, tzinfo=timezone.utc))
    with TestClient(crea_app(arch, Finto({}), esempi=False)) as c:
        assert len(c.get("/api/pratiche").json()) == 1
        assert c.get("/api/cancellate").json() == []


def test_cancellazione_automatica_dopo_i_mesi_scelti(tmp_path, monkeypatch):
    monkeypatch.setenv("CANCELLA_DOPO_MESI", "6")
    arch = Archivio(tmp_path / "p.db", tmp_path / "g.db")
    ora = datetime.now(timezone.utc)
    vecchia, nuova = riempi(arch, "vecchia", ora - timedelta(days=190)), riempi(arch, "nuova", ora - timedelta(days=170))
    with TestClient(crea_app(arch, Finto({}), esempi=False)) as c:
        assert [p["id"] for p in c.get("/api/pratiche").json()] == [nuova]
        assert [(r["pratica"], r["chi"], r["motivo"]) for r in c.get("/api/cancellate").json()] == [
            (vecchia, "il programma", "dopo 6 mesi")]


def test_il_programma_acceso_da_giorni_cancella_lo_stesso(tmp_path, monkeypatch):
    monkeypatch.setenv("CANCELLA_DOPO_MESI", "6")
    monkeypatch.setattr("bolle.app.OGNI", 0.05)
    arch = Archivio(tmp_path / "p.db", tmp_path / "g.db")
    with TestClient(crea_app(arch, Finto({}), esempi=False)):
        riempi(arch, quando=datetime(2001, 1, 1, tzinfo=timezone.utc))
        fine = time.time() + 5
        while arch.elenco() and time.time() < fine:
            time.sleep(0.02)
        assert arch.elenco() == []


def test_i_mesi_si_contano_sul_calendario():
    ora = datetime(2026, 8, 31, 12, tzinfo=timezone.utc)
    assert modulo.mesi_prima(ora, 6) == datetime(2026, 2, 28, 12, tzinfo=timezone.utc)
    assert modulo.mesi_prima(ora, 20) == datetime(2024, 12, 31, 12, tzinfo=timezone.utc)


@pytest.mark.parametrize("valore", ["sei", "-1", "1,5"])
def test_mesi_scritti_male_il_programma_non_parte(tmp_path, monkeypatch, valore):
    monkeypatch.setenv("CANCELLA_DOPO_MESI", valore)
    with pytest.raises(ValueError, match="CANCELLA_DOPO_MESI"), TestClient(crea_app(Archivio(tmp_path / "p.db", tmp_path / "g.db"), Finto({}), esempi=False)):
        pass


def test_due_cancellazioni_insieme_una_sola_riga(tmp_path):
    arch = Archivio(tmp_path / "p.db", tmp_path / "g.db")
    id_ = riempi(arch)
    with ThreadPoolExecutor(4) as p:
        assert sorted(p.map(lambda _: arch.cancella(id_, "Bruno"), range(4))) == [False, False, False, True]
    assert conta(arch, "cancellate") == 1
