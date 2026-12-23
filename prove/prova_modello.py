"""Prova con un modello vero sulle 12 pratiche.

  python prove/prova_modello.py leggi giro-2 01 02 03   legge quelle pratiche e salva le risposte grezze
  python prove/prova_modello.py misura giro-2           confronta con le soluzioni e scrive i numeri

Giri: giro-1, giro-2 e giro-3 usano dati/pratiche; "nuove" e "nuove-2" usano dati/pratiche-nuove;
"email" usa dati/pratiche-email. giro-3 e nuove-2 rileggono pratiche gia' viste dopo la correzione
sugli ordini via e-mail: dicono solo se qualcosa si e' rotto. Le misure dei giri vecchi non vanno rifatte
col programma nuovo: restano quelle uscite allora.
Il giro 1 e' stato fatto senza MIA_AZIENDA: le istruzioni di allora sono nel commit di quel giro.
"""
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from decimal import Decimal
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE))

from bolle.estrai import interpreta, leggi, leggi_percorso  # noqa: E402
from bolle.motori import ErroreMotore, crea_motore, impronta  # noqa: E402
from bolle.numeri import data, in_parole, numero  # noqa: E402
from bolle.pratica import componi  # noqa: E402
from bolle.schema import TIPI, Documento  # noqa: E402

MIA_AZIENDA = "Officine Bellandi Srl"  # chi compra, in tutte le pratiche inventate
CAMPI_NUMERO = {"quantita", "prezzo_unitario", "importo", "imponibile", "aliquota_iva", "iva", "totale"}


def testi_di(cartella):
    return {p.stem: leggi_percorso(p) for p in sorted(cartella.iterdir()) if p.stem in TIPI}


def cartelle(giro):
    """(dove salvare, dove sono le pratiche, dove sono le soluzioni)"""
    coda = "-" + giro.split("-")[0] if giro.startswith(("nuove", "email")) else ""
    return (RADICE / "prove" / "risultati" / giro, RADICE / "dati" / f"pratiche{coda}",
            RADICE / "dati" / f"soluzioni{coda}")


def leggi_pratiche(giro, prefissi):
    USCITA, PRATICHE, _ = cartelle(giro)
    motore = crea_motore("claude")
    (USCITA / "grezzi").mkdir(parents=True, exist_ok=True)
    lavori = [(c.name, t, testo) for c in sorted(PRATICHE.iterdir()) if c.name[:2] in prefissi
              for t, testo in testi_di(c).items()]

    def uno(lavoro):
        nome, tipo, testo = lavoro
        m = crea_motore("claude")
        inizio = time.perf_counter()
        r = {"pratica": nome, "tipo": tipo, "impronta": impronta(tipo, testo), "modello": m.nome,
             "quando": datetime.now().astimezone().isoformat(timespec="seconds")}
        try:
            letto = leggi(m, tipo, testo, MIA_AZIENDA)
            r.update(risposta=letto["grezzo"], tentativi=letto["tentativi"], errore=None)
        except ErroreMotore as e:
            r.update(risposta=None, tentativi=None, errore=str(e))
        r.update(secondi=round(time.perf_counter() - inizio, 2), dettagli=m.ultimo)
        (USCITA / "grezzi" / f"{nome}--{tipo}.json").write_text(
            json.dumps(r, ensure_ascii=False, indent=1) + "\n", "utf-8", newline="\n")
        return f"{nome} {tipo}: {r['secondi']} s, tentativi {r['tentativi']}, errore {r['errore']}"

    print(motore.nome)
    with ThreadPoolExecutor(3) as p:
        for riga in p.map(uno, lavori):
            print(riga)


def uguale(campo, letto, atteso):
    if atteso is None or letto is None:
        return atteso is None and not letto
    if letto.strip().lower() == atteso.strip().lower():
        return True  # copiato esatto, anche se e' scritto a parole
    if campo in CAMPI_NUMERO:
        # Cifre con cifre, parole con parole ("quattro" e "quattro euro"): se il modello converte, e' sbagliato.
        return any(f(letto) is not None and f(letto) == f(atteso) for f in (numero, in_parole))
    if campo == "data":
        return data(letto) is not None and data(letto) == data(atteso)
    pulito = [re.sub(r"\s+", " ", t).strip().lower() for t in (letto, atteso)]
    return pulito[0] == pulito[1]


def calcola(GREZZI, PRATICHE, SOLUZIONI):
    """Dalle risposte salvate ai numeri. Ritorna (numeri, risposte registrate). Un documento non letto conta come sbagliato."""
    mancanti = non_letti = passati = 0
    tot = giusti = vuoti_inventati = scritti = non_nel_testo = fuori_riga = 0
    sbagliati, casi, secondi, registrate, modelli = [], [], [], {}, set()
    trovati = attesi = falsi = importi_ok = 0
    for cartella in sorted(PRATICHE.iterdir()):
        testi = testi_di(cartella)
        soluzione = json.loads((SOLUZIONI / f"{cartella.name}.json").read_text("utf-8"))
        letti = {}
        for tipo, testo in testi.items():
            f = GREZZI / f"{cartella.name}--{tipo}.json"
            if f.exists():
                g = json.loads(f.read_text("utf-8"))
                assert g["impronta"] == impronta(tipo, testo), f"{f.name}: il documento e' cambiato dopo la prova"
            else:
                mancanti += 1
                g = {"risposta": None, "dettagli": {}}
            if g["risposta"]:
                secondi.append(g["secondi"])
            non_letti += not g["risposta"]
            modelli |= set(g["dettagli"].get("modelli", []))
            sol = soluzione["documenti"][tipo]
            if g["risposta"]:
                doc = Documento.model_validate_json(re.search(r"\{.*\}", g["risposta"], re.S)[0])
                letti[tipo] = {"tipo": tipo, **interpreta(tipo, doc, testo)}
                d, fonte = letti[tipo]["dati"], letti[tipo]["fonte"]
                registrate[g["impronta"]] = g["risposta"]
            else:
                d, fonte = {"righe": []}, {}
            coppie = [(c, d.get(c), v) for c, v in sol.items() if c != "righe"]
            for i in range(max(len(sol["righe"]), len(d["righe"]))):
                a = sol["righe"][i] if i < len(sol["righe"]) else {}
                b = d["righe"][i] if i < len(d["righe"]) else {}
                coppie += [(f"righe.{i}.{c}", b.get(c), a.get(c)) for c in
                           ("codice", "quantita", "prezzo_unitario", "importo")]
            for percorso, letto, atteso in coppie:
                tot += 1
                if letti.get(tipo) and uguale(percorso.split(".")[-1], letto, atteso):
                    giusti += 1
                else:
                    vuoti_inventati += bool(letto and atteso is None)
                    stato = fonte.get(percorso, {}).get("stato", "assente")
                    passati += bool(letto) and stato == "ok"  # sbagliato, ma scritto nel documento: il controllo non lo ferma
                    sbagliati.append({"pratica": cartella.name, "documento": tipo, "campo": percorso,
                                      "letto": letto, "atteso": atteso, "stato": stato})
            for x in fonte.values():
                scritti += bool(x["valore"])
                non_nel_testo += x["stato"] == "non_trovato"
                fuori_riga += x["stato"] == "fuori_riga"
        esito = componi(letti, testi)
        # Una nota informa, non accusa: non conta ne' come errore trovato ne' come falso allarme.
        segnalati = [x for x in esito["differenze"] if x["livello"] != "nota"]
        resto = list(segnalati)
        for a in soluzione["errori"]:
            attesi += 1
            x = next((x for x in resto if x["tipo"] == a["tipo"]
                      and (a["documento"] is None or a["documento"] in x["titolo"].lower()
                           or any(f["documento"] == a["documento"] for f in x["fonti"]))), None)
            if x:
                resto.remove(x)
                trovati += 1
                importi_ok += (x["euro"] is None) == (a["euro"] is None) and (
                    a["euro"] is None or Decimal(x["euro"]) == Decimal(a["euro"]))
        falsi += len(resto)
        casi.append({"pratica": cartella.name, "attesi": soluzione["errori"],
                     "segnalati": [{k: x[k] for k in ("tipo", "titolo", "euro", "livello")} for x in segnalati],
                     "falsi_allarmi": [x["titolo"] for x in resto]})
    n = {"data": datetime.now().astimezone().isoformat(timespec="seconds"), "modelli": sorted(modelli),
         "documenti": len(secondi) + non_letti, "documenti_non_letti": non_letti, "documenti_mancanti": mancanti,
         "campi_giusti": giusti, "campi_totali": tot,
         "errori_trovati": trovati, "errori_attesi": attesi, "importi_errore_giusti": importi_ok,
         "falsi_allarmi": falsi, "valori_scritti_dal_modello": scritti,
         "valori_non_presenti_nel_testo": non_nel_testo, "valori_lontani_dal_loro_articolo": fuori_riga,
         "campi_vuoti_riempiti_dal_modello": vuoti_inventati,
         "campi_sbagliati_passati_per_buoni": passati,
         "secondi_medi_per_documento": round(sum(secondi) / len(secondi), 1) if secondi else None,
         "secondi_max_per_documento": max(secondi, default=None), "campi_sbagliati": sbagliati, "casi": casi}
    return n, registrate


def misura(giro):
    USCITA, PRATICHE, SOLUZIONI = cartelle(giro)
    n, registrate = calcola(USCITA / "grezzi", PRATICHE, SOLUZIONI)
    assert not n["documenti_mancanti"], "la prova non e' completa"
    modelli, casi = n["modelli"], n["casi"]
    (USCITA / "misure.json").write_text(json.dumps(n, ensure_ascii=False, indent=1) + "\n", "utf-8", newline="\n")
    (USCITA / "risposte-registrate.json").write_text(json.dumps(
        {"modello": ", ".join(sorted(modelli)), "risposte": registrate}, ensure_ascii=False, indent=1) + "\n",
        "utf-8", newline="\n")
    print(json.dumps({k: v for k, v in n.items() if k != "casi"}, ensure_ascii=False, indent=1))
    for c in casi:
        print(c["pratica"], "| attesi", [a["tipo"] for a in c["attesi"]], "| segnalati",
              [(s["tipo"], s["euro"]) for s in c["segnalati"]], "| falsi", c["falsi_allarmi"])


if __name__ == "__main__":
    if sys.argv[1:2] == ["leggi"] and len(sys.argv) > 3:
        leggi_pratiche(sys.argv[2], sys.argv[3:])
    elif sys.argv[1:2] == ["misura"] and len(sys.argv) == 3:
        misura(sys.argv[2])
    else:
        sys.exit(__doc__)
