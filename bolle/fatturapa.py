"""La fattura elettronica italiana (FatturaPA 1.2.x, .xml e .xml.p7m), letta dal codice: qui il modello non entra.

Dall'XML si ricava un foglio leggibile, una riga per ogni dato, e per ogni dato si sa su che riga del foglio sta.
Cosi' il confronto e la pagina lavorano come con gli altri documenti.

Il file arriva da un estraneo: niente DOCTYPE (quindi niente entita', ne' interne ne' esterne), limiti su byte,
profondita' e numero di elementi. Quello che il confronto non sa trattare diventa un avviso per una persona.
Nomi dei campi: schema ufficiale 1.2.3. Regole di calcolo: "Elenco controlli" SdI 2.0, codici 00421, 00422, 00423.
"""
import base64
import binascii
import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from xml.parsers import expat

from .numeri import euro, quantita
from .schema import CAMPI_RIGA, CAMPI_TESTATA

MASSIMO = 5 * 1024 * 1024  # lo stesso limite del Sistema di Interscambio
PROFONDITA, ELEMENTI, RIGHE = 20, 100_000, 1000
SPAZIO = re.compile(r"http://ivaservizi\.agenziaentrate\.gov\.it/docs/xsd/fatture/v1\.2(\.\d+)?")
NORMALI = {"TD01": "fattura", "TD24": "fattura differita", "TD25": "fattura differita"}
ALTRI = {"TD02": "acconto su fattura", "TD03": "acconto su parcella", "TD04": "nota di credito",
         "TD05": "nota di debito", "TD06": "parcella"}
SPECIALI = {"SC": "sconto", "PR": "premio", "AB": "abbuono", "AC": "spesa accessoria"}
CENT, TOLLERANZA = Decimal("0.01"), Decimal("0.02")
_NUMERO = re.compile(r"-?\d{1,12}(\.\d{1,8})?")


class FatturaXml:
    """La fattura gia' letta. `letto` ha la stessa forma di quello che ritorna `estrai.leggi`."""

    def __init__(self, testo: str, letto: dict):
        self.testo, self.letto = testo, letto


# ---------- la busta firmata ----------
def _asn1(b: bytes, i: int, livello=0):
    """Un elemento BER/DER: (etichetta, inizio contenuto, fine contenuto, fine elemento)."""
    if livello > 40 or i + 2 > len(b):
        raise ValueError
    etichetta, lungo = b[i], b[i + 1]
    if etichetta & 0x1F == 0x1F:
        raise ValueError
    i += 2
    if lungo == 0x80:  # lunghezza non dichiarata: si va avanti fino ai due zeri
        inizio = i
        while b[i:i + 2] != b"\0\0":
            i = _asn1(b, i, livello + 1)[3]
        return etichetta, inizio, i, i + 2
    if lungo > 0x80:
        n = lungo & 0x7F
        if n > 4 or i + n > len(b):
            raise ValueError
        lungo, i = int.from_bytes(b[i:i + n], "big"), i + n
    if i + lungo > len(b):
        raise ValueError
    return etichetta, i, i + lungo, i + lungo


def _figli(b, inizio, fine):
    out = []
    while inizio < fine:
        e = _asn1(b, inizio)
        out.append(e)
        inizio = e[3]
    return out


def _ottetti(b, e, livello=0) -> bytes:
    """Una stringa di byte, anche spezzata in blocchi."""
    if e[0] == 0x04:
        return b[e[1]:e[2]]
    if e[0] != 0x24 or livello > 5:
        raise ValueError
    return b"".join(_ottetti(b, f, livello + 1) for f in _figli(b, e[1], e[2]))


def apri_busta(b: bytes) -> bytes:
    """Il file dentro un .p7m (CMS SignedData). La firma NON viene controllata."""
    if b[:1] != b"\x30":  # alcuni programmi salvano la busta in base64
        try:
            b = base64.b64decode(re.sub(rb"-----[^-]+-----|\s", b"", b), validate=True)
        except binascii.Error as e:
            raise ValueError("Busta .p7m non leggibile.") from e
    try:
        tipo, dentro = _figli(b, *_asn1(b, 0)[1:3])[:2]
        if b[tipo[1]:tipo[2]] != bytes.fromhex("2a864886f70d010702"):  # signedData
            raise ValueError
        firmato = _figli(b, *_figli(b, dentro[1], dentro[2])[0][1:3])
        contenuto = _figli(b, *firmato[2][1:3])
    except (ValueError, IndexError) as e:
        raise ValueError("Busta .p7m non leggibile.") from e
    if len(contenuto) < 2:
        raise ValueError("La busta .p7m contiene solo la firma, non la fattura: serve il file completo.")
    try:
        return _ottetti(b, _figli(b, *contenuto[1][1:3])[0])
    except (ValueError, IndexError) as e:
        raise ValueError("Busta .p7m non leggibile.") from e


# ---------- l'XML ----------
class _Nodo:
    __slots__ = ("nome", "figli", "testo")

    def __init__(self, nome):
        self.nome, self.figli, self.testo = nome, [], []

    def tutti(self, percorso):
        nodi = [self]
        for p in percorso.split("/"):
            nodi = [f for n in nodi for f in n.figli if f.nome == p]
        return nodi

    def uno(self, percorso):
        return next(iter(self.tutti(percorso)), None)

    def val(self, percorso):
        """Il testo su una riga sola, None se non c'e'."""
        n = self.uno(percorso)
        return (" ".join("".join(n.testo).split()) or None) if n is not None else None


def _albero(b: bytes, codifica=None) -> _Nodo:
    if len(b) > MASSIMO:
        raise ValueError("Fattura XML troppo grande (massimo 5 MB).")
    radice, pila, contati = _Nodo(""), [], 0
    pila.append(radice)

    def apre(nome, _attributi):
        nonlocal contati
        contati += 1
        if len(pila) > PROFONDITA or contati > ELEMENTI:
            raise ValueError("XML troppo grande o troppo annidato: non è una fattura normale.")
        spazio, _, locale = nome.rpartition("}")
        if len(pila) == 1:
            if locale == "FatturaElettronicaSemplificata":
                raise ValueError("È una fattura semplificata: il programma legge solo quella ordinaria.")
            if locale != "FatturaElettronica" or not SPAZIO.fullmatch(spazio):
                raise ValueError("Questo XML non è una fattura elettronica italiana in formato 1.2.")
        n = _Nodo(locale)
        pila[-1].figli.append(n)
        pila.append(n)

    def vietato(*_):
        raise ValueError("L'XML contiene un DOCTYPE, che in una fattura non serve: per sicurezza non viene letto.")

    p = expat.ParserCreate(codifica, "}")
    p.buffer_text = True
    p.StartElementHandler, p.EndElementHandler = apre, lambda _: pila.pop()
    p.CharacterDataHandler = lambda t: pila[-1].testo.append(t)
    p.StartDoctypeDeclHandler = p.EntityDeclHandler = p.ExternalEntityRefHandler = vietato
    try:
        p.Parse(b, True)
    except (expat.ExpatError, LookupError, UnicodeError) as e:
        raise ValueError("XML non leggibile: il file è rovinato o incompleto.") from e
    return radice.figli[0]


# ---------- dai campi al foglio ----------
def _num(n, percorso, obbligatorio=False):
    v = n.val(percorso)
    if v is None:
        if obbligatorio:
            raise ValueError(f"Nella fattura manca un campo obbligatorio: {percorso.split('/')[-1]}.")
        return None
    if not _NUMERO.fullmatch(v):
        raise ValueError(f"Nella fattura {percorso.split('/')[-1]} non è un numero: \"{v[:40]}\".")
    return Decimal(v)


def _ita(v, decimali=2):
    """1034.00 -> '1034,00'. Mai il punto: '1.250' in italiano e' milleduecentocinquanta."""
    if v is None:
        return None
    t = f"{v.normalize():f}"
    intero, _, dopo = t.partition(".")
    return (intero + "," + dopo.ljust(decimali, "0")).rstrip(",") if dopo or decimali else intero


def _giorno(v):
    try:
        return date.fromisoformat((v or "")[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return v


def _sconti(linea):
    """[(testo, funzione sul prezzo)]. Con importo e percentuale insieme vale l'importo, come nelle regole SdI."""
    out = []
    for s in linea.tutti("ScontoMaggiorazione"):
        tipo, perc, imp = s.val("Tipo"), _num(s, "Percentuale"), _num(s, "Importo")
        if tipo not in ("SC", "MG") or (perc is None and imp is None):
            raise ValueError("Nella fattura c'è uno sconto senza tipo o senza valore.")
        segno, nome = (-1, "sconto") if tipo == "SC" else (1, "maggiorazione")
        if imp is not None:
            out.append((f"{nome} {_ita(imp)} euro", lambda p, i=imp, s=segno: p + s * i))
        elif perc:
            out.append((f"{nome} {_ita(perc, 0)}%", lambda p, q=perc, s=segno: p * (1 + s * q / 100)))
    return out


def leggi_fattura(b: bytes, busta=False, codifica=None, nota=False) -> FatturaXml:
    f = _albero(b, codifica)
    corpi = f.tutti("FatturaElettronicaBody")
    if not corpi:
        raise ValueError("L'XML non contiene nessuna fattura.")
    if len(corpi) > 1:
        raise ValueError(f"Il file contiene {len(corpi)} fatture insieme (lotto): va diviso, una fattura per file.")
    corpo = corpi[0]
    gen = corpo.uno("DatiGenerali/DatiGeneraliDocumento")
    linee, riepiloghi = corpo.tutti("DatiBeniServizi/DettaglioLinee"), corpo.tutti("DatiBeniServizi/DatiRiepilogo")
    if gen is None or not linee or not riepiloghi:
        raise ValueError("La fattura è incompleta: mancano i dati generali, le righe o il riepilogo IVA.")
    if len(linee) > RIGHE:
        raise ValueError(f"La fattura ha {len(linee)} righe: il massimo è {RIGHE}.")
    tipo = gen.val("TipoDocumento") or "senza tipo"
    if nota and tipo != "TD04":
        raise ValueError(f"Il documento {tipo} non è una nota di credito (TD04).")
    if not nota and tipo not in NORMALI:
        raise ValueError(f"È un documento {tipo}{f' ({ALTRI[tipo]})' if tipo in ALTRI else ''}: "
                         "il programma confronta solo fatture normali (TD01, TD24, TD25)."
                         + (" Caricala nel campo della nota di credito." if tipo == "TD04" else ""))
    if gen.val("Divisa") != "EUR":
        raise ValueError(f"La fattura è in {gen.val('Divisa')}: il programma tratta solo euro.")

    foglio, fonte, avvisi, salta = [], {}, [], set()
    if gen.uno("DatiCassaPrevidenziale") is not None:
        salta.add("imponibile")

    def scrivi(testo=""):
        foglio.append(testo)
        return len(foglio)

    def campo(percorso, valore, n, stato=None):
        fonte[percorso] = {"valore": valore, "stato": stato or ("ok" if valore else "facoltativo"),
                           "riga": n if valore else None}

    def avviso(cosa, titolo, spiegazione, righe=(), livello="controllare"):
        avvisi.append({"tipo": cosa, "titolo": titolo, "spiegazione": spiegazione, "livello": livello,
                       "righe": list(righe)})

    # --- testata ---
    def chi(blocco):
        a = f.uno(f"FatturaElettronicaHeader/{blocco}/DatiAnagrafici")
        if a is None:
            return None, None
        nome = a.val("Anagrafica/Denominazione") or " ".join(
            x for x in (a.val("Anagrafica/Nome"), a.val("Anagrafica/Cognome")) if x) or None
        iva = "".join(x for x in (a.val("IdFiscaleIVA/IdPaese"), a.val("IdFiscaleIVA/IdCodice")) if x) or None
        return nome, iva

    (fornitore, piva), (cliente, piva_cliente) = chi("CedentePrestatore"), chi("CessionarioCommittente")
    if busta:
        n = scrivi("Dalla busta firmata .p7m. La firma NON è stata controllata.")
        avviso("firma_non_controllata", "Firma digitale non controllata",
               "La fattura è stata estratta dalla busta .p7m, ma il programma non verifica la firma.", [n], "nota")
    dati = {"fornitore": fornitore, "numero": gen.val("Numero"), "data": _giorno(gen.val("Data"))}
    n = scrivi(f"Fornitore: {fornitore or 'non indicato'}   P.IVA {piva or 'non indicata'}")
    campo("fornitore", fornitore, n, None if fornitore else "assente")
    scrivi(f"Cliente: {cliente or 'non indicato'}   P.IVA {piva_cliente or 'non indicata'}")
    n = scrivi(f"{'NOTA DI CREDITO' if nota else 'FATTURA'} {dati['numero'] or 'senza numero'} "
               f"del {dati['data'] or '(senza data)'}   tipo {tipo}, {ALTRI[tipo] if nota else NORMALI[tipo]}")
    for c in ("numero", "data"):
        campo(c, dati[c], n, None if dati[c] else "assente")

    # --- ordine e DDT citati ---
    ordini, ddt, solo_alcune = {}, {}, False
    for blocco, chiave, trovati, etichetta in (("DatiOrdineAcquisto", "IdDocumento", ordini, "Ordine"),
                                               ("DatiDDT", "NumeroDDT", ddt, "DDT")):
        for r in corpo.tutti(f"DatiGenerali/{blocco}"):
            v = r.val(chiave)
            if not v:
                continue
            giorno = _giorno(r.val("DataDDT" if blocco == "DatiDDT" else "Data"))
            su = [x for x in ("".join(y.testo).strip() for y in r.tutti("RiferimentoNumeroLinea")) if x]
            solo_alcune |= bool(su)
            n = scrivi(f"{etichetta} citato: {v}" + (f" del {giorno}" if giorno else "")
                       + (f"   (righe {', '.join(su[:50])})" if su else ""))
            trovati.setdefault(v, n)
    dati["riferimento_ordine"] = "; ".join(ordini) or None
    campo("riferimento_ordine", dati["riferimento_ordine"], next(iter(ordini.values()), None))
    for trovati, nome in ((ordini, "ordini"), (ddt, "DDT")):
        if len(trovati) > 1:
            avviso(f"piu_{nome.lower()}", f"La fattura cita {len(trovati)} {nome}",
                   f"Sono: {', '.join(trovati)}. Il programma confronta un ordine e un DDT per volta: "
                   "le differenze qui sotto possono dipendere dagli altri documenti.", trovati.values())

    if nota:
        citate = {}
        for r in corpo.tutti("DatiGenerali/DatiFattureCollegate"):
            v = r.val("IdDocumento")
            if v:
                citate.setdefault(v, scrivi(f"Fattura collegata: {v}"))
        dati["riferimento_fattura"] = "; ".join(citate) or None
        campo("riferimento_fattura", dati["riferimento_fattura"], next(iter(citate.values()), None),
              None if citate else "assente")

    # --- righe ---
    scrivi()
    scrivi("RIGHE")
    dati["righe"], extra, descrittive, somme = [], [], [], {}
    for linea in linee:
        i, numero_linea = len(dati["righe"]), linea.val("NumeroLinea") or "?"
        descrizione = linea.val("Descrizione")
        codici = [(c.val("CodiceTipo") or "", c.val("CodiceValore")) for c in linea.tutti("CodiceArticolo")
                  if c.val("CodiceValore")]
        qta, prezzo, totale = _num(linea, "Quantita"), _num(linea, "PrezzoUnitario", True), _num(linea, "PrezzoTotale", True)
        aliquota, natura = _num(linea, "AliquotaIVA", True), linea.val("Natura")
        um, speciale, sconti = linea.val("UnitaMisura"), linea.val("TipoCessionePrestazione"), _sconti(linea)
        somme[aliquota, natura] = somme.get((aliquota, natura), Decimal(0)) + totale
        testo = [f"{numero_linea}) {descrizione or '(senza descrizione)'}"]
        if codici:
            testo.append("cod. " + ", ".join(f"{v} ({t})" if t else v for t, v in codici))
        if not codici and qta is None and not totale and not prezzo and not sconti:
            descrittive.append(scrivi(testo[0] + "   (riga di solo testo)"))
            continue
        testo += [f"q.tà {_ita(qta, 0)} {um or ''}".rstrip()] if qta is not None else ["(senza quantità)"]
        testo += [f"prezzo {_ita(prezzo)}", *(s for s, _ in sconti), f"totale {_ita(totale)}",
                  f"IVA {_ita(aliquota, 0)}%" + (f" ({natura})" if natura else "")]
        n = scrivi("   ".join(testo))
        nome = codici[0][1] if codici else descrizione or f"riga {numero_linea}"
        r = {"codice": codici[0][1] if codici else None, "descrizione": descrizione, "quantita": _ita(qta, 0),
             "prezzo_unitario": _ita(prezzo), "importo": _ita(totale)}
        dati["righe"].append(r)
        for c in CAMPI_RIGA:
            campo(f"righe.{i}.{c}", r[c], n)
        netto = prezzo
        for _, applica in sconti:
            netto = applica(netto)
        extra.append({"linea": numero_linea, "unita": um, "aliquota_iva": _ita(aliquota, 0),
                      "sconti": ", ".join(s for s, _ in sconti) or None, "codici": [v for _, v in codici],
                      "netto": str(netto) if sconti else None,
                      "natura": natura})
        if not codici:
            avviso("senza_codice", f"Riga senza codice articolo: {nome}",
                   "Il codice non è obbligatorio nella fattura elettronica. Senza codice la riga non viene abbinata "
                   "all'ordine: va confrontata a mano.", [n])
        elif qta is None:
            avviso("senza_quantita", f"Riga senza quantità: {nome}",
                   "La quantità non è scritta nella fattura elettronica: va confrontata a mano.", [n])
        if speciale:
            avviso("riga_speciale", f"Riga di tipo {SPECIALI.get(speciale, speciale)}: {nome}",
                   f"La riga {numero_linea} vale {euro(totale)} e non è una vendita normale: va guardata.", [n])
        if sconti:
            avviso("sconto_in_riga", f"Sconto in riga: {nome}",
                   f"Prezzo {_ita(prezzo)}, {', '.join(s for s, _ in sconti)}: netto {_ita(netto.quantize(Decimal('0.00000001')))}. "
                   "Il confronto con l'ordine usa il prezzo netto.", [n])
            avvisi[-1]["riga_articolo"] = i
        giusto = netto * (qta if qta is not None else 1)
        if (sconti or qta is None) and abs(giusto - totale) > TOLLERANZA:
            avviso("importo_riga", f"Importo di riga sbagliato: {nome}",
                   f"Con prezzo, sconti e quantità della riga fa {euro(giusto)}, in fattura c'è {euro(totale)}.", [n], "errore")
            avvisi[-1]["euro"] = str((totale - giusto).quantize(CENT))
    if descrittive:
        avviso("righe_di_testo", f"{len(descrittive)} righe di solo testo" if len(descrittive) > 1 else "Una riga di solo testo",
               "Nella fattura ci sono righe senza prezzo né quantità: non entrano nel confronto.", descrittive, "nota")

    # --- riepilogo IVA e totali ---
    scrivi()
    scrivi("RIEPILOGO IVA E TOTALI")
    visti, righe_riep = [], []
    for r in riepiloghi:
        a, nat = _num(r, "AliquotaIVA", True), r.val("Natura")
        imp, iva = _num(r, "ImponibileImporto", True), _num(r, "Imposta", True)
        extra_r = [(x, _num(r, x)) for x in ("SpeseAccessorie", "Arrotondamento")]
        extra_r = [(x, v) for x, v in extra_r if v]
        n = scrivi(f"IVA {_ita(a, 0)}%{f' ({nat})' if nat else ''}: imponibile {_ita(imp)}   imposta {_ita(iva)}"
                   + "".join(f"   {x} {_ita(v)}" for x, v in extra_r)
                   + ("   IVA versata dal cliente (split payment)" if r.val("EsigibilitaIVA") == "S" else ""))
        visti.append((a, nat, imp, iva))
        righe_riep.append(n)
        if extra_r:
            salta.add("imponibile")
            avviso("spese_nel_riepilogo", "Spese o arrotondamenti nel riepilogo IVA",
                   "Ci sono " + ", ".join(f"{x} {euro(v)}" for x, v in extra_r) +
                   ": il programma non controlla che l'imponibile torni con le righe.", [n])
    tot_imp, tot_iva = sum(v[2] for v in visti), sum(v[3] for v in visti)
    una = len(visti) == 1
    n = righe_riep[0] if una else scrivi(f"Somma dei riepiloghi: imponibile {_ita(tot_imp)}   imposta {_ita(tot_iva)}")
    dati.update(imponibile=_ita(tot_imp), iva=_ita(tot_iva), aliquota_iva=_ita(visti[0][0], 0) if una else None)
    for c in ("imponibile", "iva", "aliquota_iva"):
        campo(c, dati[c], n)
    if not una:
        avviso("piu_aliquote", "Più aliquote IVA nella stessa fattura",
               "Il programma controlla i conti di ogni aliquota e le confronta con quelle dell'ordine.", righe_riep)
        for (a, nat, imp, iva), n in zip(visti, righe_riep):
            giusta = (imp * a / 100).quantize(CENT, ROUND_HALF_UP)
            if abs(iva - giusta) > TOLLERANZA:
                avviso("iva", "IVA calcolata male", f"Il {_ita(a, 0)}% di {euro(imp)} è {euro(giusta)}, "
                       f"in fattura c'è {euro(iva)}.", [n], "errore")
                avvisi[-1]["euro"] = str(iva - giusta)
    altri = {k: [n for k2, n in zip((v[:2] for v in visti), righe_riep) if k2 == k] for k in (v[:2] for v in visti)}
    if set(somme) - set(altri):
        avviso("riepilogo_incompleto", "Un'aliquota delle righe manca nel riepilogo IVA",
               "Le righe usano un'aliquota che nel riepilogo non c'è: guardare la fattura.", righe_riep)
    elif not una and not salta:
        for k, dove in altri.items():
            imp = sum(v[2] for v in visti if v[:2] == k)
            if abs(imp - somme.get(k, 0)) > TOLLERANZA:
                avviso("imponibile", f"L'imponibile al {_ita(k[0], 0)}% non torna",
                       f"Le righe con questa aliquota fanno {euro(somme.get(k, Decimal(0)))}, "
                       f"nel riepilogo c'è {euro(imp)}.", dove, "errore")
                avvisi[-1]["euro"] = str((imp - somme.get(k, 0)).quantize(CENT))
    if any(v[1] for v in visti):
        fonte["aliquota_iva"]["stato"] = "facoltativo"
        avviso("senza_iva", "Operazione senza IVA o con inversione contabile",
               f"Nel riepilogo c'è il codice {', '.join(sorted({v[1] for v in visti if v[1]}))}: "
               "se è giusto lo dice chi tiene la contabilità.", righe_riep)

    # Voci di testata che spostano i totali: il programma le mostra, ma non ci fa i conti.
    voci = []
    for nome, etichetta, importo in (("DatiRitenuta", "ritenuta", "ImportoRitenuta"), ("DatiBollo", "bollo", "ImportoBollo"),
                                     ("DatiCassaPrevidenziale", "cassa previdenziale", "ImportoContributoCassa"),
                                     ("ScontoMaggiorazione", "sconto o maggiorazione sul totale", "Importo")):
        for x in gen.tutti(nome):
            v = _num(x, importo)
            perc = _num(x, "Percentuale") if nome == "ScontoMaggiorazione" else None
            voci.append((etichetta + (f" {_ita(v)}" if v is not None else f" {_ita(perc, 0)}%" if perc else ""),))
            salta.add("totale")
    arrotondamento = _num(gen, "Arrotondamento")
    if arrotondamento:
        voci.append((f"arrotondamento {_ita(arrotondamento)}",))
        salta.add("totale")
    if voci:
        dove = [scrivi(f"Altra voce: {v}") for (v,) in voci]
        avviso("voci_sul_totale", "Voci che cambiano il totale",
               f"In fattura: {', '.join(v for (v,) in voci)}. Il programma non controlla il totale quando ci sono.", dove)
    tot = _num(gen, "ImportoTotaleDocumento")
    dati["totale"] = _ita(tot)
    n = scrivi(f"TOTALE DOCUMENTO: {_ita(tot) or 'non scritto'}")
    campo("totale", dati["totale"], n)
    if tot is None:
        avviso("totale_non_scritto", "Totale del documento non scritto",
               f"Nella fattura elettronica è facoltativo. Imponibile più imposta fa {euro(tot_imp + tot_iva)}.", [n], "nota")
    pagare = [(_giorno(p.val("DataScadenzaPagamento")), _num(p, "ImportoPagamento"))
              for p in corpo.tutti("DatiPagamento/DettaglioPagamento")]
    for quando, quanto in pagare:
        scrivi(f"Da pagare: {_ita(quanto) or '?'}" + (f" entro il {quando}" if quando else ""))
    causale = [" ".join("".join(c.testo).split()) for c in gen.tutti("Causale")]
    if any(causale):
        dove = [scrivi(f"Causale: {c}") for c in causale if c]
        avviso("causale", "C'è un testo libero in fattura", "Il programma lo mostra ma non lo interpreta: leggerlo.", dove, "nota")
    if corpo.uno("Allegati") is not None:
        n = scrivi("Ci sono allegati: il programma non li apre.")
        avviso("allegati", "Allegati non aperti", "Dentro la fattura ci sono file allegati: il programma non li legge.",
               [n], "nota")

    for c in CAMPI_TESTATA:
        dati.setdefault(c, None)
    return FatturaXml("\n".join(foglio), {
        "tipo": "nota" if nota else "fattura", "dati": dati, "fonte": fonte, "tentativi": 0, "grezzo": None,
        "xml": {"partita_iva": piva, "tipo_documento": tipo, "ddt": [{"numero": k, "riga": n} for k, n in ddt.items()],
                "righe": extra, "avvisi": avvisi, "salta": sorted(salta), "firmata": busta,
                "riferimenti_per_riga": solo_alcune}})


def sembra_fattura(nome: str, contenuto: bytes) -> bool:
    n = nome.lower()
    inizio = contenuto[:4000].lstrip(b"\xef\xbb\xbf \t\r\n")
    return n.endswith((".xml", ".p7m")) or (inizio[:1] == b"<" and b"FatturaElettronica" in inizio)


def da_file(nome: str, contenuto: bytes, nota=False) -> FatturaXml:
    buste = 0
    while nome.lower().endswith(".p7m") and not contenuto.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"<"):
        if buste == 3:
            raise ValueError("Troppe buste .p7m una dentro l'altra.")
        contenuto, buste = apri_busta(contenuto), buste + 1
        if contenuto[:4] == b"%PDF":
            raise ValueError("Dentro la busta .p7m c'è un PDF, non una fattura XML.")
    return leggi_fattura(contenuto.lstrip(b" \t\r\n"), busta=buste > 0, nota=nota)


# ---------- quello che si puo' fare solo con gli altri documenti ----------
def _piatto(t):
    return re.sub(r"[^a-z0-9]", "", (t or "").lower())


def scegli_codici(letti: dict, tipo="fattura"):
    """Una riga puo' avere piu' codici (EAN, fornitore, cliente): si usa quello che c'e' nell'ordine o nel DDT."""
    noti = {_piatto(r["codice"]) for t in ("ordine", "ddt", "fattura") if t != tipo and t in letti for r in letti[t]["dati"]["righe"] if r["codice"]}
    f = letti[tipo]
    for i, r in enumerate(f["xml"]["righe"]):
        if len(r["codici"]) > 1:
            codice = next((c for c in r["codici"] if _piatto(c) in noti), r["codici"][0])
            f["dati"]["righe"][i]["codice"] = f["fonte"][f"righe.{i}.codice"]["valore"] = codice


def _risolti(letture: dict, f: dict) -> set:
    """Le righe scontate per cui l'ordine basta: stesso netto, oppure l'ordine scrive il suo sconto."""
    if "ordine" not in letture:
        return set()
    ordine = {_piatto(r["codice"]): r for r in letture["ordine"].righe() if r["codice"]}
    out = set()
    for r in letture["fattura"].righe():
        o = ordine.get(_piatto(r["codice"]))
        if o and None not in (o["prezzo"], r["prezzo"]) and (o["sconto"] or abs(o["prezzo"] - r["prezzo"]) < Decimal("0.005")):
            out.add(r["i"])
    return out


def _aliquote_confrontate(letture: dict) -> bool:
    if "ordine" not in letture:
        return False
    codici = {_piatto(r["codice"]) for r, a in zip(letture["ordine"].righe(), letture["ordine"].aliquote()) if a is not None}
    return all(_piatto(r["codice"]) in codici for r in letture["fattura"].righe())


def controlli(letture: dict, f: dict, tipo="fattura") -> list[dict]:
    """Gli avvisi della lettura e il DDT citato, nella stessa forma delle differenze di `confronta`."""
    documento, ddt = letture[tipo], letture.get("ddt")

    def punto(n):
        return {"documento": tipo, "riga": n, "testo": documento.linee[n - 1].strip()}
    risolti, aliquote = (_risolti(letture, f), _aliquote_confrontate(letture)) if tipo == "fattura" else (set(), False)
    out = []
    for a in f["xml"]["avvisi"]:
        d = {"euro": None, **{k: v for k, v in a.items() if k not in ("righe", "riga_articolo")},
             "fonti": [punto(n) for n in a["righe"]]}
        if tipo == "nota":  # gli avvisi della lettura sono scritti per la fattura
            for k in ("titolo", "spiegazione"):
                d[k] = (d[k].replace("Nella fattura elettronica", "Nella nota di credito elettronica")
                        .replace("in fattura", "nella nota").replace("In fattura", "Nella nota")
                        .replace("Dentro la fattura", "Dentro la nota").replace("La fattura", "La nota"))
        if a.get("riga_articolo") in risolti or (a["tipo"] == "piu_aliquote" and aliquote):
            d["livello"] = "nota"
        out.append(d)
    citati, qui = f["xml"]["ddt"] if tipo == "fattura" else [], ddt and ddt.val("numero")
    if citati and qui:
        def pulito(t):
            return _piatto(t).lstrip("0")
        if pulito(qui) not in [pulito(c["numero"]) for c in citati]:
            # "554" e "554/26" forse sono lo stesso: si chiede. "1186" e "1187" no.
            forse = any(pulito(qui) in pulito(c["numero"]) or pulito(c["numero"]) in pulito(qui) for c in citati)
            out.append({"tipo": "ddt_diverso", "euro": None, "livello": "controllare" if forse else "errore",
                        "titolo": "Numero del DDT scritto diverso" if forse else "La fattura cita un altro DDT",
                        "spiegazione": f"In fattura c'è il DDT {', '.join(c['numero'] for c in citati)}, "
                                       f"quello della pratica è {qui}.",
                        "fonti": [ddt.dove("numero"), *(punto(c["riga"]) for c in citati)]})
    return out
