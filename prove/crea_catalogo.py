"""Dieci pagine fotografate di un catalogo di ricambi per moto degli anni '80. Tutto inventato: marca, modelli,
codici, misure, anni. La soluzione nasce qui, prima della prova.

  python prove/crea_catalogo.py          crea dati/catalogo e dati/soluzioni-catalogo.json
  python prove/crea_catalogo.py prova X  crea in X due pagine di collaudo, che non contano nella misura

Quattro impaginazioni: tabella, anno nel titolo del gruppo, virgolette "come sopra", schede su due colonne.
Tre valori sono coperti da una macchia: li' la risposta giusta e' "non letto". Tre articoli non hanno l'anno.
"""
import html
import json
import random
import shutil
import sys
from pathlib import Path

import rovina as R
from crea_pratiche import RADICE

MARCA = "BREZZALTA"
# titolo, prefisso dei codici, [(nome, misure)], impaginazione, danni
PAGINE = [
 ("Motore: pistoni e fasce", "11", [
  ("Pistone completo", "Ø 52,40 mm"), ("Pistone completo 1ª maggiorazione", "Ø 52,60 mm"),
  ("Pistone completo 2ª maggiorazione", "Ø 52,80 mm"), ("Serie fasce elastiche", "Ø 52,40x1,5"),
  ("Fascia raschiaolio", "Ø 52,40x3,0"), ("Spinotto pistone", "15x44 mm"), ("Fermo spinotto", "Ø 16x1,2"),
  ("Gabbia a rulli biella", "15x19x20"), ("Biella completa", "L 104,5 mm"), ("Asse di accoppiamento", "20x52 mm"),
  ("Guarnizione testa", "Ø 54x0,8"), ("Guarnizione base cilindro", "sp. 0,5 mm")], "tabella", [("storta", 2, .02, 21), ("ombra", .35, 180)]),
 ("Motore: cuscinetti e paraolio", "12", [
  ("Cuscinetto di banco destro", "25x52x15"), ("Cuscinetto di banco sinistro", "25x62x17"),
  ("Cuscinetto albero primario", "17x40x12"), ("Cuscinetto albero secondario", "20x47x14"),
  ("Paraolio volano", "28x42x7"), ("Paraolio frizione", "28x47x7"), ("Paraolio pignone", "30x40x7"),
  ("Paraolio leva cambio", "12x19x5"), ("Paraolio messa in moto", "16x24x7"), ("Anello di tenuta", "Ø 34x2,5"),
  ("Rondella di rasamento", "20,2x32x0,5"), ("Distanziale pignone", "20x28x11,5")], "gruppi", [("sfoca", 1.0), ("ombra", .4, 0)]),
 ("Frizione", "14", [
  ("Disco conduttore guarnito", "Ø 118x3,2"), ("Disco condotto", "Ø 116x1,5"), ("Serie dischi completa", "6+5 dischi"),
  ("Molla frizione", "Ø 16x32,5"), ("Molla frizione rinforzata", "Ø 16x34,0"), ("Campana frizione", "61 denti"),
  ("Mozzo frizione", "16 scanalature"), ("Asta di spinta", "Ø 6x148"), ("Sfera asta di spinta", "Ø 5,5 mm"),
  ("Piatto spingidisco", "Ø 112 mm"), ("Dado mozzo", "M16x1"), ("Cavo frizione", "L 1080 mm")], "virgolette", [("piega", 760, .3, 4), ("storta", -2, .02, 22)]),
 ("Trasmissione", "21", [
  ("Pignone catena", "13 denti"), ("Pignone catena", "14 denti"), ("Pignone catena", "15 denti"),
  ("Corona posteriore", "44 denti"), ("Corona posteriore", "46 denti"), ("Corona posteriore", "48 denti"),
  ("Catena", "428 118 maglie"), ("Catena rinforzata", "428 122 maglie"), ("Giunto catena", "428"),
  ("Pattino forcellone", "L 210 mm"), ("Tendicatena destro", "M8x62"), ("Tendicatena sinistro", "M8x62"),
  ("Parastrappi", "Ø 38x24")], "schede", [("ombra", .4, 0)]),
 ("Carburatore e aspirazione", "23", [
  ("Carburatore completo", "Ø 24 mm"), ("Carburatore completo", "Ø 26 mm"), ("Getto massimo", "105"),
  ("Getto massimo", "108"), ("Getto minimo", "45"), ("Spillo conico", "Ø 2,5 E10"), ("Valvola gas", "taglio 40"),
  ("Galleggiante", "6,5 g"), ("Guarnizione vaschetta", "sp. 1,0 mm"), ("Collettore aspirazione", "Ø 28x55"),
  ("Fascetta collettore", "32-50 mm"), ("Filtro aria in spugna", "180x90x25"), ("Lamella aspirazione", "sp. 0,35 mm")], "tabella", [("sfoca", 1.4), ("storta", 3, .03, 23)]),
 ("Impianto elettrico", "31", [
  ("Candela", "14x1,25x19"), ("Cappuccio candela", "5 kohm"), ("Bobina alta tensione", "12V"),
  ("Centralina accensione", "6 poli"), ("Regolatore di tensione", "12V 150W"), ("Lampada faro", "12V 35/35W"),
  ("Lampada posizione", "12V 4W"), ("Lampada stop", "12V 21/5W"), ("Intermittenza", "12V 2x10W"),
  ("Interruttore stop", "M10x1"), ("Batteria", "12V 5Ah"), ("Fusibile", "15A")], "gruppi", [("storta", -3, .03, 24), ("rumore", 9)]),
 ("Freni", "41", [
  ("Disco freno anteriore", "Ø 240x4,0"), ("Disco freno posteriore", "Ø 220x4,0"), ("Pastiglie anteriori", "61x42x9,5"),
  ("Pastiglie posteriori", "52x40x8,0"), ("Ganasce freno", "Ø 130x28"), ("Molla ganasce", "L 47 mm"),
  ("Pompa freno anteriore", "Ø 12,7 mm"), ("Tubo freno anteriore", "L 890 mm"), ("Tubo freno posteriore", "L 470 mm"),
  ("Pistoncino pinza", "Ø 30x26"), ("Serie guarnizioni pinza", "Ø 30 mm"), ("Vite di spurgo", "M8x1,25"),
  ("Cavo freno anteriore", "L 1145 mm")], "virgolette", [("ombra", .55, 40), ("sfoca", 1.1)]),
 ("Sospensioni e sterzo", "44", [
  ("Stelo forcella", "Ø 35x580"), ("Paraolio forcella", "35x47x10"), ("Raschiapolvere forcella", "35x48x13"),
  ("Molla forcella", "L 412 mm"), ("Ammortizzatore", "int. 330 mm"), ("Ammortizzatore a gas", "int. 340 mm"),
  ("Boccola forcellone", "18x24x30"), ("Perno forcellone", "M14x245"), ("Serie sterzo", "30x48x12"),
  ("Manubrio", "Ø 22x760"), ("Manopola destra", "Ø 24x118"), ("Manopola sinistra", "Ø 22x118")], "schede", [("storta", 2, .02, 25), ("rumore", 8)]),
 ("Ruote", "46", [
  ("Cerchio anteriore", "1,60x21"), ("Cerchio posteriore", "2,15x18"), ("Raggio anteriore", "3,5x232"),
  ("Raggio posteriore", "4x198"), ("Nippolo raggio", "M4x12"), ("Camera d'aria anteriore", "2,75-21"),
  ("Camera d'aria posteriore", "4,10-18"), ("Cuscinetto ruota anteriore", "12x37x12"),
  ("Cuscinetto ruota posteriore", "15x42x13"), ("Paraolio ruota", "22x37x7"), ("Perno ruota anteriore", "M12x212"),
  ("Perno ruota posteriore", "M14x258"), ("Rinvio contachilometri", "18 denti")], "tabella", [("piega", 900, .4, 6), ("ombra", .5, 200)]),
 ("Carrozzeria e minuteria", "52", [
  ("Serbatoio", "9,5 litri"), ("Tappo serbatoio", "Ø 60 mm"), ("Rubinetto benzina", "M14x1"), ("Sella biposto", "L 640 mm"),
  ("Parafango anteriore", "L 720 mm"), ("Fianchetto destro", "310x240"), ("Fianchetto sinistro", "310x240"),
  ("Specchio retrovisore", "M8x1,25"), ("Vite fissaggio fianchetto", "M6x16"), ("Gommino antivibrante", "Ø 18x10"),
  ("Serie viti carter", "M6 14 pezzi"), ("Decalcomania serbatoio", "280x65")], "gruppi", [("storta", 4, .04, 26), ("sfoca", 1.3), ("ombra", .4, 90)]),
]
MACCHIE = {(1, 5): "misure", (4, 7): "misure", (8, 3): "anno"}   # (pagina, articolo) da 0: valore coperto
SENZA_ANNO = {(0, 9), (4, 11), (8, 12)}                          # nelle tabelle, un trattino
COLLAUDO = [("Attrezzi di collaudo", "91", [("Chiave di collaudo", "13 mm"), ("Estrattore di collaudo", "M20x1,5"),
             ("Calibro di collaudo", "0-150 mm"), ("Spina di collaudo", "Ø 7x33"), ("Leva di collaudo", "L 300 mm")],
             s, d) for s, d in (("virgolette", [("storta", 3, .03, 1), ("sfoca", 1.2)]), ("schede", [("ombra", .5, 30)]))]


def articoli(k, prefisso, voci, stile, seme):
    """Codici e anni: numeri vicini fra loro, e qualche variante con la lettera, come nei cataloghi veri."""
    g = random.Random(seme + k)
    n, anno, out = g.randrange(100, 700), g.randrange(1980, 1986), []
    for i, (nome, misure) in enumerate(voci):
        lettera = i and g.random() < .25
        if not lettera:
            n += g.choice((1, 2, 3, 10))
        prec = out[-1]["codice"].split("/")[0] if out else ""
        base = f"{prefisso}.{n:04d}"
        # variante: stesso numero dell'articolo prima, con una lettera
        codice = f"{base}/{chr(65 + sum(a['codice'].startswith(base) for a in out))}" if lettera and prec == base else base
        if stile == "tabella" or stile == "schede" or i in (0, 4, 8):
            anno = g.randrange(1980, 1988)
            fine = anno + g.randrange(1, 4)
            scritto = f"{anno}-{fine % 100}" if g.random() < .6 else str(anno)
        out.append({"codice": codice, "nome": nome, "misure": misure, "anno": scritto})
    return out


def pagina_html(numero, titolo, righe, stile, k):
    e = html.escape

    def cella(i, campo, testo=None):
        c = " class=segnato" if MACCHIE.get((k, i)) == campo else ""
        return f"<span{c}>{e(testo if testo is not None else righe[i][campo] or '—')}</span>"

    if stile == "schede":
        corpo = "<div class=due>" + "".join(
            f"<div class=scheda><b>{cella(i, 'codice')}</b><br>{cella(i, 'nome')}<br><i>{cella(i, 'misure')}</i>"
            f"<small>anno {cella(i, 'anno')}</small></div>" for i in range(len(righe))) + "</div>"
    else:
        col = ["codice", "nome", "misure"] + ([] if stile == "gruppi" else ["anno"])
        corpo, prima = "<table><tr>" + "".join(f"<th>{ {'codice': 'N. codice', 'nome': 'Denominazione'}.get(c, c.capitalize())}" for c in col), None
        for i, r in enumerate(righe):
            if stile == "gruppi" and r["anno"] != prima:
                corpo += f"<tr><td colspan=3 class=gruppo>Modelli {r['anno']}"
            uguale = stile == "virgolette" and r["anno"] == prima
            corpo += "<tr>" + "".join(f"<td>{cella(i, c, '″' if c == 'anno' and uguale else None)}" for c in col)
            prima = r["anno"]
        corpo += "</table>"
    cerchi = "".join(f"<circle cx=120 cy=75 r={r} />" for r in (68, 50, 47, 20, 12)) + "".join(
        f"<line x1={x} y1=75 x2={x + 60} y2=75 stroke-dasharray='12 5 3 5' />" for x in (30, 150))
    return f"""<!doctype html><meta charset=utf-8><style>body{{margin:0;padding:70px 95px;font:23px/1.35 "Times New Roman";color:#111}}
header{{display:flex;justify-content:space-between;border-bottom:4px solid #111;padding-bottom:8px;font-weight:bold;letter-spacing:3px}}
h1{{font:bold 34px Arial;margin:22px 0}}svg{{float:right;fill:none;stroke:#222;stroke-width:2}}
table{{clear:both;border-collapse:collapse;width:100%}}th{{text-align:left;border-bottom:2px solid #111;font:bold 20px Arial;padding:8px 6px}}
td{{padding:10px 6px;border-bottom:1px solid #999;white-space:nowrap}}.gruppo{{font:bold 22px Arial;padding-top:26px;background:#eee}}
.due{{clear:both;columns:2;column-gap:50px}}.scheda{{break-inside:avoid;border-bottom:1px solid #777;padding:14px 4px}}small{{float:right;font-size:20px}}
footer{{position:absolute;bottom:50px;left:0;right:0;text-align:center;font-size:24px}}</style>
<header><span>{MARCA} 125 CRINALE</span><span>CATALOGO RICAMBI ED. 1988</span></header>
<svg width=240 height=150>{cerchi}</svg><h1>{e(titolo)}</h1>{corpo}<footer>— {numero} —</footer>"""


def crea(pagine, foto, soluzione, prima, seme, vera):
    shutil.rmtree(foto, ignore_errors=True)
    foto.mkdir(parents=True)
    tutto, fogli, segnati = [], [], []
    for k, (titolo, prefisso, voci, stile, _) in enumerate(pagine):
        k = k if vera else -1
        righe = articoli(k, prefisso, voci, stile, seme + len(tutto) * (not vera))
        for i, r in enumerate(righe):
            if (k, i) in SENZA_ANNO:
                r["anno"] = None
        fogli.append(pagina_html(prima + len(tutto), titolo, righe, stile, k))
        for i, r in enumerate(righe):
            if (k, i) in MACCHIE:
                r["coperto"], r[MACCHIE[k, i]] = MACCHIE[k, i], None
        tutto.append({"foto": f"pag-{prima + len(tutto)}.jpg", "pagina": str(prima + len(tutto)), "impaginazione": stile,
                      "articoli": righe})
    for im, p, rett, (*_, danni) in zip(R.fogli(fogli, segnati), tutto, segnati, pagine):
        im = R.invecchia(im)
        for x, y, w, h in rett:
            im = R.macchia(im, int(x + w / 2), int(y + h / 2), int(w / 2 + 34), .995)
        for nome, *misure in [*danni, ("rumore", 5)]:
            im = getattr(R, nome)(im, *misure)
        R.salva(im, foto / p["foto"], 78)
    soluzione.write_text(json.dumps(tutto, ensure_ascii=False, indent=1) + "\n", "utf-8", newline="\n")
    codici = [a["codice"] for p in tutto for a in p["articoli"]]
    assert len(set(codici)) == len(codici)
    print(len(tutto), "pagine,", len(codici), "articoli")


if __name__ == "__main__":
    if sys.argv[1:2] == ["prova"]:
        crea(COLLAUDO, Path(sys.argv[2]) / "foto", Path(sys.argv[2]) / "soluzione.json", 90, 500, False)
    else:
        crea(PAGINE, RADICE / "dati" / "catalogo", RADICE / "dati" / "soluzioni-catalogo.json", 31, 1980, True)
