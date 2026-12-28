"""Il giro completo: leggi, controlla, confronta, prepara la mail."""
from concurrent.futures import ThreadPoolExecutor

from .confronta import Lettura, confronta, esito
from .estrai import leggi
from .fatturapa import FatturaXml, controlli, scegli_codici
from .foto import Foto
from .posta import prepara
from .schema import TIPI


def elabora(motore, testi: dict) -> dict:
    """testi: {tipo: testo, Foto o FatturaXml}. Ritorna i dati della pratica e il testo della mail."""
    presenti = [t for t in TIPI if isinstance(testi.get(t), (Foto, FatturaXml)) or testi.get(t, "").strip()]
    with ThreadPoolExecutor(3) as gruppo:  # i tre documenti si leggono insieme
        letti = dict(zip(presenti, gruppo.map(lambda t: leggi(motore, t, testi[t]), presenti)))
    return componi(letti, testi)


def componi(letti: dict, testi: dict) -> dict:
    # Di una foto si mostra la trascrizione: le righe citate sono quelle.
    testi = {t: l.get("trascrizione") or (testi[t].testo if isinstance(testi[t], FatturaXml) else testi[t])
             for t, l in letti.items()}
    elettronici = [t for t in ("fattura", "nota") if letti.get(t, {}).get("xml")]
    for t in elettronici:
        scegli_codici(letti, t)
    letture = {t: Lettura(l, testi[t]) for t, l in letti.items()}
    differenze = confronta(letture) + [d for t in elettronici for d in controlli(letture, letti[t], t)]
    return {"documenti": {t: {"testo": testi[t], "dati": l["dati"], "fonte": l["fonte"],
                               "foto": l.get("pagine", 0),
                               **({"xml": {k: v for k, v in l["xml"].items() if k != "avvisi"}} if l.get("xml") else {})}
                          for t, l in letti.items()},
            "differenze": differenze, "esito": esito(differenze), "mail": prepara(letture, differenze)}
