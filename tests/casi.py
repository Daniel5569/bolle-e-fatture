"""Pratiche inventate scritte riga per riga, lette da un modello finto che copia i campi."""
import json

from bolle.pratica import elabora

FORNITORE = "Ferramenta Esempio Srl"


def riga(codice, quantita, prezzo=None, importo=None, sconto=None, iva=None):
    return {"codice": codice, "descrizione": f"Articolo {codice}", "quantita": quantita, "prezzo_unitario": prezzo,
            "importo": importo, "sconto": sconto, "aliquota_iva": iva}


def doc(numero, righe, imponibile=None, aliquota=None, iva=None, totale=None, ordine=None, fattura=None):
    """(testo, campi): il testo contiene ogni valore accanto al suo articolo."""
    campi = {"fornitore": FORNITORE, "numero": numero, "data": "10/12/2026", "riferimento_ordine": ordine,
             "righe": righe, "imponibile": imponibile, "aliquota_iva": aliquota, "iva": iva, "totale": totale,
             "riferimento_fattura": fattura}
    testo = [FORNITORE, f"Documento {numero} del 10/12/2026"]
    testo += [f"Vostro ordine {ordine}"] if ordine else []
    testo += [f"A storno della fattura {fattura}"] if fattura else []
    for r in righe:
        parti = [r["codice"], r["descrizione"], r["quantita"], r["prezzo_unitario"],
                 r["sconto"] and f"sc. {r['sconto']}", r["aliquota_iva"] and f"IVA {r['aliquota_iva']}%", r["importo"]]
        testo.append("   ".join(p for p in parti if p))
    testo += [f"{nome} {v}" for nome, v in (("Imponibile", imponibile), ("Aliquota", aliquota and aliquota + "%"),
                                            ("Imposta", iva), ("Totale", totale)) if v]
    return "\n".join(testo), campi


class Finto:
    nome = "finto"

    def __init__(self, documenti):
        self.risposte = {t: json.dumps(campi) for t, (_, campi) in documenti.items()}

    def chiedi(self, istruzioni, testo, schema, tipo=None, immagini=()):
        return self.risposte[tipo]


def esito(**documenti):
    return elabora(Finto(documenti), {t: testo for t, (testo, _) in documenti.items()})


def gravi(r):
    return [(d["tipo"], d["livello"], d["euro"]) for d in r["differenze"]
            if d["livello"] != "nota" and d["tipo"] != "documento_mancante"]  # nei casi il DDT non serve
