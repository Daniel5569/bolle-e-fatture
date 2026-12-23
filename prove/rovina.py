"""Dal foglio pulito (HTML) a una foto brutta. Ogni danno ha una misura e un seme fisso: si rifa' uguale."""
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

LARGO, ALTO = 1240, 1754  # A4 a 150 punti per pollice


def fogli(pagine_html, segnati=None):
    """[html] -> [immagine]. segnati: lista che riceve, per pagina, i rettangoli degli elementi class=segnato. Usa Chrome gia' installato, senza rete."""
    from playwright.sync_api import sync_playwright
    out = []
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        pag = b.new_page(viewport={"width": LARGO, "height": ALTO})
        for h in pagine_html:
            pag.set_content(h)
            troppo = pag.evaluate("document.documentElement.scrollHeight")
            assert troppo <= ALTO, f"il foglio esce dalla pagina: {troppo}"
            if segnati is not None:
                segnati.append(pag.evaluate("[...document.querySelectorAll('.segnato')].map(e=>{const r=e.getBoundingClientRect();"
                                            "return [r.x,r.y,r.width,r.height]})"))
            out.append(cv2.imdecode(np.frombuffer(pag.screenshot(), np.uint8), cv2.IMREAD_COLOR))
        b.close()
    return out


def _incolla(im, strato, x, y, gradi, forza):
    """strato: immagine PIL RGBA, moltiplicata sul foglio come inchiostro."""
    s = strato.rotate(gradi, expand=True, resample=Image.BICUBIC)
    base = Image.fromarray(cv2.cvtColor(im, cv2.COLOR_BGR2RGB))
    bianco = Image.new("RGB", base.size, "white")
    alfa = s.getchannel("A").point(lambda a: int(a * forza))
    bianco.paste(s.convert("RGB"), (x, y), alfa)
    r = np.asarray(base).astype(np.float32) * np.asarray(bianco) / 255
    return cv2.cvtColor(r.astype(np.uint8), cv2.COLOR_RGB2BGR)


def timbro(im, testo, x, y, gradi=12, forza=.75, colore=(170, 30, 40)):
    f = ImageFont.truetype("arialbd.ttf", 46)
    righe = testo.split("\n")
    w = int(max(f.getlength(r) for r in righe)) + 50
    s = Image.new("RGBA", (w, 58 * len(righe) + 34), (0, 0, 0, 0))
    d = ImageDraw.Draw(s)
    d.rounded_rectangle((3, 3, w - 4, s.height - 4), 14, outline=colore + (255,), width=6)
    for i, r in enumerate(righe):
        d.text((w / 2, 18 + 58 * i), r, font=f, fill=colore + (255,), anchor="ma")
    return _incolla(im, s, x, y, gradi, forza)


def penna(im, testo, x, y, corpo=46, gradi=3, colore=(25, 45, 140), carattere="segoesc.ttf"):
    f = ImageFont.truetype(carattere, corpo)
    s = Image.new("RGBA", (int(f.getlength(testo)) + 30, corpo * 2), (0, 0, 0, 0))
    ImageDraw.Draw(s).text((10, 5), testo, font=f, fill=colore + (255,))
    return _incolla(im, s, x, y, gradi, .92)


def piega(im, y, forza=.35, scarto=5):
    """Una piega orizzontale: ombra, riga chiara e il foglio che si sposta di qualche punto."""
    out = im.copy()
    out[y:] = np.roll(im[y:], scarto, axis=1)
    r = np.arange(im.shape[0], dtype=np.float32)
    ombra = 1 - forza * np.exp(-np.clip(r - y, 0, None) / 28) * (r >= y)
    out = out.astype(np.float32) * ombra[:, None, None]
    out[y - 2:y + 1] = out[y - 2:y + 1] * .4 + 150
    return np.clip(out, 0, 255).astype(np.uint8)


def macchia(im, x, y, raggio, forza=.8, colore=(40, 70, 100)):
    """Una macchia (BGR). Con forza vicina a 1 copre del tutto quello che c'e' sotto."""
    m = np.zeros(im.shape[:2], np.float32)
    cv2.ellipse(m, (x, y), (raggio, int(raggio * .7)), 20, 0, 360, 1, -1)
    m = cv2.GaussianBlur(m, (0, 0), max(1.5, raggio / 12))[..., None] * forza
    return (im * (1 - m) + np.array(colore, np.float32) * m).astype(np.uint8)


def ombra(im, forza=.45, angolo=35):
    h, w = im.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    a = np.deg2rad(angolo)
    t = (xx / w - .5) * np.cos(a) + (yy / h - .5) * np.sin(a)
    m = 1 - forza / (1 + np.exp(-t * 14))
    return (im * m[..., None]).astype(np.uint8)


def storta(im, gradi=4, prospettiva=.05, seme=1):
    """Il foglio fotografato di sbieco su un tavolo."""
    g = np.random.default_rng(seme)
    h, w = im.shape[:2]
    H, W = int(h * 1.12), int(w * 1.16)
    tavolo = np.full((H, W, 3), (62, 84, 110), np.float32)
    venature = cv2.GaussianBlur(g.normal(0, 60, (H, W)).astype(np.float32), (0, 0), sigmaX=60, sigmaY=1.2)
    tavolo = np.clip(tavolo + venature[..., None] * 3, 0, 255).astype(np.uint8)
    angoli = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    c, s = np.cos(np.deg2rad(gradi)), np.sin(np.deg2rad(gradi))
    centro = angoli - [w / 2, h / 2]
    girati = centro @ np.float32([[c, s], [-s, c]]) * .97 + [W / 2, H / 2]
    girati += g.uniform(-prospettiva, prospettiva, (4, 2)) * w * .6
    M = cv2.getPerspectiveTransform(angoli, np.float32(girati))
    f = cv2.warpPerspective(im, M, (W, H), flags=cv2.INTER_CUBIC)
    m = cv2.warpPerspective(np.full((h, w), 255, np.uint8), M, (W, H))[..., None] / 255
    return (f * m + tavolo * (1 - m)).astype(np.uint8)


def sfoca(im, sigma):
    return cv2.GaussianBlur(im, (0, 0), sigma)


def rumore(im, sigma, seme=1):
    n = np.random.default_rng(seme).normal(0, sigma, im.shape)
    return np.clip(im + n, 0, 255).astype(np.uint8)


def invecchia(im, colore=(200, 228, 240), inchiostro=.12):
    """Carta ingiallita (BGR) e inchiostro schiarito."""
    v = im.astype(np.float32) / 255 * (1 - inchiostro) + inchiostro
    return (v * np.array(colore, np.float32)).astype(np.uint8)


def salva(im, dove, qualita=80):
    ok, b = cv2.imencode(dove.suffix, im, [cv2.IMWRITE_JPEG_QUALITY, qualita] if dove.suffix == ".jpg" else [])
    dove.write_bytes(b.tobytes())


def salva_pdf(immagini, dove):
    """Una scansione: PDF con dentro solo immagini, nessun testo."""
    pagine = [Image.fromarray(cv2.cvtColor(i, cv2.COLOR_BGR2GRAY)) for i in immagini]
    pagine[0].save(dove, "PDF", save_all=True, append_images=pagine[1:], resolution=150, quality=70)
