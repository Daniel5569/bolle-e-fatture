"""Controlla che ogni valore scritto dal modello esista davvero nel documento.

Il modello non viene creduto sulla parola: se il valore non si ritrova nel
testo originale il campo diventa "da controllare" e non entra nei conti.
"""
import re
from typing import Optional

from .schema import CAMPI_RIGA, CAMPI_RIGA_IN_PIU, CAMPI_TESTATA, Documento


def _schema(valore: str) -> Optional[re.Pattern]:
    parti = valore.split()
    if not parti:
        return None
    corpo = r"\s+".join(re.escape(p) for p in parti)
    # Il valore non deve essere un pezzo di un numero o di un codice piu' lungo:
    # "10" non e' "100", "12,50" non e' "112,50".
    return re.compile(rf"(?<![\w])(?<!\d[.,/\-]){corpo}(?![\w])(?![.,]\d)", re.I)


def posizioni(valore: str, testo: str) -> list[int]:
    """Numeri di riga (da 1) in cui il valore compare."""
    s = _schema(valore)
    return [] if s is None else [testo.count("\n", 0, m.start()) + 1 for m in s.finditer(testo)]


def controlla(doc: Documento, testo: str) -> dict:
    """Ritorna {percorso: {valore, riga, stato}}.

    stato: ok | assente (il modello dice che non c'e') | non_trovato (il valore
    non e' nel testo) | fuori_riga (il valore c'e', ma lontano dal suo articolo).
    """
    esito = {}
    # Il riferimento alla fattura c'e' solo nelle note di credito.
    for campo in CAMPI_TESTATA + (("riferimento_fattura",) if doc.riferimento_fattura else ()):
        v = getattr(doc, campo)
        pos = posizioni(v, testo) if v else []
        esito[campo] = {"valore": v, "riga": pos[0] if pos else None,
                        "stato": "assente" if not v else "ok" if pos else "non_trovato"}
    # Gli importi di testata stanno in fondo: si indica l'ultima occorrenza.
    for campo in ("imponibile", "aliquota_iva", "iva", "totale"):
        v = getattr(doc, campo)
        if v and esito[campo]["stato"] == "ok":
            esito[campo]["riga"] = posizioni(v, testo)[-1]

    # Ogni articolo ha la sua riga ("ancora"): quella del codice, o della descrizione.
    # Se lo stesso codice compare due volte si prende la prima riga libera.
    ancore: list[Optional[int]] = []
    for r in doc.righe:
        pos = (posizioni(r.codice, testo) if r.codice else []) or (
            posizioni(r.descrizione, testo) if r.descrizione else [])
        ancore.append(next((p for p in pos if p not in ancore), pos[0] if pos else None))

    for i, r in enumerate(doc.righe):
        ancora = ancore[i]
        # I valori di un articolo stanno dalla sua riga a quella dell'articolo dopo, al massimo 2 sotto.
        dopo = min((a for a in ancore if a and ancora and a > ancora), default=10**9)
        for campo in CAMPI_RIGA + CAMPI_RIGA_IN_PIU:
            v = getattr(r, campo)
            pos = posizioni(v, testo) if v else []
            vicine = [p for p in pos if ancora and ancora <= p < min(dopo, ancora + 3)]
            stato = ("assente" if not v else "non_trovato" if not pos
                     else "ok" if vicine else "fuori_riga")
            if campo == "aliquota_iva" and stato == "fuori_riga" and v == doc.aliquota_iva:
                v, stato, pos = None, "assente", []  # il modello ha ripetuto l'aliquota di fondo pagina
            esito[f"righe.{i}.{campo}"] = {"valore": v, "stato": stato,
                                           "riga": vicine[0] if vicine else pos[0] if pos else None}
    return esito
