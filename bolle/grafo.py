"""Lo stesso flusso, scritto con LangGraph. Lo stato e' salvato su disco a ogni passo.

  leggi (uno per documento) -> controlla -> confronta -> archivia -> chiedi_persona -> registra

Lettura, controllo, confronto e mail sono le funzioni di sempre: qui c'e' solo l'ordine dei passi,
la pausa e la ripresa. Da riga di comando:

  python -m bolle.grafo avvia dati/pratiche/05-prezzo-cambiato
  python -m bolle.grafo stato ID
  python -m bolle.grafo riprendi ID                       (se il programma si era chiuso a meta')
  python -m bolle.grafo decidi ID approva --chi "Nome"    (oppure rifiuta)
"""
import argparse
import operator
import os
import sqlite3
import sys
import uuid
from contextlib import closing
from pathlib import Path
from typing import Annotated, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, Send, interrupt

from .archivio import FILE_STATO, Archivio
from .estrai import leggi, leggi_percorso
from .fatturapa import FatturaXml
from .foto import Foto
from .motori import ErroreMotore, crea_motore
from .pratica import componi
from .schema import TIPI

DECISIONI = ("approva", "rifiuta")


class Stato(TypedDict, total=False):
    nome: str
    testi: dict
    letti: Annotated[dict, operator.or_]  # ogni lettura aggiunge il suo documento
    da_controllare: list
    risultato: dict
    pratica: int
    decisione: dict
    stato: str


class ErroreFlusso(Exception):
    """Richiesta che non si puo' fare nello stato in cui si trova la pratica."""


def crea_grafo(motore, archivio, memoria):
    def dividi(s: Stato):
        return [Send("leggi", {"tipo": t, "testo": s["testi"][t]}) for t in TIPI if s["testi"].get(t, "").strip()]

    def nodo_leggi(s):
        return {"letti": {s["tipo"]: leggi(motore, s["tipo"], s["testo"])}}

    def nodo_controlla(s: Stato):
        """I valori che non si ritrovano nel testo: `confronta` li tiene fuori dai conti."""
        dubbi = [{"documento": t, "campo": campo, "valore": f["valore"], "motivo": f["stato"]}
                 for t in TIPI if t in s["letti"]
                 for campo, f in s["letti"][t]["fonte"].items() if f["stato"] in ("non_trovato", "fuori_riga")]
        return {"da_controllare": dubbi}

    def nodo_confronta(s: Stato):
        return {"risultato": componi({t: s["letti"][t] for t in TIPI if t in s["letti"]}, s["testi"])}

    def nodo_archivia(s: Stato, config):
        """Se il programma si chiude qui, alla ripresa il nodo riparte da capo: prima guarda se ha gia' scritto."""
        filo = config["configurable"]["thread_id"]
        with closing(archivio._apri()) as c:
            gia = c.execute("select id from pratiche where json_extract(dati,'$.filo')=?", (filo,)).fetchone()
        if gia:
            return {"pratica": gia["id"]}
        dati = {k: v for k, v in s["risultato"].items() if k != "mail"}
        return {"pratica": archivio.aggiungi(s["nome"], motore.nome, {**dati, "filo": filo}, s["risultato"]["mail"])}

    def nodo_chiedi(s: Stato):
        # Qui il grafo si ferma e il programma puo' chiudersi. Riparte con la decisione.
        r = s["risultato"]
        return {"decisione": interrupt({"pratica": s["pratica"], "esito": r["esito"], "mail": r["mail"],
                                        "differenze": [d["titolo"] for d in r["differenze"]],
                                        "da_controllare": s["da_controllare"]})}

    def nodo_registra(s: Stato):
        d = s["decisione"]
        # Se la pratica e' gia' decisa (per esempio dalla pagina web) non si scrive una seconda volta.
        if archivio.pratica(s["pratica"])["stato"] == "in_attesa":
            archivio.decidi(s["pratica"], d["azione"], d["chi"], d.get("nota", ""))
        return {"stato": archivio.pratica(s["pratica"])["stato"]}

    g = StateGraph(Stato)
    g.add_node("leggi", nodo_leggi)
    g.add_node("controlla", nodo_controlla)
    g.add_node("confronta", nodo_confronta)
    g.add_node("archivia", nodo_archivia)
    g.add_node("chiedi_persona", nodo_chiedi)
    g.add_node("registra", nodo_registra)
    g.add_conditional_edges(START, dividi, ["leggi"])
    for da, a in (("leggi", "controlla"), ("controlla", "confronta"), ("confronta", "archivia"),
                  ("archivia", "chiedi_persona"), ("chiedi_persona", "registra"), ("registra", END)):
        g.add_edge(da, a)
    return g.compile(checkpointer=memoria)


class Flusso:
    """Le quattro cose che si possono fare con una pratica."""

    def __init__(self, motore=None, archivio=None, file=None):
        self.conn = sqlite3.connect(str(file or os.environ.get("STATO_GRAFO") or FILE_STATO),
                                    check_same_thread=False, timeout=10)
        self.grafo = crea_grafo(motore or crea_motore(), archivio or Archivio(), SqliteSaver(self.conn))

    def chiudi(self):
        self.conn.close()

    def _filo(self, id_):
        return {"configurable": {"thread_id": id_}}

    def _vai(self, ingresso, id_):
        # "sync": il passo dopo parte solo quando quello prima e' sul disco.
        self.grafo.invoke(ingresso, self._filo(id_), durability="sync")
        return self.stato(id_)

    def avvia(self, nome, testi, id_=None):
        if any(isinstance(t, (Foto, FatturaXml)) for t in testi.values()):
            raise ErroreFlusso("Questo flusso legge solo testo: per foto, scansioni e fatture XML si usa la pagina del programma.")
        if not any(testi.get(t, "").strip() for t in TIPI):
            raise ErroreFlusso("Serve almeno un documento.")
        id_ = id_ or uuid.uuid4().hex[:12]
        if self.grafo.get_state(self._filo(id_)).values:
            raise ErroreFlusso(f"La pratica {id_} esiste gia'.")
        return self._vai({"nome": nome, "testi": testi, "letti": {}}, id_)

    def stato(self, id_):
        s = self.grafo.get_state(self._filo(id_))
        if not s.values:
            raise ErroreFlusso(f"La pratica {id_} non esiste.")
        domande = [i.value for t in s.tasks for i in t.interrupts]
        return {"id": id_, "fase": "attende_persona" if domande else "finita" if not s.next else "interrotta",
                "prossimo": sorted(set(s.next)), "domanda": domande[0] if domande else None,
                "stato": s.values.get("stato")}

    def riprendi(self, id_):
        """Dopo una chiusura o un errore: rifa' solo i passi che mancano."""
        s = self.stato(id_)
        return self._vai(None, id_) if s["fase"] == "interrotta" else s

    def decidi(self, id_, azione, chi, nota=""):
        if azione not in DECISIONI:
            raise ErroreFlusso(f"Decisione non valida: {azione}. Valori: {', '.join(DECISIONI)}.")
        if len(chi.strip()) < 2:
            raise ErroreFlusso("Serve il nome di chi decide.")
        s = self.stato(id_)
        if s["fase"] != "attende_persona":
            raise ErroreFlusso(f"La pratica {id_} non aspetta una decisione ({s['fase']}).")
        return self._vai(Command(resume={"azione": azione, "chi": chi.strip(), "nota": nota}), id_)


def main(argomenti=None):
    a = argparse.ArgumentParser(prog="python -m bolle.grafo")
    c = a.add_subparsers(dest="cosa", required=True)
    p = c.add_parser("avvia")
    p.add_argument("cartella", type=Path)
    p.add_argument("--id")
    for nome in ("stato", "riprendi"):
        c.add_parser(nome).add_argument("id")
    p = c.add_parser("decidi")
    p.add_argument("id")
    p.add_argument("azione", choices=DECISIONI)
    p.add_argument("--chi", required=True)
    p.add_argument("--nota", default="")
    o = a.parse_args(argomenti)
    f = None
    try:
        f = Flusso()
        if o.cosa == "avvia":
            testi = {x.name.split(".")[0]: leggi_percorso(x) for x in sorted(o.cartella.iterdir())
                     if x.name.split(".")[0] in TIPI}
            s = f.avvia(o.cartella.name, testi, o.id)
        elif o.cosa == "decidi":
            s = f.decidi(o.id, o.azione, o.chi, o.nota)
        else:
            s = getattr(f, o.cosa)(o.id)
    except (ErroreFlusso, ErroreMotore, OSError, ValueError) as e:
        print(f"Errore: {e}", file=sys.stderr)
        return 1
    finally:
        if f:
            f.chiudi()
    print(f"Pratica {s['id']}: {s['fase']}" + (f" ({s['stato']})" if s["stato"] else ""))
    if s["domanda"]:
        print(f"Esito del confronto: {s['domanda']['esito']}")
        for d in s["domanda"]["differenze"]:
            print(f"  - {d}")
        print(f"Per decidere: python -m bolle.grafo decidi {s['id']} approva --chi \"Nome\"")
    return 0


if __name__ == "__main__":
    sys.exit(main())
