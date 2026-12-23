"""Prova con un modello vero sulle pagine del catalogo inventato.

  python prove/prova_catalogo.py leggi  [foto soluzione uscita]
  python prove/prova_catalogo.py misura [foto soluzione uscita]   misura e scrive foglio Excel e pagina web

misure-prima-e-unica.json e' la prova. misure-dopo-le-correzioni.json riusa le stesse risposte del modello con il
confronto corretto dopo averle viste: dice solo che la correzione funziona li', non vale come prova.

Senza argomenti: dati/catalogo, dati/soluzioni-catalogo.json, prove/risultati/catalogo.
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE))

from bolle.catalogo import CAMPI, _uniforme, componi, leggi_pagina, scrivi  # noqa: E402
from bolle.estrai import leggi_percorso  # noqa: E402
from bolle.motori import ErroreMotore, crea_motore  # noqa: E402

DOVE = (RADICE / "dati" / "catalogo", RADICE / "dati" / "soluzioni-catalogo.json", RADICE / "prove" / "risultati" / "catalogo")
NOTA = "Esempio con un catalogo inventato: marca, modelli, codici, misure e anni non esistono. Le foto sono costruite al computer."


def leggi_tutte(foto, uscita):
    (uscita / "grezzi").mkdir(parents=True, exist_ok=True)

    def uno(f):
        dove = uscita / "grezzi" / f"{f.stem}.json"
        if dove.exists():
            return f"{f.name}: gia' letta, non si rilegge"
        m, inizio = crea_motore("claude"), time.perf_counter()
        r = {"foto": f.name, "modello": m.nome, "quando": datetime.now().astimezone().isoformat(timespec="seconds")}
        try:
            r.update(leggi_pagina(m, leggi_percorso(f)), errore=None)
        except ErroreMotore as e:
            r.update(errore=str(e))
        r.update(secondi=round(time.perf_counter() - inizio, 2), modelli=m.ultimo.get("modelli"))
        dove.write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n", "utf-8", newline="\n")
        return f"{f.name}: {r['secondi']} s, errore {r['errore']}"

    with ThreadPoolExecutor(4) as p:
        for riga in p.map(uno, sorted(foto.iterdir())):
            print(riga, flush=True)


def misura(foto, soluzione, uscita):
    grezzi = {g["foto"]: g for g in (json.loads(f.read_text("utf-8")) for f in sorted((uscita / "grezzi").iterdir()))}
    pagine = componi({f: g for f, g in grezzi.items() if not g["errore"]})
    lette = {p["foto"]: p for p in pagine}
    n = dict.fromkeys(("pagine", "pagine_non_lette", "articoli", "articoli_letti", "dati_stampati", "giusti",
                       "giusti_messi_da_controllare", "sbagliati_fermati", "sbagliati_passati",
                       "coperti_o_assenti", "coperti_o_assenti_lasciati_vuoti", "coperti_o_assenti_riempiti_e_passati",
                       "dati_da_controllare", "numeri_di_pagina_giusti", "codici_segnalati_come_saltati"), 0)
    note = []
    for s in json.loads(soluzione.read_text("utf-8")):
        n["pagine"] += 1
        n["articoli"] += len(s["articoli"])
        p = lette.get(s["foto"])
        n["pagine_non_lette"] += p is None
        p = p or {"articoli": [], "saltati": [], "pagina": {"valore": None}}
        n["articoli_letti"] += len(p["articoli"])
        n["numeri_di_pagina_giusti"] += p["pagina"]["valore"] == s["pagina"]
        n["codici_segnalati_come_saltati"] += len(p["saltati"])
        # Si abbina per codice; chi resta (codice letto male) si abbina nell'ordine della pagina.
        liberi, abbinati = list(p["articoli"]), {}
        for i, a in enumerate(s["articoli"]):
            abbinati[i] = next((x for x in liberi if _uniforme(x["codice"]["valore"] or "") == _uniforme(a["codice"])), None)
            if abbinati[i]:
                liberi.remove(abbinati[i])
        for i, a in enumerate(s["articoli"]):
            letto = abbinati[i] or (liberi.pop(0) if liberi else {})
            for c in CAMPI:
                x = letto.get(c, {"valore": None, "stato": "da controllare"})
                v, ok = x["valore"], x["stato"] == "ok"
                n["dati_da_controllare"] += not ok
                if a[c] is None:
                    n["coperti_o_assenti"] += 1
                    n["coperti_o_assenti_lasciati_vuoti"] += not v
                    n["coperti_o_assenti_riempiti_e_passati"] += bool(v) and ok
                    if v:
                        note.append([s["pagina"], a["codice"], c, v, None, "PASSATO" if ok else "fermato"])
                    continue
                n["dati_stampati"] += 1
                giusto = bool(v) and _uniforme(v) == _uniforme(a[c])
                n["giusti"] += giusto
                n["giusti_messi_da_controllare"] += giusto and not ok
                n["sbagliati_passati"] += not giusto and ok
                n["sbagliati_fermati"] += not giusto and not ok
                if not (giusto and ok):
                    note.append([s["pagina"], a["codice"], c, v, a[c], "giusto, da controllare" if giusto else
                                 "PASSATO" if ok else "fermato"])
    n["secondi_medi_per_pagina"] = round(sum(g["secondi"] for g in grezzi.values()) / len(grezzi), 1)
    (uscita / "misure-dopo-le-correzioni.json").write_text(json.dumps({**n, "misurato": datetime.now().astimezone().isoformat(
        timespec="seconds"), "da_guardare": note}, ensure_ascii=False, indent=1) + "\n", "utf-8", newline="\n")
    print(json.dumps(n, indent=1))
    for r in note:
        print(r)
    scrivi(pagine, foto, uscita / "uscita", NOTA)


if __name__ == "__main__":
    dove = [Path(a) for a in sys.argv[2:5]] or DOVE
    if len(dove) != 3 or sys.argv[1:2] not in (["leggi"], ["misura"]):
        sys.exit(__doc__)
    leggi_tutte(dove[0], dove[2]) if sys.argv[1] == "leggi" else misura(*dove)
