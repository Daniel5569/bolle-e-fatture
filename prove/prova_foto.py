"""Prova con un modello vero sulle pratiche fotografate.

  python prove/prova_foto.py leggi  [pratiche soluzioni uscita]
  python prove/prova_foto.py misura [pratiche soluzioni uscita]

Senza cartelle: dati/pratiche-foto, dati/soluzioni-foto, prove/risultati/foto.
misure-prima-e-unica.json e' la prova; misure-dopo-le-correzioni.json riusa le stesse risposte con il confronto
corretto dopo: dice solo che la correzione funziona li', non vale come prova.

Oltre ai campi giusti conta le due cose che dicono quanto vale il controllo sulle foto:
  passati   campi letti male che le due letture NON hanno fermato
  fermati   campi letti male, o non letti, finiti fra i "da controllare"
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from prova_modello import MIA_AZIENDA, RADICE, testi_di, uguale

from bolle.estrai import _solo_json, interpreta, leggi
from bolle.foto import solo_stampato
from bolle.motori import ErroreMotore, crea_motore
from bolle.pratica import componi
from bolle.schema import CAMPI_RIGA, Documento

CARTELLE = (RADICE / "dati" / "pratiche-foto", RADICE / "dati" / "soluzioni-foto", RADICE / "prove" / "risultati" / "foto")


def leggi_tutte(pratiche, uscita):
    lavori = [(c.name, t, f) for c in sorted(pratiche.iterdir()) for t, f in testi_di(c).items()]
    (uscita / "grezzi").mkdir(parents=True, exist_ok=True)

    def uno(lavoro):
        nome, tipo, foto = lavoro
        dove = uscita / "grezzi" / f"{nome}--{tipo}.json"
        if dove.exists():
            return f"{dove.name}: gia' letto, non si rilegge"
        m, inizio = crea_motore("claude"), time.perf_counter()
        r = {"pratica": nome, "tipo": tipo, "modello": m.nome,
             "quando": datetime.now().astimezone().isoformat(timespec="seconds")}
        try:
            letto = leggi(m, tipo, foto, MIA_AZIENDA)
            r.update({k: letto[k] for k in ("grezzo", "trascrizione", "tentativi")}, errore=None)
        except ErroreMotore as e:
            r.update(grezzo=None, trascrizione=None, tentativi=None, errore=str(e))
        r.update(secondi=round(time.perf_counter() - inizio, 2), modelli=m.ultimo.get("modelli"))
        dove.write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n", "utf-8", newline="\n")
        return f"{nome} {tipo}: {r['secondi']} s, errore {r['errore']}"

    with ThreadPoolExecutor(4) as p:  # 4 documenti, 8 richieste insieme
        for riga in p.map(uno, lavori):
            print(riga, flush=True)


def ricomponi(uscita, cartella):
    """Dalle risposte salvate alla pratica letta. Nessun modello."""
    letti = {}
    for tipo, foto in testi_di(cartella).items():
        g = json.loads((uscita / "grezzi" / f"{cartella.name}--{tipo}.json").read_text("utf-8"))
        if g["grezzo"]:
            doc = Documento.model_validate_json(_solo_json(g["grezzo"]))
            letti[tipo] = {"tipo": tipo, **interpreta(tipo, doc, solo_stampato(g["trascrizione"])),
                           "trascrizione": g["trascrizione"], "pagine": len(foto.pagine), "secondi": g["secondi"]}
    return letti


def misura(pratiche, soluzioni, uscita):
    n = dict.fromkeys(("documenti", "documenti_non_letti", "campi_totali", "campi_giusti", "sbagliati_fermati",
                       "sbagliati_passati", "giusti_messi_da_controllare", "errori_attesi", "errori_trovati",
                       "importi_errore_giusti", "falsi_allarmi"), 0)
    sbagliati, casi, secondi = [], [], []
    for cartella in sorted(pratiche.iterdir()):
        sol = json.loads((soluzioni / f"{cartella.name}.json").read_text("utf-8"))
        letti = ricomponi(uscita, cartella)
        for tipo, atteso in sol["documenti"].items():
            n["documenti"] += 1
            letto = letti.get(tipo)
            n["documenti_non_letti"] += letto is None
            d, fonte = (letto["dati"], letto["fonte"]) if letto else ({"righe": []}, {})
            if letto:
                secondi.append(letto["secondi"])
            coppie = [(c, d.get(c), v) for c, v in atteso.items() if c != "righe"]
            for i in range(max(len(atteso["righe"]), len(d["righe"]))):
                a = atteso["righe"][i] if i < len(atteso["righe"]) else {}
                b = d["righe"][i] if i < len(d["righe"]) else {}
                coppie += [(f"righe.{i}.{c}", b.get(c), a.get(c)) for c in CAMPI_RIGA if c != "descrizione"]
            for percorso, l, a in coppie:
                n["campi_totali"] += 1
                stato = fonte.get(percorso, {}).get("stato", "assente")
                if letto and uguale(percorso.split(".")[-1], l, a):
                    n["campi_giusti"] += 1
                    n["giusti_messi_da_controllare"] += bool(l) and stato != "ok"
                    if l and stato != "ok":
                        sbagliati.append([cartella.name, tipo, percorso, l, a, "giusto, ma " + stato])
                else:
                    n["sbagliati_passati" if l and stato == "ok" else "sbagliati_fermati"] += 1
                    sbagliati.append([cartella.name, tipo, percorso, l, a, "PASSATO" if l and stato == "ok" else stato])
        segnalati = [x for x in componi(letti, dict.fromkeys(letti, ""))["differenze"] if x["livello"] != "nota"]
        resto = list(segnalati)
        for a in sol["errori"]:
            n["errori_attesi"] += 1
            x = next((x for x in resto if x["tipo"] == a["tipo"]
                      and any(f["documento"] == a["documento"] for f in x["fonti"])), None)
            if x:
                resto.remove(x)
                n["errori_trovati"] += 1
                n["importi_errore_giusti"] += (x["euro"] is None) == (a["euro"] is None) and (
                    a["euro"] is None or Decimal(x["euro"]) == Decimal(a["euro"]))
        n["falsi_allarmi"] += len(resto)
        casi.append({"pratica": cartella.name, "attesi": sol["errori"],
                     "segnalati": [[x["tipo"], x["titolo"], x["euro"], x["spiegazione"]] for x in segnalati],
                     "falsi_allarmi": [x["titolo"] for x in resto]})
    n["secondi_medi_per_documento"] = round(sum(secondi) / len(secondi), 1)
    n["misurato"] = datetime.now().astimezone().isoformat(timespec="seconds")
    (uscita / "misure-dopo-le-correzioni.json").write_text(json.dumps(
        {**n, "campi_da_guardare": sbagliati, "casi": casi}, ensure_ascii=False, indent=1) + "\n", "utf-8", newline="\n")
    print(json.dumps(n, indent=1))
    for s in sbagliati:
        print(s)
    for c in casi:
        print(c["pratica"], [a["tipo"] for a in c["attesi"]], [(s[1], s[2]) for s in c["segnalati"]], "FALSI", c["falsi_allarmi"])


if __name__ == "__main__":
    dove = [Path(a) for a in sys.argv[2:5]] or CARTELLE
    if len(dove) != 3 or sys.argv[1:2] not in (["leggi"], ["misura"]):
        sys.exit(__doc__)
    leggi_tutte(dove[0], dove[2]) if sys.argv[1] == "leggi" else misura(*dove)
