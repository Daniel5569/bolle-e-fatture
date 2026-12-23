"""Pratiche e registro delle decisioni, in un file SQLite.

Il registro non si modifica e non si cancella, con una sola eccezione: quando si cancella una pratica intera se ne vanno
anche le sue righe, perche' contengono nomi, note e la mail. Al loro posto resta una riga in `cancellate`: numero, quando,
chi, perche'. Serve a dimostrare che la cancellazione e' stata fatta; non dice piu' di chi o di che cosa era la pratica.
"""
import calendar
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

SCHEMA = """
create table if not exists pratiche(id integer primary key, nome text not null, creata text not null,
  motore text not null, stato text not null, dati text not null, mail text not null);
create table if not exists registro(id integer primary key, pratica integer not null references pratiche(id),
  quando text not null, chi text not null, azione text not null, prima text not null, dopo text not null,
  nota text not null, mail text not null);
create table if not exists immagini(pratica integer not null references pratiche(id), tipo text not null,
  pagina integer not null, jpeg blob not null, primary key(pratica, tipo, pagina));
create table if not exists cancellate(pratica integer primary key, quando text not null, chi text not null, motivo text not null);
create trigger if not exists registro_fisso_u before update on registro begin select raise(abort,'registro fisso'); end;
drop trigger if exists registro_fisso_d;
create trigger if not exists registro_fisso_c before delete on registro
  when not exists(select 1 from cancellate where pratica=old.pratica) begin select raise(abort,'registro fisso'); end;
create trigger if not exists cancellate_fisse_u before update on cancellate begin select raise(abort,'registro fisso'); end;
create trigger if not exists cancellate_fisse_d before delete on cancellate begin select raise(abort,'registro fisso'); end;
"""
FILE_STATO = Path(__file__).resolve().parent.parent / "grafo.db"  # lo stato del flusso LangGraph (grafo.py)
STATI = {"approva": "approvata", "correggi": "corretta", "rifiuta": "rifiutata"}


def adesso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def mesi_scelti() -> int:
    """CANCELLA_DOPO_MESI: 0 o vuoto vuol dire spento. Un valore scritto male ferma il programma: non si finge spento."""
    v = os.environ.get("CANCELLA_DOPO_MESI", "").strip() or "0"
    if not (v.isascii() and v.isdigit()) or int(v) > 1200:
        raise ValueError("CANCELLA_DOPO_MESI deve essere un numero intero di mesi (0 = mai).")
    return int(v)


def mesi_prima(quando: datetime, mesi: int) -> datetime:
    anno, mese = divmod(quando.year * 12 + quando.month - 1 - mesi, 12)
    return quando.replace(year=anno, month=mese + 1, day=min(quando.day, calendar.monthrange(anno, mese + 1)[1]))


class Archivio:
    def __init__(self, file=None, stato_grafo=None):
        self.stato_grafo = Path(stato_grafo or os.environ.get("STATO_GRAFO") or FILE_STATO)
        self.file = str(file or os.environ.get("ARCHIVIO") or Path(__file__).parent.parent / "pratiche.db")
        with closing(self._apri()) as c:
            c.executescript(SCHEMA)

    def _apri(self):
        c = sqlite3.connect(self.file, timeout=10)
        c.row_factory = sqlite3.Row
        c.execute("pragma secure_delete=on")  # quello che si cancella viene sovrascritto, non solo sganciato
        return c

    def aggiungi(self, nome, motore, dati, mail, foto=None):
        """foto: {tipo: [pagine JPEG]}, per guardare l'originale accanto ai dati."""
        with closing(self._apri()) as c, c:
            # Il numero di una pratica cancellata non si riusa: nel registro indicherebbe due cose diverse.
            id_ = c.execute("insert into pratiche(id,nome,creata,motore,stato,dati,mail) values(1+max("
                            "coalesce((select max(id) from pratiche),0),coalesce((select max(pratica) from cancellate),0)),?,?,?,?,?,?)",
                             (nome, adesso(), motore, "in_attesa", json.dumps(dati, ensure_ascii=False), mail)).lastrowid
            c.executemany("insert into immagini values(?,?,?,?)",
                          [(id_, t, n, j) for t, pagine in (foto or {}).items() for n, j in enumerate(pagine)])
            return id_

    def immagine(self, id_, tipo, pagina):
        with closing(self._apri()) as c:
            r = c.execute("select jpeg from immagini where pratica=? and tipo=? and pagina=?",
                          (id_, tipo, pagina)).fetchone()
        return r and r["jpeg"]

    def elenco(self):
        with closing(self._apri()) as c:
            return [{"id": r["id"], "nome": r["nome"], "stato": r["stato"], "creata": r["creata"],
                     "esito": json.loads(r["dati"])["esito"]}
                    for r in c.execute("select * from pratiche order by id")]

    def pratica(self, id_):
        with closing(self._apri()) as c:
            r = c.execute("select * from pratiche where id=?", (id_,)).fetchone()
            if r is None:
                return None
            reg = [dict(x) for x in c.execute(
                "select quando,chi,azione,prima,dopo,nota,mail from registro where pratica=? order by id", (id_,))]
        return {"id": r["id"], "nome": r["nome"], "stato": r["stato"], "creata": r["creata"],
                "motore": r["motore"], "mail": r["mail"], **json.loads(r["dati"]), "registro": reg}

    def approvate(self):
        """Le pratiche che adesso sono approvate, intere."""
        with closing(self._apri()) as c:
            chiavi = [r["id"] for r in c.execute("select id from pratiche where stato='approvata' order by id")]
        # Riletta intera: se nel frattempo qualcuno l'ha rifiutata, non esce.
        return [p for p in map(self.pratica, chiavi) if p["stato"] == "approvata"]

    def decidi(self, id_, azione, chi, nota="", mail=None):
        """Cambia stato e scrive il registro nella stessa operazione."""
        with closing(self._apri()) as c, c:
            c.execute("begin immediate")
            r = c.execute("select stato,mail from pratiche where id=?", (id_,)).fetchone()
            if r is None:
                return False
            testo = r["mail"] if mail is None else mail
            c.execute("update pratiche set stato=?, mail=? where id=?", (STATI[azione], testo, id_))
            c.execute("insert into registro(pratica,quando,chi,azione,prima,dopo,nota,mail) values(?,?,?,?,?,?,?,?)",
                      (id_, adesso(), chi, azione, r["stato"], STATI[azione], nota, testo))
        return True

    def cancella(self, id_, chi, motivo="a mano"):
        """Toglie la pratica con documenti, dati letti, foto, mail e righe del registro. Falso se non c'e'.

        I fogli Excel gia' scaricati e le copie di sicurezza sono fuori dal programma: da li' non toglie niente.
        """
        with closing(self._apri()) as c:
            r = c.execute("select json_extract(dati,'$.filo') as filo from pratiche where id=?", (id_,)).fetchone()
        if r is None:
            return False
        if r["filo"]:  # prima questo: se non riesce, la pratica resta intera e si puo' riprovare
            self._cancella_stato(r["filo"])
        with closing(self._apri()) as c, c:
            c.execute("begin immediate")
            if not c.execute("select 1 from pratiche where id=?", (id_,)).fetchone():
                return False
            c.execute("insert into cancellate values(?,?,?,?)", (id_, adesso(), chi, motivo))
            c.execute("delete from immagini where pratica=?", (id_,))
            c.execute("delete from registro where pratica=?", (id_,))
            c.execute("delete from pratiche where id=?", (id_,))
        return True

    def _cancella_stato(self, filo):
        """Il flusso LangGraph tiene una sua copia dei documenti, passo per passo."""
        if not self.stato_grafo.exists():
            return
        with closing(sqlite3.connect(self.stato_grafo, timeout=10)) as c:
            c.execute("pragma secure_delete=on")
            with c:
                for tabella in ("checkpoints", "writes"):
                    c.execute(f"delete from {tabella} where thread_id=?", (filo,))
            # LangGraph lascia pezzi di testo nelle parti gia' liberate del file: si riscrive tutto, poi si svuota il -wal.
            c.execute("vacuum")
            c.execute("pragma wal_checkpoint(truncate)")

    def cancella_vecchie(self, mesi):
        """Conta da quando la pratica e' stata caricata, decisa o no."""
        limite = mesi_prima(datetime.now().astimezone(), mesi)
        with closing(self._apri()) as c:
            vecchie = [r["id"] for r in c.execute("select id,creata from pratiche order by id")
                       if datetime.fromisoformat(r["creata"]) < limite]
        return sum(self.cancella(i, "il programma", f"dopo {mesi} {'mese' if mesi == 1 else 'mesi'}") for i in vecchie)

    def cancellate(self):
        with closing(self._apri()) as c:
            return [dict(r) for r in c.execute("select pratica,quando,chi,motivo from cancellate order by pratica desc")]
