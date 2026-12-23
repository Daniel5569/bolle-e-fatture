"""Misura le 8 pratiche con fattura elettronica: python prove/prova_xml.py

Ordine e DDT: risposte vere del modello gia' registrate. Fattura: letta dal codice. Nessun modello viene chiamato.
"""
import json
import sys
from decimal import Decimal
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE))

from bolle.estrai import leggi_percorso  # noqa: E402
from bolle.motori import crea_motore  # noqa: E402
from bolle.numeri import numero  # noqa: E402
from bolle.pratica import elabora  # noqa: E402
from bolle.schema import TIPI  # noqa: E402

PRATICHE = sorted((RADICE / "dati" / "pratiche-xml").iterdir())


def testi_di(cartella):
    return {p.name.split(".")[0]: leggi_percorso(p) for p in sorted(cartella.iterdir()) if p.name.split(".")[0] in TIPI}


def misura(cartella):
    """(campi giusti, campi totali, campi sbagliati, segnalazioni mancate, segnalazioni di troppo)"""
    sol = json.loads((RADICE / "dati" / "soluzioni-xml" / f"{cartella.name}.json").read_text("utf-8"))
    r = elabora(crea_motore("esempi"), testi_di(cartella))
    f = r["documenti"]["fattura"]
    letto = {**{k: v for k, v in f["dati"].items() if k != "righe"}, "partita_iva": f["xml"]["partita_iva"],
             "ddt": [d["numero"] for d in f["xml"]["ddt"]]}
    atteso = {k: v for k, v in sol["fattura"].items() if k != "righe"}
    coppie = [(k, letto[k], v) for k, v in atteso.items()]
    righe = [{**a, **{k: b[k] for k in ("unita", "sconti", "aliquota_iva")}} for a, b in zip(f["dati"]["righe"], f["xml"]["righe"])]
    for i in range(max(len(righe), len(sol["fattura"]["righe"]))):
        a = righe[i] if i < len(righe) else {}
        b = sol["fattura"]["righe"][i] if i < len(sol["fattura"]["righe"]) else {}
        coppie += [(f"righe.{i}.{k}", a.get(k), b.get(k)) for k in {**a, **b}]
    cifre = {"quantita", "prezzo_unitario", "importo", "imponibile", "aliquota_iva", "iva", "totale"}
    uguali = [a == b or (k.split(".")[-1] in cifre and None not in (a, b) and numero(a) == numero(b)) for k, a, b in coppie]
    trovate = [(d["tipo"], d["livello"], d["euro"]) for d in r["differenze"] if d["livello"] != "nota"]
    attese = [(s["tipo"], s["livello"], s["euro"] and str(Decimal(s["euro"]))) for s in sol["segnalazioni"]]
    mancate = [a for a in attese if a not in trovate]
    return sum(uguali), len(coppie), [c for c, u in zip(coppie, uguali) if not u], mancate, [t for t in trovate if t not in attese]


if __name__ == "__main__":
    giusti = tot = 0
    for c in PRATICHE:
        g, t, sbagliati, mancate, troppe = misura(c)
        giusti, tot = giusti + g, tot + t
        print(f"{c.name}: campi {g} su {t} {sbagliati or ''} | non trovate {mancate} | di troppo {troppe}")
    print(f"Campi giusti: {giusti} su {tot}")
