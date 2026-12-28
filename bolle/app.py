"""Pagina web e API. Avvio: python avvia.py"""
import asyncio
import sqlite3
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from .archivio import Archivio, mesi_scelti
from .estrai import leggi_file, leggi_percorso
from .excel import scrivi
from .fatturapa import FatturaXml, leggi_fattura, sembra_fattura
from .foto import Foto
from .motori import ErroreMotore, crea_motore
from .pratica import elabora
from .schema import TIPI

RADICE = Path(__file__).resolve().parent.parent
OGNI = 3600  # secondi fra un controllo e l'altro delle pratiche da cancellare, col programma acceso
MASSIMO = 10 * 1024 * 1024  # le foto dei telefoni pesano


class Testi(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    nome: str = Field(min_length=1, max_length=120)
    ordine: str = Field("", max_length=100_000)
    ddt: str = Field("", max_length=100_000)
    fattura: str = Field("", max_length=100_000)
    nota: str = Field("", max_length=100_000)


class Decisione(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    azione: Literal["approva", "correggi", "rifiuta"]
    chi: str = Field(min_length=2, max_length=80)
    nota: str = Field("", max_length=1000)
    mail: Optional[str] = Field(None, max_length=20_000)


class Cancellazione(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    chi: str = Field(min_length=2, max_length=80)
    conferma: Literal[True]


def crea_app(archivio=None, motore=None, esempi=True):
    @asynccontextmanager
    async def vita(app):
        mesi = app.state.mesi = mesi_scelti()
        a = app.state.archivio = archivio or Archivio()
        if mesi:
            a.cancella_vecchie(mesi)
        # Un archivio svuotato apposta resta vuoto: gli esempi si caricano solo la prima volta.
        if esempi and not a.elenco() and not a.cancellate():
            carica_esempi(a)
        guardia = asyncio.create_task(_cancella_ogni_tanto(a, mesi)) if mesi else None
        yield
        if guardia:
            guardia.cancel()

    app = FastAPI(title="Bolle e fatture", lifespan=vita)

    def salva(nome, testi):
        if not any(isinstance(t, (Foto, FatturaXml)) or t.strip() for t in testi.values()):
            raise HTTPException(422, "Serve almeno un documento.")
        try:
            solo_xml = all(isinstance(t, FatturaXml) or t == "" for t in testi.values())
            m = None if solo_xml else motore or crea_motore()
            dati = elabora(m, testi)
        except ErroreMotore as e:
            raise HTTPException(503, str(e)) from e
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        nome_motore = m.nome if m else "nessun modello"
        id_ = app.state.archivio.aggiungi(nome, nome_motore, dati, dati.pop("mail"),
                                         {t: f.pagine for t, f in testi.items() if isinstance(f, Foto)})
        return app.state.archivio.pratica(id_)

    @app.get("/", include_in_schema=False)
    def pagina():
        return FileResponse(Path(__file__).parent / "web" / "index.html")

    @app.get("/api/pratiche")
    def elenco():
        return app.state.archivio.elenco()

    @app.get("/api/pratiche/{id_}")
    def una(id_: int):
        p = app.state.archivio.pratica(id_)
        if p is None:
            raise HTTPException(404, "Pratica non trovata.")
        return p

    @app.get("/api/pratiche/{id_}/foto/{tipo}/{pagina}")
    def foto(id_: int, tipo: str, pagina: int):
        j = app.state.archivio.immagine(id_, tipo, pagina)
        if j is None:
            raise HTTPException(404, "Foto non trovata.")
        return Response(j, media_type="image/jpeg")

    @app.post("/api/pratiche", status_code=201)
    def nuova(t: Testi):
        testi = {}
        for k in TIPI:
            testo = getattr(t, k)
            try:
                # L'XML incollato e' gia' testo: la codifica scritta nel file non vale piu'.
                testi[k] = leggi_fattura(testo.encode(), codifica="utf-8", nota=k == "nota") if sembra_fattura("", testo.encode()) else testo
            except ValueError as e:
                raise HTTPException(422, f"{k}: {e}") from e
        return salva(t.nome, testi)

    @app.post("/api/pratiche/file", status_code=201)
    def nuova_da_file(nome: str = Form(min_length=1, max_length=120),
                      ordine: Optional[UploadFile] = File(None), ddt: Optional[UploadFile] = File(None),
                      fattura: Optional[UploadFile] = File(None), nota: Optional[UploadFile] = File(None)):
        testi = {}
        for tipo, f in (("ordine", ordine), ("ddt", ddt), ("fattura", fattura), ("nota", nota)):
            if f is None or not f.filename:
                continue
            contenuto = f.file.read(MASSIMO + 1)
            if len(contenuto) > MASSIMO:
                raise HTTPException(413, f"{f.filename}: file troppo grande (massimo 10 MB).")
            try:
                testi[tipo] = leggi_file(f.filename, contenuto, tipo)
            except ValueError as e:
                raise HTTPException(422, f"{f.filename}: {e}") from e
        return salva(nome, testi)

    @app.get("/api/approvate.xlsx")
    def approvate():
        pratiche = app.state.archivio.approvate()
        if not pratiche:
            raise HTTPException(404, "Nessuna pratica approvata: nel file vanno solo quelle.")
        return Response(scrivi(pratiche), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": 'attachment; filename="righe-approvate.xlsx"'})

    @app.post("/api/pratiche/{id_}/decisione")
    def decidi(id_: int, d: Decisione):
        if not app.state.archivio.decidi(id_, d.azione, d.chi, d.nota, d.mail):
            raise HTTPException(404, "Pratica non trovata.")
        return app.state.archivio.pratica(id_)

    @app.post("/api/pratiche/{id_}/cancella")
    def cancella(id_: int, d: Cancellazione):
        if not app.state.archivio.cancella(id_, d.chi):
            raise HTTPException(404, "Pratica non trovata.")
        return {"cancellata": id_}

    @app.get("/api/cancellate")
    def cancellate():
        return app.state.archivio.cancellate()

    @app.get("/api/conservazione")
    def conservazione():
        return {"mesi": app.state.mesi}

    return app


async def _cancella_ogni_tanto(archivio, mesi):
    while True:
        await asyncio.sleep(OGNI)
        try:
            await asyncio.to_thread(archivio.cancella_vecchie, mesi)
        except (sqlite3.Error, OSError) as e:  # archivio occupato: si riprova al prossimo giro
            print(f"Cancellazione automatica non riuscita, riprovo: {type(e).__name__}", file=sys.stderr)


def carica_esempi(archivio):
    """Le 12 pratiche inventate, con le risposte registrate del modello vero."""
    m = crea_motore("esempi")
    pronte = []
    for cartella in sorted((RADICE / "dati" / "pratiche").glob("*")):
        testi = {p.stem: leggi_percorso(p) for p in sorted(cartella.iterdir()) if p.stem in TIPI}
        try:
            dati = elabora(m, testi)
        except ErroreMotore:
            continue  # risposta non ancora registrata
        nome = (cartella / "nome.txt").read_text("utf-8").strip()
        pronte.append((nome, dati, dati.pop("mail")))
    # Si salvano tutte alla fine: chi chiude il programma mentre legge non si ritrova con meta' degli esempi.
    for nome, dati, mail in pronte:
        archivio.aggiungi(nome, m.nome, dati, mail)
