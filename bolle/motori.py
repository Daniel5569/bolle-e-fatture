"""Il modello, intercambiabile da configurazione (variabile MOTORE).

  api      qualunque API compatibile OpenAI: MODELLO_URL, MODELLO_NOME, MODELLO_CHIAVE
  claude   riga di comando `claude -p`, solo per le prove: serve anche DOCUMENTI_INVENTATI=si
  esempi   nessun modello: rilegge le risposte vere registrate per le 12 pratiche di prova

Ogni motore ha `nome` e `chiedi(istruzioni, testo, schema, tipo, immagini) -> str`: JSON come testo,
oppure testo semplice se lo schema e' None. `immagini`: pagine JPEG, per foto e scansioni.
"""
import base64
import hashlib
import ipaddress
import json
import os
import shutil
import subprocess
import tempfile
import time
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

import httpx

RADICE = Path(__file__).resolve().parent.parent
REGISTRATE = RADICE / "prove" / "risultati" / "giro-2" / "risposte-registrate.json"


class ErroreMotore(Exception):
    """Il modello non ha risposto o non e' configurato."""


def impronta(tipo: str, testo: str) -> str:
    return hashlib.sha256(f"{tipo}\n{testo}".encode()).hexdigest()[:20]


class ErroreServizio(ErroreMotore):
    """Il servizio non ha risposto: non dice niente sulla bravura del modello. `definitivo`: riprovare non serve."""

    def __init__(self, messaggio, definitivo=False):
        super().__init__(messaggio)
        self.definitivo = definitivo


DA_RIPROVARE = {408, 429, 500, 502, 503, 504, 529}
FORMATI = ("json_schema", "json_object", "nessuno")


# (indirizzo, modello) che hanno rifiutato `temperature`. Vale finche' il programma resta acceso.
SENZA_TEMPERATURA = set()


def su_questo_computer(host) -> bool:
    try:
        return host == "localhost" or ipaddress.ip_address(host or "").is_loopback
    except ValueError:
        return False


def controlla_indirizzo(url: str):
    """I documenti viaggiano solo cifrati. In chiaro si parla solo con un modello su questo computer."""
    try:
        u = urlsplit(url)
        buono = u.scheme == "https" and u.hostname or u.scheme == "http" and su_questo_computer(u.hostname)
    except ValueError:
        buono = False
    if not buono:
        raise ErroreMotore("MODELLO_URL deve cominciare con https:// (http va bene solo per un modello su questo computer).")


@lru_cache
def _certificati():
    return httpx.create_ssl_context()  # caricarli a ogni documento costa piu' della richiesta


class MotoreApi:
    """riprove: quante volte riprovare se il servizio e' occupato o cade. extra: campi in piu' nella richiesta.

    Dopo `chiedi`, `ultimo` ha i consumi sommati di tutte le chiamate fatte da questo oggetto.
    """

    def __init__(self, url=None, modello=None, chiave=None, attesa=120.0, riprove=0, extra=None,
                 formati=FORMATI, dormi=time.sleep):
        self.url = (url or os.environ.get("MODELLO_URL", "")).rstrip("/")
        self.modello = modello or os.environ.get("MODELLO_NOME", "")
        self._chiave = chiave or os.environ.get("MODELLO_CHIAVE", "")
        self.attesa, self.riprove, self.extra, self.dormi = attesa, riprove, extra or {}, dormi
        self.formati = list(formati)  # il primo e' quello in uso; quelli rifiutati si tolgono
        if not self.url or not self.modello:
            raise ErroreMotore("Mancano MODELLO_URL e MODELLO_NOME.")
        controlla_indirizzo(self.url)
        self.nome = self.modello
        self.ultimo = {"modelli": [], "chiamate": 0, "riprove": 0, "secondi_attesa": 0.0, "secondi_risposta": 0.0,
                       "senza_consumi": 0, "uso": {"input_tokens": 0, "output_tokens": 0}, "ricevute": []}

    def chiedi(self, istruzioni, testo, schema, tipo=None, immagini=()):
        contenuto = testo if not immagini else [
            *({"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(i).decode()}}
              for i in immagini), {"type": "text", "text": testo}]
        corpo = {
            "model": self.modello, "temperature": 0,
            "messages": [{"role": "system", "content": istruzioni},
                         {"role": "user", "content": contenuto}],
            **self.extra,
        }
        if (self.url, self.modello) in SENZA_TEMPERATURA:
            corpo.pop("temperature", None)
        # In locale niente proxy: la richiesta in chiaro non deve uscire dal computer.
        with httpx.Client(timeout=self.attesa, verify=_certificati(), trust_env=self.url.startswith("https")) as c:
            while True:
                corpo.pop("response_format", None)
                formato = self.formati[0] if schema is not None else "nessuno"
                if formato == "json_schema":
                    corpo["response_format"] = {"type": "json_schema", "json_schema": {
                        "name": "documento", "strict": True, "schema": schema}}
                elif formato == "json_object":
                    corpo["response_format"] = {"type": "json_object"}
                r = self._manda(c, corpo)
                if r.status_code in (400, 422) and "temperature" in corpo and "temperature" in r.text.lower():
                    # I modelli che ragionano la rifiutano: si riprova senza, una volta, e per le prossime si sa gia'.
                    SENZA_TEMPERATURA.add((self.url, self.modello))
                    del corpo["temperature"]
                    continue
                if r.status_code in (400, 422) and schema is not None and len(self.formati) > 1:
                    # Alcuni server non conoscono json_schema, altri nemmeno json_object: si scende di un gradino.
                    # Lo schema e' comunque scritto nelle istruzioni e ricontrollato dopo.
                    self.formati.pop(0)
                    continue
                break
        if r.status_code != 200:
            raise ErroreServizio(f"Il server del modello ha risposto {r.status_code}.", definitivo=r.status_code < 500
                                 and r.status_code not in DA_RIPROVARE)
        busta = r.json()
        try:
            contenuto = busta["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as e:
            raise ErroreServizio("Risposta del server del modello non riconosciuta.") from e
        self._conta(busta, contenuto)
        # I modelli che ragionano a volte lasciano il ragionamento davanti alla risposta.
        contenuto = (contenuto or "").rsplit("</think>", 1)[-1].strip()
        if not contenuto:
            raise ErroreMotore("Il modello ha dato una risposta vuota.")
        return contenuto

    def _manda(self, c, corpo):
        """Una richiesta, ripetuta se il servizio e' occupato, cade o risponde qualcosa che non e' JSON."""
        intest = {"Authorization": f"Bearer {self._chiave}"} if self._chiave else {}
        for giro in range(self.riprove + 1):
            inizio, dopo = time.perf_counter(), None
            self.ultimo["chiamate"] += 1
            try:
                r = c.post(f"{self.url}/chat/completions", json=corpo, headers=intest)
                if r.status_code == 200:
                    r.json()
                if r.status_code not in DA_RIPROVARE:
                    self.ultimo["secondi_risposta"] += time.perf_counter() - inizio
                    return r
                errore = f"Il server del modello ha risposto {r.status_code}."
                dopo = r.headers.get("retry-after")
            except httpx.HTTPError as e:
                errore = f"Server del modello non raggiungibile ({type(e).__name__})."
            except ValueError:
                errore = "Risposta del server del modello non riconosciuta."
            if giro < self.riprove:
                pausa = min(float(dopo), 120.0) if (dopo or "").isdigit() else min(2.0 ** (giro + 1), 60.0)
                self.dormi(pausa)
                self.ultimo["riprove"] += 1
            self.ultimo["secondi_attesa"] += time.perf_counter() - inizio
        raise ErroreServizio(errore)

    def _conta(self, busta, contenuto):
        uso = busta.get("usage") or {}
        self.ultimo["uso"]["input_tokens"] += uso.get("prompt_tokens") or 0
        self.ultimo["uso"]["output_tokens"] += uso.get("completion_tokens") or 0
        self.ultimo["senza_consumi"] += not uso.get("prompt_tokens")
        self.ultimo["modelli"] = [str(busta.get("model") or self.modello)]
        self.ultimo["ricevute"].append(contenuto)


class MotoreClaude:
    def __init__(self, modello=None, attesa=120):
        self.modello = modello or os.environ.get("MODELLO_NOME") or "haiku"
        self.attesa = attesa
        self.eseguibile = shutil.which("claude")
        if not self.eseguibile:
            raise ErroreMotore("Comando `claude` non trovato.")
        self.nome = f"claude -p ({self.modello})"
        self.ultimo = {}

    def chiedi(self, istruzioni, testo, schema, tipo=None, immagini=()):
        # Nessuno strumento, nessuna impostazione personale, cartella vuota:
        # il modello vede solo le istruzioni e il documento.
        comando = [self.eseguibile, "-p", "--model", self.modello,
                   "--system-prompt", istruzioni, "--tools", "", "--setting-sources", "",
                   "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence"]
        if immagini:  # le immagini passano solo dal formato a messaggi
            comando += ["--input-format", "stream-json", "--output-format", "stream-json", "--verbose"]
            testo = json.dumps({"type": "user", "message": {"role": "user", "content": [
                *({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                               "data": base64.b64encode(i).decode()}} for i in immagini),
                {"type": "text", "text": testo}]}}) + "\n"
        else:
            comando += ["--output-format", "json"]
        with tempfile.TemporaryDirectory() as vuota:
            try:
                p = subprocess.run(comando, input=testo, capture_output=True, text=True,
                                   encoding="utf-8", timeout=self.attesa, cwd=vuota)
            except subprocess.TimeoutExpired as e:
                raise ErroreMotore("Il modello non ha risposto in tempo.") from e
        try:
            busta = json.loads(p.stdout) if not immagini else next(
                m for m in map(json.loads, p.stdout.splitlines()) if m.get("type") == "result")
        except (ValueError, StopIteration) as e:
            raise ErroreMotore(f"claude -p: uscita non leggibile (codice {p.returncode}).") from e
        if busta.get("is_error") or not busta.get("result"):
            raise ErroreMotore(f"claude -p: {str(busta.get('result'))[:200]}")
        self.ultimo = {"modelli": list(busta.get("modelUsage", {})), "uso": busta.get("usage", {})}
        return busta["result"]


class MotoreEsempi:
    """Non chiama nessun modello."""

    def __init__(self, file=REGISTRATE):
        dati = json.loads(Path(file).read_text("utf-8")) if Path(file).exists() else {}
        self.risposte = dati.get("risposte", {})
        self.nome = f"risposte registrate di {dati.get('modello', 'nessun modello')}"

    def chiedi(self, istruzioni, testo, schema, tipo=None, immagini=()):
        r = None if immagini else self.risposte.get(impronta(tipo, testo))
        if r is None:
            raise ErroreMotore("Senza un modello collegato si leggono solo le 12 pratiche di prova. "
                               "Per documenti nuovi imposta MOTORE=api oppure MOTORE=claude (vedi README).")
        return r


def crea_motore(nome=None):
    """Senza `nome` vale la configurazione: e' il programma in uso, che con `claude` si ferma. Le prove passano il nome."""
    if nome is None and os.environ.get("MOTORE") == "claude" and os.environ.get("DOCUMENTI_INVENTATI", "").lower() != "si":
        raise ErroreMotore("MOTORE=claude serve solo per le prove con documenti inventati: per quelli veri usa MOTORE=api. "
                           "Se i documenti sono inventati, imposta DOCUMENTI_INVENTATI=si.")
    nome = nome or os.environ.get("MOTORE", "esempi")
    tipi = {"api": MotoreApi, "claude": MotoreClaude, "esempi": MotoreEsempi}
    if nome not in tipi:
        raise ErroreMotore(f"MOTORE={nome!r} non esiste. Valori: {', '.join(tipi)}.")
    return tipi[nome]()
