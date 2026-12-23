"""Apre la pagina con le 8 pratiche fotografate, dalle risposte gia' registrate. Nessun modello.

  python prove/mostra_foto.py [porta]      poi aprire http://127.0.0.1:8047
"""
import sys
import tempfile
from pathlib import Path

import uvicorn
from prova_foto import CARTELLE, ricomponi
from prova_modello import testi_di

from bolle.app import crea_app
from bolle.archivio import Archivio
from bolle.pratica import componi

if __name__ == "__main__":
    pratiche, _, uscita = CARTELLE
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        archivio = Archivio(Path(d) / "foto.db")
        for c in sorted(pratiche.iterdir()):
            letti = ricomponi(uscita, c)
            dati = componi(letti, dict.fromkeys(letti, ""))
            archivio.aggiungi((c / "nome.txt").read_text("utf-8").strip(), "claude-haiku-5-5 (risposte registrate il 22/12/2026)",
                              dati, dati.pop("mail"), {t: f.pagine for t, f in testi_di(c).items()})
        uvicorn.run(crea_app(archivio, esempi=False), host="127.0.0.1", port=int((sys.argv[1:] or [8047])[0]), log_level="warning")
