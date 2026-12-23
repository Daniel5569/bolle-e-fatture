"""Prepara la mail al fornitore. Testo composto dal codice: ogni cifra viene dal confronto.

Qui non c'e' nessuna funzione che invia: e' voluto.
"""
from decimal import Decimal

from .numeri import euro


def prepara(letture: dict, differenze: list[dict]) -> str:
    da_scrivere = [d for d in differenze if d["livello"] == "errore"
                   or d["tipo"] == "campo_mancante"]
    if not da_scrivere:
        return ""
    f = letture.get("fattura")
    o = letture.get("ordine")
    numero = (f and f.val("numero")) or "(numero da completare)"
    del_giorno = f" del {f.val('data')}" if f and f.val("data") else ""
    ordine = f", riferita al nostro ordine {o.val('numero')}" if o and o.val("numero") else ""
    righe = []
    for i, d in enumerate(da_scrivere, 1):
        quanto = ""
        if d["euro"] is not None and Decimal(d["euro"]) != 0:
            quanto = f" Differenza: {euro(Decimal(d['euro']))}."
        testo = d["spiegazione"].replace(" Non è stato inventato nessun valore.", "")
        righe.append(f"{i}. {d['titolo']}. {testo}{quanto}")
    return (f"Oggetto: Fattura {numero}{del_giorno}: verifica\n\n"
            f"Buongiorno,\n\ncontrollando la vostra fattura {numero}{del_giorno}{ordine}, "
            f"abbiamo trovato quanto segue:\n\n" + "\n".join(righe) +
            "\n\nPotete verificare e farci sapere, o inviarci il documento corretto?\n\n"
            "Grazie, cordiali saluti")
