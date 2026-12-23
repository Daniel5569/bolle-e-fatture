"""Rifa' le 26 pratiche di testo (12, 6, 8: 77 documenti) con un altro modello e mette i numeri accanto a quelli di Haiku.

  python prove/confronta_modelli.py --base-url https://indirizzo/v1 --modello nome-del-modello

Vale per qualunque servizio compatibile con le API OpenAI. La chiave si legge SOLO dalla variabile d'ambiente
MODELLO_CHIAVE: non viene stampata e non finisce nei file.

Prima fa una lettura di prova e dice se tutto va (con --solo-prova si ferma li'). Poi legge i documenti e scrive
pagina.html, misure.json e le risposte grezze in prove/risultati/confronto/<modello>/.
Se si interrompe, lo stesso comando riprende da dove era: quello che e' gia' letto non si rilegge.
"""
import argparse
import hashlib
import html
import json
import os
import re
import statistics
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prova_modello import MIA_AZIENDA, RADICE, calcola, cartelle, testi_di  # noqa: E402

from bolle.estrai import ISTRUZIONI, NUMERO_ORDINE, leggi  # noqa: E402
from bolle.motori import FORMATI, ErroreMotore, ErroreServizio, MotoreApi, impronta, su_questo_computer  # noqa: E402
from bolle.schema import Documento  # noqa: E402

# gruppo: (titolo, giro di Haiku con lo stesso programma, giro di Haiku alla prima lettura)
GRUPPI = {"base": ("12 pratiche", "giro-3", "giro-1"),
          "nuove": ("6 più difficili", "nuove-2", "nuove"),
          "email": ("8, di cui 6 con ordine in una mail", "email", "email")}
GUASTI_DI_FILA = 4  # dopo tanti documenti persi di seguito per colpa del servizio ci si ferma

PROVA = """Bulloneria Esempio Srl
Documento di trasporto n. 77 del 03/12/2026
Rif. ordine OA-2026/900
Destinatario: Officine Bellandi Srl

Codice    Descrizione          Quantità
BX-0101   Bullone di prova     25
"""


class Fermo(Exception):
    """Non si puo' andare avanti: il messaggio e' per chi ha lanciato il comando."""


def pulisci(testo: str, chiave: str) -> str:
    return testo.replace(chiave, "[chiave tolta]") if chiave else testo


def scrivi(dove: Path, dati, chiave: str):
    """Scrive tutto o niente: un'interruzione non lascia file a meta'. La chiave non passa mai."""
    testo = dati if isinstance(dati, str) else json.dumps(dati, ensure_ascii=False, indent=1) + "\n"
    # Un nome diverso per ogni processo e filo, poi la sostituzione in un colpo solo.
    prima = dove.with_name(f"{dove.name}.{os.getpid()}-{threading.get_ident()}.tmp")
    prima.write_text(pulisci(testo, chiave), "utf-8", newline="\n")
    prima.replace(dove)


def controlla_indirizzo(url: str):
    u = urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise Fermo("--base-url deve essere un indirizzo completo, per esempio https://servizio.it/v1")
    if u.username or u.password or u.query or u.fragment:
        raise Fermo("Nell'indirizzo non ci devono essere chiavi o parametri: la chiave va in MODELLO_CHIAVE.")
    if u.scheme == "http" and not su_questo_computer(u.hostname):
        raise Fermo("Con http chiave e documenti viaggerebbero in chiaro: serve un indirizzo https.")


def documenti():
    """[(gruppo, pratica, tipo, testo)]: sempre gli stessi, nello stesso ordine."""
    return [(g, c.name, t, testo) for g, (_, giro, _) in GRUPPI.items()
            for c in sorted(cartelle(giro)[1].iterdir()) for t, testo in testi_di(c).items()]


def lettura_di_prova(crea):
    """Una lettura sola. Ritorna il motore usato, che sa quale formato accetta il servizio."""
    m = crea(list(FORMATI))
    try:
        letto = leggi(m, "ddt", PROVA, MIA_AZIENDA)
    except ErroreMotore as e:
        consigli = {"401": "la chiave non e' accettata (variabile MODELLO_CHIAVE)", "403": "la chiave non ha il permesso",
                    "404": "indirizzo o nome del modello sbagliati (l'indirizzo di solito finisce con /v1)",
                    "400": "il servizio rifiuta la richiesta: controllare nome del modello ed --extra",
                    "429": "limite di richieste raggiunto: riprovare piu' tardi"}
        spiega = next((c for n, c in consigli.items() if f"risposto {n}." in str(e)), None)
        raise Fermo(f"Lettura di prova NON riuscita. {e}" + (f" Probabile: {spiega}." if spiega else "")) from e
    d = letto["dati"]
    giusto = d["numero"] == "77" and [(r["codice"], r["quantita"]) for r in d["righe"]] == [("BX-0101", "25")]
    u = m.ultimo
    print(f"Lettura di prova riuscita in {u['secondi_risposta']:.1f} s. Formato: {m.formati[0]}. "
          f"Token: {u['uso']['input_tokens']} entrata, {u['uso']['output_tokens']} uscita"
          f"{' (il servizio non li dichiara)' if u['senza_consumi'] else ''}. "
          f"Dati {'giusti' if giusto else 'NON giusti: ' + json.dumps(d, ensure_ascii=False)}.", flush=True)
    return m


def leggi_tutti(crea, formati, grezzi: Path, insieme: int, chiave: str):
    grezzi.mkdir(parents=True, exist_ok=True)
    da_fare = []
    for g, pratica, tipo, testo in documenti():
        f = grezzi / g / f"{pratica}--{tipo}.json"
        # Un documento perso per colpa del servizio si rilegge; una risposta sbagliata del modello resta.
        if not f.exists() or json.loads(f.read_text("utf-8"))["errore_servizio"]:
            da_fare.append((f, pratica, tipo, testo))
    tutti = len(documenti())
    print(f"{tutti} documenti, {tutti - len(da_fare)} gia' letti, {len(da_fare)} da leggere.", flush=True)
    stop, di_fila = threading.Event(), 0

    def uno(lavoro):
        f, pratica, tipo, testo = lavoro
        if stop.is_set():
            return None
        m = crea(formati)
        r = {"pratica": pratica, "tipo": tipo, "impronta": impronta(tipo, testo), "modello": m.nome,
             "quando": datetime.now().astimezone().isoformat(timespec="seconds"),
             "risposta": None, "tentativi": None, "errore": None, "errore_servizio": False}
        definitivo = False
        try:
            letto = leggi(m, tipo, testo, MIA_AZIENDA)
            r.update(risposta=letto["grezzo"], tentativi=letto["tentativi"])
        except ErroreServizio as e:
            r.update(errore=str(e), errore_servizio=True)
            definitivo = e.definitivo
        except ErroreMotore as e:
            r.update(errore=str(e))
        r.update(secondi=round(m.ultimo["secondi_risposta"], 2), dettagli=m.ultimo)
        f.parent.mkdir(parents=True, exist_ok=True)
        scrivi(f, r, chiave)
        return r, definitivo

    with ThreadPoolExecutor(insieme) as p:
        lavori = [p.submit(uno, x) for x in da_fare]
        try:
            for i, l in enumerate(as_completed(lavori), 1):
                if l.result() is None:
                    continue
                r, definitivo = l.result()
                di_fila = di_fila + 1 if r["errore_servizio"] else 0
                print(f"{i}/{len(da_fare)} {r['pratica']} {r['tipo']}: {r['secondi']} s"
                      + (f", {r['dettagli']['riprove']} riprove" if r["dettagli"]["riprove"] else "")
                      + (f", ERRORE: {r['errore']}" if r["errore"] else ""), flush=True)
                if definitivo or di_fila >= GUASTI_DI_FILA:
                    stop.set()
        except KeyboardInterrupt:
            stop.set()
            p.shutdown(wait=False, cancel_futures=True)
            raise Fermo("Interrotto. Lo stesso comando riprende da qui.") from None
    return not stop.is_set()


SOMME = ("documenti", "documenti_non_letti", "documenti_mancanti", "campi_giusti", "campi_totali", "errori_trovati",
         "errori_attesi", "importi_errore_giusti", "falsi_allarmi", "valori_scritti_dal_modello",
         "valori_non_presenti_nel_testo", "campi_vuoti_riempiti_dal_modello", "campi_sbagliati_passati_per_buoni")


def riassumi(dove_grezzi: dict) -> dict:
    """dove_grezzi: {gruppo: cartella}. Numeri per gruppo e totali, consumi e tempi compresi."""
    gruppi = {}
    for g, cartella in dove_grezzi.items():
        _, pratiche, soluzioni = cartelle(GRUPPI[g][1])
        n, _ = calcola(cartella, pratiche, soluzioni)
        letti = [json.loads(f.read_text("utf-8")) for f in sorted(cartella.glob("*.json"))]
        usi = [x["dettagli"].get("uso", {}) for x in letti]
        n["token_entrata"] = sum(u.get(k) or 0 for u in usi for k in
                                 ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
        n["token_uscita"] = sum(u.get("output_tokens") or 0 for u in usi)
        n["secondi"] = [x["secondi"] for x in letti if x["risposta"]]
        n["riletture"] = sum((x["tentativi"] or 1) > 1 for x in letti)
        n["riprove"] = sum(x["dettagli"].get("riprove", 0) for x in letti)
        n["senza_consumi"] = sum(x["dettagli"].get("senza_consumi", 0) for x in letti)
        n["persi_per_il_servizio"] = sum(bool(x.get("errore_servizio")) for x in letti)
        gruppi[g] = n
    tot = {k: sum(n[k] for n in gruppi.values()) for k in
           (*SOMME, "token_entrata", "token_uscita", "riletture", "riprove", "senza_consumi", "persi_per_il_servizio")}
    s = [x for n in gruppi.values() for x in n.pop("secondi")]
    tot |= {"secondi_mediana": round(statistics.median(s), 1) if s else None,
            "secondi_medi": round(sum(s) / len(s), 1) if s else None, "secondi_max": round(max(s), 1) if s else None}
    return {"totale": tot, "gruppi": gruppi}


def haiku(quale: int) -> dict:
    """quale: 1 = stesso programma di oggi, 2 = prima lettura (misure pubblicate allora)."""
    r = riassumi({g: cartelle(v[quale])[0] / "grezzi" for g, v in GRUPPI.items()})
    if quale == 2:
        # La prima lettura si misura col programma di allora: valgono le misure salvate quel giorno.
        for g, v in GRUPPI.items():
            salvate = json.loads((cartelle(v[2])[0] / "misure.json").read_text("utf-8"))
            r["gruppi"][g].update({k: salvate[k] for k in SOMME if k in salvate})
        for k in SOMME:
            r["totale"][k] = sum(n[k] for n in r["gruppi"].values())
    return r


def num(x, decimali=0):
    if x is None:
        return "non disponibile"
    return f"{x:,.{decimali}f}".replace(",", " ").replace(".", ",")


def pagina(imp, nuovo, uguale_programma, prima, prezzi) -> str:
    e = html.escape
    t, h, p = nuovo["totale"], uguale_programma["totale"], prima["totale"]
    nome = e(imp["modello"])

    def riga(titolo, f, nota=""):
        return (f"<tr><th>{titolo}{f'<small>{nota}</small>' if nota else ''}</th>"
                + "".join(f"<td>{f(x)}</td>" for x in (t, h, p)) + "</tr>")

    def token(k):
        return lambda x: num(x[k]) if x[k] else "non dichiarati"

    righe = [
        riga("Errori trovati", lambda x: f"{x['errori_trovati']} su {x['errori_attesi']}", "nelle pratiche con un errore messo apposta"),
        riga("… con gli euro giusti", lambda x: f"{x['importi_errore_giusti']} su {x['errori_attesi']}"),
        riga("Campi giusti", lambda x: f"{x['campi_giusti']} su {x['campi_totali']} ({num(100 * x['campi_giusti'] / x['campi_totali'], 1)}%)"),
        riga("Falsi allarmi", lambda x: x["falsi_allarmi"], "segnalazioni inutili, compresi i valori da controllare"),
        riga("Valori assenti dal testo", lambda x: f"{x['valori_non_presenti_nel_testo']} su {x['valori_scritti_dal_modello']}",
             "scritti dal modello ma non nel documento: il programma li ferma"),
        riga("Campi sbagliati passati per buoni", lambda x: x["campi_sbagliati_passati_per_buoni"] if x is not p else "non misurati",
             "il valore c'è nel documento, ma nel posto sbagliato"),
        riga("Documenti non letti", lambda x: f"{x['documenti_non_letti']} su {x['documenti']}", "contano come campi sbagliati"),
        riga("Secondi per documento", lambda x: f"{num(x['secondi_mediana'], 1)} (il più lento {num(x['secondi_max'], 1)})",
             "mediana; per Haiku comprende l'avvio della riga di comando"),
        riga("Token in entrata", token("token_entrata"), "totale; ogni modello conta i token a modo suo"),
        riga("Token in uscita", token("token_uscita"), "totale, ragionamento compreso"),
    ]
    if prezzi:
        costo = (t["token_entrata"] * prezzi[0] + t["token_uscita"] * prezzi[1]) / 1e6
        righe.append(f"<tr><th>Costo delle 26 pratiche<small>{num(prezzi[0], 3)} e {num(prezzi[1], 3)} per milione di token, "
                     f"indicati da chi ha lanciato la prova</small></th><td>{num(costo, 3)}</td><td>–</td><td>–</td></tr>")
    per_gruppo = "".join(
        f"<tr><th>{e(GRUPPI[g][0])}</th><td>{n['errori_trovati']} su {n['errori_attesi']}</td>"
        f"<td>{n['campi_giusti']} su {n['campi_totali']}</td><td>{n['falsi_allarmi']}</td>"
        f"<td>{n['valori_non_presenti_nel_testo']} su {n['valori_scritti_dal_modello']}</td><td>{n['documenti_non_letti']}</td></tr>"
        for g, n in nuovo["gruppi"].items())
    casi = "".join(
        f"<tr><td>{e(c['pratica'])}</td><td>{e(', '.join(a['tipo'] for a in c['attesi']) or 'nessuno')}</td>"
        f"<td>{e('; '.join(s['titolo'] for s in c['segnalati']) or 'niente')}</td><td>{e('; '.join(c['falsi_allarmi']) or '–')}</td></tr>"
        for n in nuovo["gruppi"].values() for c in n["casi"])
    sbagliati = [x for n in nuovo["gruppi"].values() for x in n["campi_sbagliati"]]
    campi = "".join(
        f"<tr><td>{e(x['pratica'])}</td><td>{e(x['documento'])}</td><td>{e(x['campo'])}</td><td>{e(str(x['letto'] or '–'))}</td>"
        f"<td>{e(str(x['atteso'] or '–'))}</td><td>{'no' if x['letto'] and x['stato'] == 'ok' else 'sì'}</td></tr>" for x in sbagliati)
    persi = t["documenti_mancanti"] + t["persi_per_il_servizio"]
    avviso = (f"<p class='avviso'><b>Prova incompleta.</b> {persi} documenti su {t['documenti']} non sono stati letti per colpa "
              "del servizio o di un'interruzione. I numeri qui sotto li contano come sbagliati: non usarli.</p>" if persi else "")
    return f"""<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{nome}: 26 pratiche</title><style>
body{{margin:0 auto;max-width:1000px;padding:28px 16px 60px;font:16px/1.5 "Segoe UI",system-ui,sans-serif;color:#1f2a2a;background:#fff}}
h1{{font-size:1.7rem;line-height:1.2;margin:0 0 6px;color:#123c38;overflow-wrap:anywhere}}h2{{font-size:1.15rem;margin:30px 0 8px;color:#123c38}}
.scorri{{overflow-x:auto}}table{{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}}
th,td{{text-align:left;vertical-align:top;padding:8px 10px;border-bottom:1px solid #ccd8d6}}tbody th{{font-weight:600}}
small{{display:block;font-weight:400;color:#546262}}.primo td:nth-child(2){{background:#e8f3f1;font-weight:600}}
.avviso{{border:2px solid #b3401f;padding:10px 14px}}.sotto{{color:#546262;margin:0}}.fitta{{font-size:.88rem}}
</style></head><body>
<h1>{nome}: le stesse 26 pratiche</h1>
<p class="sotto">Servizio: {e(imp['base_url'])}. Prova del {e(imp['iniziata'][:10])}. Formato delle risposte: {e(imp['formato'])}.
Dati inventati, soluzioni scritte prima delle prove con Haiku.</p>
{avviso}
<h2>Risultato</h2>
<div class="scorri"><table class="primo"><thead><tr><th></th><th>{nome}</th><th>Claude Haiku 5.5<small>stesso programma</small></th>
<th>Claude Haiku 5.5<small>prima lettura</small></th></tr></thead><tbody>{''.join(righe)}</tbody></table></div>
<p><b>Il confronto non è alla pari.</b> Il programma e le istruzioni sono stati corretti guardando gli errori di Haiku su 18 di queste
pratiche. La colonna "stesso programma" per lui è quindi facile; la colonna "prima lettura" mostra com'era andata su pratiche mai viste,
in parte con il programma di prima. Una lettura sola per documento: rifacendola, i numeri possono cambiare un po'.</p>
<p>Servizio: {t['riprove']} richieste ripetute perché occupato o caduto, {t['riletture']} documenti chiesti due volte perché la risposta
non rispettava lo schema.</p>
<h2>Per gruppo, {nome}</h2>
<div class="scorri"><table><thead><tr><th></th><th>Errori trovati</th><th>Campi giusti</th><th>Falsi allarmi</th><th>Valori assenti dal testo</th>
<th>Documenti non letti</th></tr></thead><tbody>{per_gruppo}</tbody></table></div>
<h2>Pratica per pratica</h2>
<div class="scorri"><table class="fitta"><thead><tr><th>Pratica</th><th>Errore messo apposta</th><th>Segnalato</th><th>Falsi allarmi</th></tr></thead>
<tbody>{casi}</tbody></table></div>
<h2>Campi sbagliati: {len(sbagliati)}</h2>
<div class="scorri"><table class="fitta"><thead><tr><th>Pratica</th><th>Documento</th><th>Campo</th><th>Letto</th><th>Giusto</th>
<th>Fermato o vuoto</th></tr></thead><tbody>{campi or '<tr><td colspan="6">Nessuno.</td></tr>'}</tbody></table></div>
</body></html>
"""


def principale(argomenti=None, dormi=time.sleep) -> int:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    a.add_argument("--base-url", required=True)
    a.add_argument("--modello", required=True)
    a.add_argument("--insieme", type=int, default=3, help="documenti letti insieme (3)")
    a.add_argument("--attesa", type=float, default=180, help="secondi massimi per una risposta (180)")
    a.add_argument("--riprove", type=int, default=5, help="riprove se il servizio e' occupato o cade (5)")
    a.add_argument("--max-token", type=int, default=8000, help="token massimi per risposta, ragionamento compreso (8000)")
    a.add_argument("--extra", type=json.loads, default={}, metavar="JSON",
                   help='''campi in piu' nella richiesta, per esempio '{"chat_template_kwargs": {"enable_thinking": false}}' ''')
    a.add_argument("--prezzi", type=float, nargs=2, metavar=("ENTRATA", "USCITA"), help="prezzo per milione di token")
    a.add_argument("--cartella", type=Path, help="dove salvare")
    a.add_argument("--solo-prova", action="store_true", help="solo la lettura di prova")
    o = a.parse_args(argomenti)
    chiave = os.environ.get("MODELLO_CHIAVE", "").strip()
    url = o.base_url.rstrip("/")
    try:
        controlla_indirizzo(url)
        if chiave and chiave in json.dumps([url, o.modello, o.extra, str(o.cartella)], ensure_ascii=False):
            raise Fermo("La chiave va solo in MODELLO_CHIAVE, non fra gli argomenti.")
        extra = {"max_tokens": o.max_token, **o.extra}
        uscita = o.cartella or RADICE / "prove" / "risultati" / "confronto" / re.sub(r"[^\w.-]+", "-", o.modello).strip("-.")
        ricetta = ISTRUZIONI + NUMERO_ORDINE + MIA_AZIENDA + json.dumps(Documento.model_json_schema())
        imp = {"base_url": url, "modello": o.modello, "extra": extra, "istruzioni": hashlib.sha256(ricetta.encode()).hexdigest()[:20]}
        salvate = uscita / "impostazioni.json"
        vecchie = json.loads(salvate.read_text("utf-8")) if salvate.exists() else None
        if vecchie and not o.solo_prova and any(vecchie[k] != imp[k] for k in imp):
            raise Fermo(f"In {uscita} c'e' una prova con altre impostazioni: usare --cartella per non mescolarle.")

        def crea(formati):
            return MotoreApi(url, o.modello, chiave, o.attesa, o.riprove, extra, formati, dormi)

        print(f"Modello {o.modello}, chiave {'presente' if chiave else 'assente'}.", flush=True)
        formati = lettura_di_prova(crea).formati
        if o.solo_prova:
            return 0
        uscita.mkdir(parents=True, exist_ok=True)
        imp |= {"formato": formati[0], "iniziata": (vecchie or {}).get("iniziata") or datetime.now().astimezone().isoformat(timespec="seconds")}
        scrivi(salvate, imp, chiave)
        inizio = time.perf_counter()
        finito = leggi_tutti(crea, formati, uscita / "grezzi", o.insieme, chiave)
        print(f"Letture finite in {(time.perf_counter() - inizio) / 60:.1f} minuti.")
        nuovo, uguale_programma, prima = riassumi({g: uscita / "grezzi" / g for g in GRUPPI}), haiku(1), haiku(2)
        scrivi(uscita / "misure.json", {"impostazioni": imp, **nuovo, "haiku_stesso_programma": uguale_programma["totale"],
                                       "haiku_prima_lettura": prima["totale"]}, chiave)
        scrivi(uscita / "pagina.html", pagina(imp, nuovo, uguale_programma, prima, o.prezzi), chiave)
        print(json.dumps(nuovo["totale"], ensure_ascii=False, indent=1))
        print(f"Pagina: {uscita / 'pagina.html'}")
        if not finito or nuovo["totale"]["documenti_mancanti"] or nuovo["totale"]["persi_per_il_servizio"]:
            raise Fermo("Prova INCOMPLETA per colpa del servizio. Lo stesso comando riprende da qui.")
        return 0
    except Fermo as e:
        print(pulisci(str(e), chiave), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(principale())
