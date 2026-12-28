"""Numeri e date scritti all'italiana."""
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Optional

MESI = {m: i for i, m in enumerate(
    "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split(), 1)}


def numero(testo: Optional[str]) -> Optional[Decimal]:
    """'€ 1.250,00' -> 1250.00, '22%' -> 22, 'n. 10 pz' -> 10. None se non e' un numero solo."""
    if testo is None:
        return None
    trovati = re.findall(r"-?\d[\d.,]*", testo)
    if len(trovati) != 1:
        return None
    n = trovati[0].rstrip(".,")
    if "," in n:
        n = n.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", n):
        n = n.replace(".", "")
    try:
        return Decimal(n)
    except InvalidOperation:
        return None


_UNITA = {p: i for i, p in enumerate(
    "zero uno due tre quattro cinque sei sette otto nove dieci undici dodici tredici quattordici quindici "
    "sedici diciassette diciotto diciannove".split())}
_DECINE = {p: i * 10 for i, p in enumerate(
    "venti trenta quaranta cinquanta sessanta settanta ottanta novanta".split(), 2)}


def _sotto_cento(p: str) -> Optional[int]:
    if p in _UNITA:
        return _UNITA[p]
    for nome, v in _DECINE.items():
        if p == nome:
            return v
        for u in range(1, 10):
            unita = next(k for k, x in _UNITA.items() if x == u)
            # ventuno e ventotto perdono la vocale, gli altri no
            if p == (nome[:-1] if u in (1, 8) else nome) + unita:
                return v + u
    return None


def _sotto_mille(p: str) -> Optional[int]:
    prima, cento, resto = p.partition("cento")
    if not cento:
        return _sotto_cento(p)
    n = 1 if not prima else _UNITA.get(prima)
    if n is None or (prima and not 2 <= n <= 9):
        return None
    if not resto:
        return n * 100
    r = _sotto_cento(resto) or _sotto_cento("o" + resto)  # "centottanta"
    return n * 100 + r if r else None


def _intero(p: str) -> Optional[int]:
    if "mila" in p:
        prima, _, resto = p.partition("mila")
        m = _sotto_mille(prima)
        m = m if m and m > 1 else None
    elif p.startswith("mille"):
        m, resto = 1, p[5:]
    else:
        return _sotto_mille(p)
    r = _sotto_mille(resto) if resto else 0
    return None if m is None or r is None else m * 1000 + r


def netto(prezzo: Decimal, sconto: str) -> Optional[Decimal]:
    """'10%' o 'sconto 10+5' applicati al prezzo, uno dopo l'altro. None se non e' una percentuale chiara:
    uno sconto in euro, per esempio, puo' essere per pezzo o per tutta la riga."""
    t = re.sub(r"sconto|sc\.|\s|%", "", sconto.lower()).lstrip("-")
    if not re.fullmatch(r"\d{1,2}([.,]\d+)?(\+\d{1,2}([.,]\d+)?)*", t):
        return None
    for p in t.split("+"):
        prezzo = prezzo * (100 - Decimal(p.replace(",", "."))) / 100
    return prezzo


def in_parole(testo: Optional[str]) -> Optional[Decimal]:
    """'quindici' -> 15, 'due dozzine' -> 24, 'tre euro e cinquanta' -> 3.50.

    None appena c'e' un dubbio ('una decina', 'dieci o dodici'): decide una persona.
    """
    if not testo or re.search(r"\d", testo):
        return None
    t = testo.lower().replace("é", "e").replace("è", "e").strip(" .,;:")
    m = re.fullmatch(r"(.+?) euro(?: e (.+?)(?: centesimi)?)?", t)
    if m:
        interi, centesimi = in_parole(m[1]), in_parole(m[2]) if m[2] else Decimal(0)
        if interi is None or centesimi is None or (m[2] and not 10 <= centesimi <= 99):
            return None  # "tre euro e cinque": 3,05 o 3,50?
        return interi + centesimi / 100
    m = re.fullmatch(r"(?:(.+?) )?(dozzin[ae]|paio|paia)", t)
    if m:
        quante = in_parole(m[1]) if m[1] else Decimal(1)
        if m[1] == "mezza" and m[2] == "dozzina":
            return Decimal(6)
        return None if quante is None else quante * (12 if m[2].startswith("dozzin") else 2)
    if t in ("un", "una"):
        return Decimal(1)
    n = _intero(re.sub(r"\s+", "", t))
    return None if n is None else Decimal(n)


def data(testo: Optional[str]) -> Optional[date]:
    if not testo:
        return None
    m = re.search(r"(?<!\d)(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4}|\d{2})\b", testo)
    try:
        if m:
            g, me, a = map(int, m.groups())
            return date(a + 2000 if a < 100 else a, me, g)
        m = re.search(r"(\d{4})-(\d{2})-(\d{2})", testo)
        if m:
            return date(*map(int, m.groups()))
        m = re.search(r"(\d{1,2})[°º]?\s+([a-z]+)\s+(\d{4})", testo.lower())
        if m and m[2] in MESI:
            return date(int(m[3]), MESI[m[2]], int(m[1]))
    except ValueError:
        return None
    return None


def euro(v: Decimal) -> str:
    s = f"{v.quantize(Decimal('0.01')):,.2f}"
    return s.replace(",", "§").replace(".", ",").replace("§", ".") + " €"


def prezzo_euro(v: Decimal) -> str:
    """Come euro(), ma con tutti i decimali quando sono piu' di due: 0,183 non e' 0,18."""
    if v == v.quantize(Decimal("0.01")):
        return euro(v)
    return f"{v.normalize():f}".replace(".", ",") + " €"


def quantita(v: Decimal) -> str:
    return f"{v.normalize():f}".replace(".", ",")
