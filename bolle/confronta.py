"""Confronto fra ordine, DDT, fattura e nota di credito. Solo codice: qui il modello non entra.

Livelli delle differenze:
  errore       qualcosa non torna
  controllare  un dato manca o non si e' ritrovato nel testo: decide una persona
  nota         informazione utile, non blocca (es. consegna parziale fatturata giusta)
"""
import re
from decimal import ROUND_HALF_UP, Decimal
from difflib import SequenceMatcher

from .foto import a_mano
from .numeri import data, euro, in_parole, netto, numero, prezzo_euro, quantita
from .schema import OBBLIGATORI, OBBLIGATORI_RIGA

TOLLERANZA = Decimal("0.02")
NOMI = {"ordine": "ordine", "ddt": "DDT", "fattura": "fattura", "nota": "nota di credito"}
ETICHETTE = {"fornitore": "fornitore", "numero": "numero", "data": "data", "imponibile": "imponibile",
             "aliquota_iva": "aliquota IVA", "iva": "importo IVA", "totale": "totale",
             "riferimento_ordine": "riferimento all'ordine", "codice": "codice", "quantita": "quantità",
             "prezzo_unitario": "prezzo unitario", "importo": "importo", "descrizione": "descrizione",
             "sconto": "sconto", "riferimento_fattura": "riferimento alla fattura"}


def _piatto(t):
    return re.sub(r"[^a-z0-9]", "", (t or "").lower())


def _simili(a, b):
    return SequenceMatcher(None, _piatto(a), _piatto(b)).ratio()


class Lettura:
    """Un documento letto, con i soli valori ritrovati nel testo."""

    def __init__(self, letto: dict, testo: str):
        self.tipo, self.fonte, self.dati = letto["tipo"], letto["fonte"], letto["dati"]
        self.foto = "trascrizione" in letto
        self.xml = letto.get("xml")  # solo per la fattura elettronica: vedi fatturapa.py
        self.salta = set(self.xml["salta"]) if self.xml else set()
        self.linee = testo.split("\n")

    def val(self, percorso):
        f = self.fonte.get(percorso)
        return f["valore"] if f and f["stato"] == "ok" else None

    def num(self, percorso):
        """Il numero, scritto in cifre o in parole. Lo converte il codice, mai il modello."""
        v = self.val(percorso)
        n = numero(v)
        return in_parole(v) if n is None else n

    def dove(self, percorso):
        """Il punto del documento da cui viene il valore."""
        n = self.fonte[percorso]["riga"]
        return {"documento": self.tipo, "riga": n,
                "testo": self.linee[n - 1].strip() if n else None}

    def righe(self):
        """Il prezzo e' quello netto: se c'e' uno sconto che non si capisce, resta vuoto."""
        extra = self.xml["righe"] if self.xml else None
        out = []
        for i, r in enumerate(self.dati["righe"]):
            listino = self.num(f"righe.{i}.prezzo_unitario")
            prezzo, sconto = listino, None
            f = self.fonte.get(f"righe.{i}.sconto")
            if extra and extra[i].get("netto"):
                sconto, prezzo = extra[i]["sconti"], Decimal(extra[i]["netto"])
            elif f and f["valore"]:
                sconto = f["valore"]
                prezzo = netto(listino, sconto) if f["stato"] == "ok" and listino is not None else None
            out.append({"i": i, "codice": self.val(f"righe.{i}.codice"), "descrizione": r["descrizione"],
                        "quantita": self.num(f"righe.{i}.quantita"), "listino": listino, "prezzo": prezzo,
                        "sconto": sconto, "importo": self.num(f"righe.{i}.importo")})
        return out

    def aliquote(self):
        """L'aliquota di ogni riga. Senza quella di riga vale quella di fondo pagina, ma solo se e' l'unica."""
        if self.xml:
            return [numero(r["aliquota_iva"]) for r in self.xml["righe"]]
        sue = [self.num(f"righe.{i}.aliquota_iva") if f"righe.{i}.aliquota_iva" in self.fonte else None
               for i in range(len(self.dati["righe"]))]
        scritte = {a for a in sue if a is not None}
        fondo = self.num("aliquota_iva")
        unica = fondo if not scritte or scritte == {fondo} else None
        if fondo is None and len(scritte) == 1 and None not in sue:
            unica = scritte.pop()
        return [unica if a is None else a for a in sue]


def _raggruppa(lettura):
    """{codice pulito: [righe]}: lo stesso articolo puo' stare su due righe."""
    gruppi = {}
    for r in lettura.righe():
        gruppi.setdefault(_piatto(r["codice"]) or f"?{r['i']}", []).append(r)
    return gruppi


def _somma(righe):
    if any(r["quantita"] is None for r in righe):
        return None
    return sum((r["quantita"] for r in righe), Decimal(0))


def confronta(letture: dict) -> list[dict]:
    """letture: {tipo: Lettura}, il DDT o l'ordine possono mancare."""
    out = []

    def diff(tipo, titolo, spiegazione, valore=None, livello="errore", fonti=(), articolo=None):
        out.append({**({"articolo": articolo} if articolo else {}),"tipo": tipo, "titolo": titolo, "spiegazione": spiegazione, "livello": livello,
                    "euro": str(valore.quantize(Decimal("0.01"))) if valore is not None else None,
                    "fonti": [f for f in fonti if f]})

    # 1. Documenti e campi mancanti, valori non ritrovati nel testo.
    for tipo in ("ordine", "ddt", "fattura"):
        if tipo not in letture:
            conseguenza = {"ddt": "Non si può verificare che la merce sia arrivata.",
                           "ordine": "Non si possono verificare prezzi e quantità concordati.",
                           "fattura": "Non c'è nulla da pagare o da contestare."}[tipo]
            nome = NOMI[tipo]
            diff("documento_mancante", f"Manca {'la' if tipo == 'fattura' else 'il' if tipo == 'ddt' else 'l’'}"
                 f"{'' if tipo == 'ordine' else ' '}{nome}", conseguenza)
    for tipo, l in letture.items():
        if not l.dati["righe"]:
            diff("campo_mancante", f"Nessun articolo letto ({NOMI[tipo]})",
                 "Il programma non ha trovato righe di articoli: guardare il documento.", livello="controllare")
        for percorso, f in l.fonte.items():
            parti = percorso.split(".")
            campo = parti[-1]
            obbl = campo in (OBBLIGATORI_RIGA if len(parti) == 3 else OBBLIGATORI)[tipo]
            di_chi = ""
            if len(parti) == 3:
                r = l.dati["righe"][int(parti[1])]
                di_chi = f" dell'articolo {r['codice'] or r['descrizione'] or int(parti[1]) + 1}"
            if (tipo, percorso) == ("fattura", "aliquota_iva") and l.aliquote() and None not in l.aliquote():
                if f["stato"] == "assente":
                    continue  # le aliquote sono scritte riga per riga
            if campo == "sconto" and f["stato"] == "ok" and netto(Decimal(1), f["valore"]) is None:
                diff("valore_non_verificato", f"Da controllare: sconto ({NOMI[tipo]})",
                     f"\"{f['valore']}\"{di_chi} non è una percentuale chiara: il prezzo di quella riga non è stato confrontato.",
                     livello="controllare", fonti=[l.dove(percorso)])
            elif f["stato"] == "assente" and obbl and l.foto:
                # In una foto "non c'e'" e "non si legge" non si distinguono: niente richiesta al fornitore.
                diff("campo_non_letto", f"Non letto: {ETICHETTE[campo]} ({NOMI[tipo]})",
                     f"Nella foto manca o non si legge: {ETICHETTE[campo]}{di_chi}. Guardare la foto.",
                     livello="controllare")
            elif f["stato"] == "assente" and obbl:
                diff("campo_mancante", f"Manca: {ETICHETTE[campo]} ({NOMI[tipo]})",
                     f"Campo non trovato nel documento: {ETICHETTE[campo]}{di_chi}. Non è stato inventato nessun valore.",
                     livello="controllare")
            elif f["stato"] in ("non_trovato", "fuori_riga") and campo != "descrizione":
                perche = ("il valore compare nel testo, ma non accanto a questo articolo" if f["stato"] == "fuori_riga"
                          else "la trascrizione della foto dice altro: le due letture non coincidono" if l.foto
                          else "il valore non compare nel testo originale")
                diff("valore_non_verificato", f"Da controllare: {ETICHETTE[campo]} ({NOMI[tipo]})",
                     f"Il modello ha letto \"{f['valore']}\" come {ETICHETTE[campo]}{di_chi}, ma "
                     f"{perche}. Non è stato usato nei conti.", livello="controllare")
            elif f["stato"] == "ok" and campo == "data" and data(f["valore"]) is None:
                diff("valore_non_verificato", f"Da controllare: data ({NOMI[tipo]})",
                     f"\"{f['valore']}\" non è una data valida.", livello="controllare", fonti=[l.dove("data")])
            elif f["stato"] == "ok" and campo in ("quantita", "prezzo_unitario", "importo", "imponibile",
                                                  "aliquota_iva", "iva", "totale") and l.num(percorso) is None:
                diff("valore_non_verificato", f"Da controllare: {ETICHETTE[campo]} ({NOMI[tipo]})",
                     f"\"{f['valore']}\"{di_chi} non è un numero chiaro. Non è stato usato nei conti.",
                     livello="controllare", fonti=[l.dove(percorso)])

            elif f["stato"] == "ok" and campo in ("quantita", "prezzo_unitario") and numero(f["valore"]) is None:
                # Convertito dal codice: chi decide deve vedere anche com'era scritto.
                n = l.num(percorso)
                diff("numero_in_parole", f"Scritto a parole: {ETICHETTE[campo]} ({NOMI[tipo]})",
                     f"Nel documento c'è \"{f['valore']}\"{di_chi}: contato come {quantita(n)}.",
                     livello="nota", fonti=[l.dove(percorso)])
        for riga, scritta in a_mano("\n".join(l.linee)) if l.foto else ():
            # Il programma confronta solo lo stampato: cosa vuol dire la penna lo decide una persona.
            diff("scritta_a_mano", f"Scritta a mano ({NOMI[tipo]})",
                 f"Sul documento c'è scritto a penna \"{scritta}\". Il confronto usa solo i dati stampati: "
                 "guardare la foto.", livello="controllare",
                 fonti=[{"documento": tipo, "riga": riga, "testo": l.linee[riga - 1].strip()}])
        if l.foto and "[firma]" in "\n".join(l.linee).lower():
            n = next(i for i, t in enumerate(l.linee, 1) if "[firma]" in t.lower())
            diff("firma", f"Firma o scritta a penna ({NOMI[tipo]})",
                 "Il modello ha visto qualcosa a penna e l'ha preso per una firma. Se è una nota, guardare la foto.",
                 livello="nota", fonti=[{"documento": tipo, "riga": n, "testo": l.linee[n - 1].strip()}])
        if l.dati.get("numero_spostato"):
            diff("numero_spostato", f"Numero preso da un altro campo ({NOMI[tipo]})",
                 f"Il modello aveva messo \"{l.val('numero')}\" fra i riferimenti. In un ordine l'unico numero "
                 "d'ordine è il suo: il programma lo usa come numero.", livello="nota", fonti=[l.dove("numero")])

    ordine, ddt, fattura = (letture.get(t) for t in ("ordine", "ddt", "fattura"))

    # 2. I documenti parlano della stessa cosa?
    nomi = [l for l in letture.values() if l.val("fornitore")]
    if any(_simili(nomi[0].val("fornitore"), l.val("fornitore")) < 0.8 for l in nomi[1:]):
        diff("fornitore_diverso", "Il fornitore non è lo stesso in tutti i documenti",
             "; ".join(f"{NOMI[l.tipo]}: {l.val('fornitore')}" for l in nomi) + ".",
             fonti=[l.dove("fornitore") for l in nomi])
    for l in letture.values():
        if ordine and l is not ordine and l.val("riferimento_ordine") and ordine.val("numero"):
            x, y = _piatto(ordine.val("numero")), _piatto(l.val("riferimento_ordine"))
            if x not in y and y not in x:
                diff("ordine_diverso", f"Riferimento a un altro ordine ({NOMI[l.tipo]})",
                     f"Il documento cita l'ordine {l.val('riferimento_ordine')}, "
                     f"ma l'ordine della pratica è {ordine.val('numero')}.",
                     fonti=[ordine.dove("numero"), l.dove("riferimento_ordine")])

    # 3. Articoli.
    if fattura:
        _articoli(ordine, ddt, fattura, diff)
        _aliquote_di_riga(ordine, fattura, diff)
        _conti(ordine, fattura, diff)
    if "nota" in letture:
        _nota(letture["nota"], fattura, out, diff)
    for d in out:
        d.pop("articolo", None)  # serve solo per togliere quello che la nota accredita
    return out


def _abbina(gruppi, riferimento, l_da, l_a, diff):
    """Riporta i codici di un documento a quelli dell'ordine; segnala i codici scritti diversi."""
    liberi = [k for k in riferimento if k not in gruppi]
    esito = {}
    for k, righe in gruppi.items():
        if k not in riferimento and not k.startswith("?"):
            candidati = [c for c in liberi if not c.startswith("?") and _simili(k, c) >= 0.7
                         and _simili(righe[0]["descrizione"], riferimento[c][0]["descrizione"]) >= 0.6]
            if candidati:
                c = max(candidati, key=lambda c: _simili(k, c))
                liberi.remove(c)
                a, b = riferimento[c][0], righe[0]
                diff("codice_diverso", f"Codice scritto diverso: {b['codice']}",
                     f"In {NOMI[l_da.tipo]} l'articolo è {b['codice']}, in {NOMI[l_a.tipo]} è {a['codice']}. "
                     "La descrizione corrisponde: sembra un errore di scrittura, senza effetto sull'importo.",
                     Decimal(0), fonti=[l_a.dove(f"righe.{a['i']}.codice"), l_da.dove(f"righe.{b['i']}.codice")])
                k = c
        esito.setdefault(k, []).extend(righe)
    return esito


def _articoli(ordine, ddt, fattura, diff):
    f = _raggruppa(fattura)
    o = _raggruppa(ordine) if ordine else None
    d = _raggruppa(ddt) if ddt else None
    if o is not None:
        f = _abbina(f, o, fattura, ordine, diff)
        if d is not None:
            d = _abbina(d, o, ddt, ordine, diff)
    elif d is not None:
        f = _abbina(f, d, fattura, ddt, diff)

    def dubbi(gruppi):
        """Un codice non verificato puo' essere proprio l'articolo che sembra mancare."""
        return any(k.startswith("?") for k in gruppi or {})

    def punto(l, righe, campo):
        return l.dove(f"righe.{righe[0]['i']}.{campo}")

    for k, rf in f.items():
        nome = rf[0]["codice"] or rf[0]["descrizione"] or "articolo senza codice"
        qf, prezzo = _somma(rf), rf[0]["prezzo"]
        ro, rd = (o or {}).get(k), (d or {}).get(k)

        if fattura.xml and k.startswith("?"):
            continue  # riga elettronica senza codice: c'e' gia' l'avviso, si confronta a mano
        if o is not None and ro is None and (dubbi(o) or k.startswith("?")):
            continue  # il codice e' gia' fra i "da controllare": non si accusa il fornitore
        if o is not None and ro is None:
            importi = [r["importo"] for r in rf]
            tot = sum(importi, Decimal(0)) if None not in importi else None
            consegna = "" if d is None else (" Nel DDT c'è." if rd else " Non c'è nemmeno nel DDT.")
            diff("riga_in_piu", f"Riga in più in fattura: {nome}",
                 f"\"{rf[0]['descrizione'] or nome}\" è in fattura ma non nell'ordine.{consegna}",
                 tot, fonti=[punto(fattura, rf, "importo")], articolo=_piatto(rf[0]["codice"]))
            continue

        # Prezzo netto: fattura contro ordine, riga per riga.
        po = ro[0]["prezzo"] if ro else None

        def come(listino_netto, r):
            testo = prezzo_euro(listino_netto)
            return testo + (f" netti ({prezzo_euro(r['listino'])}, sconto {r['sconto'].removeprefix('sconto ')})"
                            if r["sconto"] and r["listino"] is not None else "")

        for r in rf:
            if po is None or r["prezzo"] is None:
                continue
            diverso = abs(r["prezzo"] - po) >= Decimal("0.005") if r["sconto"] or ro[0]["sconto"] else r["prezzo"] != po
            if diverso and r["sconto"] and not ro[0]["sconto"] and r["prezzo"] < po:
                # L'ordine non parla di sconti: non si sa se il suo prezzo era gia' scontato. Niente euro inventati.
                if not fattura.xml:  # la fattura elettronica ha gia' il suo avviso
                    diff("sconto_in_riga", f"Sconto che l'ordine non riporta: {nome}",
                         f"Ordinato a {prezzo_euro(po)}, fatturato a {come(r['prezzo'], r)}. Va confermato a mano.",
                         livello="controllare",
                         fonti=[punto(ordine, ro, "prezzo_unitario"), fattura.dove(f"righe.{r['i']}.prezzo_unitario")])
                continue
            if diverso:
                delta = (r["prezzo"] - po) * r["quantita"] if r["quantita"] is not None else None
                diff("prezzo", f"Prezzo diverso: {nome}",
                     f"Ordinato a {come(po, ro[0])}, fatturato a {come(r['prezzo'], r)}"
                     + (f", quantità {quantita(r['quantita'])}." if r["quantita"] is not None else "."),
                     delta, fonti=[punto(ordine, ro, "prezzo_unitario"),
                                   fattura.dove(f"righe.{r['i']}.prezzo_unitario")], articolo=_piatto(r["codice"]))

        # Quantita': si paga al massimo quello che e' stato ordinato e consegnato.
        qo = _somma(ro) if ro else None
        qd = _somma(rd) if rd else (Decimal(0) if d is not None and not dubbi(d) else None)
        if qf is None:
            continue
        limiti = [q for q in (qo, qd) if q is not None]
        atteso = min(limiti) if limiti else None
        fonti = [punto(ordine, ro, "quantita") if ro else None,
                 punto(ddt, rd, "quantita") if rd else None, punto(fattura, rf, "quantita")]
        racconto = ", ".join(x for x in (
            f"ordinati {quantita(qo)}" if qo is not None else "",
            (f"consegnati {quantita(qd)}" if rd else "non presente nel DDT") if qd is not None else "",
            f"fatturati {quantita(qf)}") if x)
        if atteso is not None and qf != atteso:
            verso = "Fatturato più del dovuto" if qf > atteso else "Fatturato meno del consegnato"
            diff("quantita", f"Quantità diversa: {nome}", f"{racconto[0].upper()}{racconto[1:]}. {verso}.",
                 (qf - atteso) * (po if po is not None else prezzo)
                 if (po is not None or prezzo is not None) else None, fonti=fonti, articolo=_piatto(rf[0]["codice"]))
        elif qo is not None and qd is not None and qd != qo:
            diff("consegna_parziale", f"Consegna diversa dall'ordine: {nome}",
                 f"{racconto[0].upper()}{racconto[1:]}. La fattura segue la consegna: è corretta.",
                 livello="nota", fonti=fonti)

    # Articoli ordinati o consegnati che in fattura non ci sono.
    for k in dict.fromkeys([*(o or {}), *(d or {})]):
        if k in f or k.startswith("?") or dubbi(f):
            continue
        ro, rd = (o or {}).get(k), (d or {}).get(k)
        r, l = (rd, ddt) if rd else (ro, ordine)
        if rd:
            diff("riga_non_fatturata", f"Consegnato ma non in fattura: {r[0]['codice']}",
                 "L'articolo è nel DDT ma non in fattura.", fonti=[punto(l, r, "codice")])
        else:
            diff("non_consegnato", f"Ordinato, non ancora consegnato: {r[0]['codice']}",
                 "L'articolo non è né nel DDT né in fattura." if ddt else "L'articolo non è in fattura.",
                 livello="nota", fonti=[punto(l, r, "codice")])


def _aliquote_di_riga(ordine, fattura, diff):
    """Serve quando le aliquote cambiano da riga a riga. Con una sola per documento basta il confronto in `_conti`."""
    if not ordine:
        return
    qui, la = fattura.aliquote(), ordine.aliquote()
    scritte_nell_ordine = [ordine.val(f"righe.{i}.aliquota_iva") if f"righe.{i}.aliquota_iva" in ordine.fonte else None
                           for i in range(len(la))]
    if len(set(qui)) < 2 and not any(scritte_nell_ordine):
        return
    righe_ordine = {_piatto(r["codice"]): r["i"] for r in ordine.righe() if r["codice"]}
    for r in fattura.righe():
        i = righe_ordine.get(_piatto(r["codice"]))
        natura = fattura.xml and fattura.xml["righe"][r["i"]]["natura"]
        if i is None or natura or None in (qui[r["i"]], la[i]) or qui[r["i"]] == la[i]:
            continue
        di_riga = scritte_nell_ordine[i]
        delta = r["importo"] * (qui[r["i"]] - la[i]) / 100 if di_riga and r["importo"] is not None else None
        campo = f"righe.{r['i']}.aliquota_iva"
        diff("iva_riga", f"Aliquota IVA diversa dall'ordine: {r['codice']}",
             f"Nell'ordine è {quantita(la[i])}%, in fattura {quantita(qui[r['i']])}%."
             + ("" if di_riga else " L'ordine scrive una sola aliquota per tutto: decide chi tiene la contabilità."),
             delta, "errore" if di_riga else "controllare",
             fonti=[ordine.dove(f"righe.{i}.aliquota_iva" if di_riga else "aliquota_iva"),
                    fattura.dove(campo if campo in fattura.fonte else f"righe.{r['i']}.codice")])


def _conti(ordine, fattura, diff):
    righe = fattura.righe()
    for r in righe:
        if None not in (r["quantita"], r["prezzo"], r["importo"]):
            giusto = r["quantita"] * r["prezzo"]
            # Chi sconta puo' arrotondare il prezzo netto ai centesimi prima di moltiplicare: vale anche quello.
            arrotondato = r["quantita"] * r["prezzo"].quantize(Decimal("0.01")) if r["sconto"] else giusto
            if min(abs(r["importo"] - giusto), abs(r["importo"] - arrotondato)) > TOLLERANZA:
                if fattura.xml and r["sconto"]:
                    continue  # la lettura dell'XML l'ha gia' segnalato
                diff("importo_riga", f"Importo di riga sbagliato: {r['codice']}",
                     f"{quantita(r['quantita'])} × {prezzo_euro(r['prezzo'])}{' netti' if r['sconto'] else ''} fa {euro(giusto)}, "
                     f"in fattura c'è {euro(r['importo'])}.", r["importo"] - giusto,
                     fonti=[fattura.dove(f"righe.{r['i']}.importo")], articolo=_piatto(r["codice"]))
    imp, aliq, iva, tot = (fattura.num(c) for c in ("imponibile", "aliquota_iva", "iva", "totale"))
    importi = [r["importo"] for r in righe]
    if "imponibile" not in fattura.salta and imp is not None and importi and None not in importi and abs(imp - sum(importi)) > TOLLERANZA:
        diff("imponibile", "L'imponibile non torna",
             f"La somma delle righe fa {euro(sum(importi))}, in fattura c'è {euro(imp)}.",
             imp - sum(importi), fonti=[fattura.dove("imponibile")])
    per_riga = fattura.aliquote()
    if not fattura.xml and len({a for a in per_riga if a is not None}) > 1:
        # La fattura elettronica ha il suo riepilogo per aliquota, controllato in fatturapa.py.
        _iva_mista(fattura, per_riga, importi, iva, diff)
    else:
        if aliq is None and not fattura.xml and len(set(per_riga)) == 1:
            aliq = per_riga[0]  # scritta solo riga per riga, ma sempre la stessa
        ao = ordine.num("aliquota_iva") if ordine else None
        if None not in (ao, aliq) and ao != aliq:
            diff("iva", "Aliquota IVA diversa dall'ordine",
                 f"Nell'ordine è {quantita(ao)}%, in fattura {quantita(aliq)}%.",
                 imp * (aliq - ao) / 100 if imp is not None else None,
                 fonti=[ordine.dove("aliquota_iva"), fattura.dove("aliquota_iva")])
        if None not in (imp, aliq, iva):
            giusta = (imp * aliq / 100).quantize(Decimal("0.01"))
            if abs(iva - giusta) > TOLLERANZA:
                diff("iva", "IVA calcolata male",
                     f"Il {quantita(aliq)}% di {euro(imp)} è {euro(giusta)}, in fattura c'è {euro(iva)}.",
                     iva - giusta, fonti=[fattura.dove("imponibile"), fattura.dove("iva")])
    if "totale" not in fattura.salta and None not in (imp, iva, tot) and abs(tot - imp - iva) > TOLLERANZA:
        diff("totale", "Il totale non torna",
             f"{euro(imp)} più {euro(iva)} di IVA fa {euro(imp + iva)}, in fattura c'è {euro(tot)}.",
             tot - imp - iva, fonti=[fattura.dove("totale")])


def _iva_mista(fattura, per_riga, importi, iva, diff):
    """Più aliquote in un documento letto dal testo: l'imposta attesa si rifà dalle righe."""
    if None in per_riga or None in importi:
        diff("iva_non_controllabile", "IVA non controllata",
             "Le righe hanno aliquote diverse e a qualcuna mancano l'aliquota o l'importo: rifare il conto a mano.",
             livello="controllare")
        return
    basi = {}
    for a, v in zip(per_riga, importi):
        basi[a] = basi.get(a, Decimal(0)) + v
    giusta = sum((v * a / 100).quantize(Decimal("0.01"), ROUND_HALF_UP) for a, v in basi.items())
    if iva is not None and abs(iva - giusta) > TOLLERANZA:
        diff("iva", "IVA calcolata male",
             " più ".join(f"{quantita(a)}% di {euro(v)}" for a, v in sorted(basi.items())) +
             f" fa {euro(giusta)}, in fattura c'è {euro(iva)}.", iva - giusta, fonti=[fattura.dove("iva")])


def _conti_nota(nota, diff):
    """I conti della nota stessa. Il segno non conta: alcuni la scrivono con il meno, altri senza."""
    def num(c):
        v = nota.num(c)
        return None if v is None else abs(v)

    righe = nota.righe()
    for r in righe:
        if None in (r["quantita"], r["prezzo"], r["importo"]) or (nota.xml and r["sconto"]):
            continue
        giusto, scritto = abs(r["quantita"] * r["prezzo"]), abs(r["importo"])
        if abs(scritto - giusto) > TOLLERANZA:
            diff("importo_riga_nota", f"Importo di riga sbagliato nella nota: {r['codice']}",
                 f"Quantità per prezzo fa {euro(giusto)}, nella nota c'è {euro(scritto)}.", scritto - giusto,
                 fonti=[nota.dove(f"righe.{r['i']}.importo")])
    imp, iva, tot, aliq = num("imponibile"), num("iva"), num("totale"), num("aliquota_iva")
    importi = [abs(r["importo"]) if r["importo"] is not None else None for r in righe]
    if "imponibile" not in nota.salta and imp is not None and importi and None not in importi \
            and abs(imp - sum(importi)) > TOLLERANZA:
        diff("imponibile_nota", "L'imponibile della nota non torna",
             f"La somma delle righe fa {euro(sum(importi))}, nella nota c'è {euro(imp)}.", imp - sum(importi),
             fonti=[nota.dove("imponibile")])
    if None not in (imp, aliq, iva) and len(set(nota.aliquote())) <= 1:
        giusta = (imp * aliq / 100).quantize(Decimal("0.01"), ROUND_HALF_UP)
        if abs(iva - giusta) > TOLLERANZA:
            diff("iva_nota", "IVA calcolata male nella nota",
                 f"Il {quantita(aliq)}% di {euro(imp)} è {euro(giusta)}, nella nota c'è {euro(iva)}.", iva - giusta,
                 fonti=[nota.dove("iva")])
    if "totale" not in nota.salta and None not in (imp, iva, tot) and abs(tot - imp - iva) > TOLLERANZA:
        diff("totale_nota", "Il totale della nota non torna",
             f"{euro(imp)} più {euro(iva)} di IVA fa {euro(imp + iva)}, nella nota c'è {euro(tot)}.",
             tot - imp - iva, fonti=[nota.dove("totale")])


def _accrediti(nota, fattura, diff) -> dict:
    """{codice: imponibile accreditato}. Quello che non si abbina con certezza va a una persona."""
    in_fattura = {_piatto(r["codice"]) for r in fattura.righe() if r["codice"]}
    out = {}
    for r in nota.righe():
        importo = r["importo"]
        stato = nota.fonte.get(f"righe.{r['i']}.importo", {}).get("stato")
        if importo is None and stato == "assente" and None not in (r["quantita"], r["prezzo"]):
            importo = r["quantita"] * r["prezzo"]
        if importo is None:
            continue  # c'e' gia' il "da controllare"
        k = _piatto(r["codice"])
        if k not in in_fattura:
            diff("nota_articolo_estraneo", f"La nota accredita un articolo da abbinare a mano: "
                 f"{r['codice'] or r['descrizione'] or r['i'] + 1}",
                 f"{euro(abs(importo))} non tolti dalle differenze: il codice non è fra quelli della fattura.",
                 livello="controllare", fonti=[nota.dove(f"righe.{r['i']}.importo")])
            continue
        out[k] = out.get(k, Decimal(0)) + abs(importo)
    return out


def _nota(nota, fattura, out, diff):
    """Toglie dalle differenze di ogni articolo quello che la nota di credito accredita."""
    _conti_nota(nota, diff)
    numero_nota = nota.val("numero") or "(senza numero)"
    cita = nota.val("riferimento_fattura")
    qui = fattura and fattura.val("numero")
    fonti = [nota.dove("riferimento_fattura") if cita else None, fattura.dove("numero") if qui else None]
    x, y = _piatto(cita).lstrip("0"), _piatto(qui).lstrip("0")
    if not x or not y or (x != y and (x in y or y in x)):
        diff("nota_non_collegata", "Nota di credito da collegare a mano",
             ("Nella pratica non c'è la fattura." if not fattura else
              f"La nota cita \"{cita or 'nessuna fattura'}\", la fattura è la {qui or '(senza numero)'}.")
             + " Il suo importo non è stato tolto dalle differenze.", livello="controllare", fonti=fonti)
        return
    if x != y:
        diff("nota_altra_fattura", "La nota di credito cita un'altra fattura",
             f"La nota {numero_nota} cita la fattura {cita}, quella della pratica è la {qui}.", fonti=fonti)
        return
    nomi = nota.val("fornitore"), fattura.val("fornitore")
    if all(nomi) and _simili(*nomi) < 0.8:
        return  # fornitore diverso: gia' segnalato, non si compensa niente
    for k, accredito in _accrediti(nota, fattura, diff).items():
        sue = [d for d in out if d.get("articolo") == k and d["euro"] is not None]
        if any(d["tipo"] == "riga_in_piu" for d in sue):  # l'importo intero comprende gia' gli errori di conto
            sue = [d for d in sue if d["tipo"] != "importo_riga"]
        troppo = sum((Decimal(d["euro"]) for d in sue), Decimal(0))
        resto = max(troppo, Decimal(0)) - accredito
        if troppo > 0:
            prima = max(sue, key=lambda d: Decimal(d["euro"]))
            for d in sue:
                if resto <= TOLLERANZA:
                    d["livello"] = "nota"
                elif d is not prima:
                    d["euro"] = None  # resta aperto, ma quello che manca e' contato una volta sola
            prima["spiegazione"] += (
                f" Coperto dalla nota di credito {numero_nota}." if resto <= TOLLERANZA else
                f" La nota di credito {numero_nota} ne copre {euro(accredito)}, restano {euro(resto)}.")
            if resto > TOLLERANZA:
                prima["euro"] = str(resto.quantize(Decimal("0.01")))
        if -resto > TOLLERANZA:
            diff("nota_oltre", "La nota accredita più della differenza trovata",
                 f"Sull'articolo {k.upper()} la nota {numero_nota} accredita {euro(accredito)}, "
                 f"{euro(-resto)} oltre quello che risulta di troppo.", -resto, "controllare",
                 fonti=[nota.dove("numero")])


def esito(differenze: list[dict]) -> str:
    livelli = {d["livello"] for d in differenze}
    return "differenze" if "errore" in livelli else "da_controllare" if "controllare" in livelli else "ok"
