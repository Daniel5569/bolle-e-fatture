"""Manda una pratica al webhook di n8n, aspetta la mail, apre il link scelto, controlla il registro.
uso: prova_flusso.py <cartella pratica> <approva|rifiuta>"""
import email, json, os, re, sys, time, urllib.request
from email import policy
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")
PROG = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(PROG))
from bolle.estrai import leggi_percorso
CAS = Path(os.environ["CARTELLA_POSTA"])  # dove posta_finta.py salva le mail
def chiama(url, corpo=None):
    r = urllib.request.Request(url, json.dumps(corpo).encode() if corpo else None, {"content-type": "application/json", "user-agent": "Mozilla/5.0 prova"})
    with urllib.request.urlopen(r, timeout=60) as x: return x.status, x.read().decode()
c, scelta = next(PROG.glob(f"dati/pratiche*/{sys.argv[1]}*")), sys.argv[2]
prima = set(CAS.glob("*.eml"))
testi = {p.stem: leggi_percorso(p) for p in c.iterdir() if p.stem in ("ordine", "ddt", "fattura")}
print("webhook:", chiama("http://127.0.0.1:5690/webhook/bolle-e-fatture", {"nome": (c/"nome.txt").read_text("utf-8").strip(), **testi}))
for _ in range(90):
    nuove = set(CAS.glob("*.eml")) - prima
    if nuove: break
    time.sleep(.5)
else: sys.exit("NESSUNA MAIL")
time.sleep(1); f = nuove.pop()
m = email.message_from_bytes(f.read_bytes(), policy=policy.default)
print("MAIL", f.name, "| da", m["from"], "| a", m["to"], "| oggetto:", m["subject"])
h = m.get_body(("html",)).get_content()
link = [(re.sub(r"<[^>]+>|\s+", " ", t).strip(), u.replace("&amp;", "&")) for u, t in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', h, re.S)]
print(re.sub(r"\n\s*\n+", "\n", re.sub(r"<style.*?</style>|<[^>]+>", "", re.sub(r"<br\s*/?>", "\n", h), flags=re.S)).strip())
print("LINK:", [(t, re.sub(r"signature=\w+", "signature=...", u)) for t, u in link])
id_ = int(re.search(r"Pratica (\d+)", m["subject"])[1])
stato = lambda: json.loads(chiama(f"http://127.0.0.1:8020/api/pratiche/{id_}")[1])
p = stato(); print("PRIMA del clic:", p["stato"], "registro:", len(p["registro"]))
u = next(u for t, u in link if t.lower() == scelta)
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    # Edge senza finestra si presenta come "HeadlessChrome", che n8n scarta come robot: si usa la firma di Edge normale.
    b = pw.chromium.launch(channel="msedge"); g = b.new_page(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36 Edg/159.0.0.0")
    r = g.goto(u); g.wait_for_timeout(800); print("CLIC", scelta, r.status, repr(g.inner_text("body")[:200]))
    g2 = b.new_page(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/159.0.0.0 Safari/537.36"); r = g2.goto(u); g2.wait_for_timeout(500); print("SECONDO CLIC", r.status, repr(g2.inner_text("body")[:200])); b.close()
for _ in range(20):
    p = stato()
    if p["registro"]: break
    time.sleep(.5)
print("DOPO il clic:", p["stato"], json.dumps([{k: r[k] for k in ("quando","chi","azione","prima","dopo","nota")} for r in p["registro"]], ensure_ascii=False))
