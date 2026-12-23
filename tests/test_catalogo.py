"""Catalogo fotografato: il confronto fra le due letture e le uscite. Nessun modello."""
import json
from pathlib import Path

from openpyxl import load_workbook

from bolle.catalogo import Pagina, componi, confronta, scrivi

TESTO = """CATALOGO ED. 1988
Modelli 1982-84
11.0120 | Pistone | Ø 52,40 mm
11.0120/B | Pistone maggiorato | Ø 52,60 mm
11.0125 | Spinotto | 15x44 mm | 1986
11.0126 | Gabbia | 15x19x20 | "
11.0130 | Biella | [?] | —
— 31 —"""
RIGHE = [("11.0120", "Pistone", "ø 52,40 mm", "1982-84"), ("11.0120/B", "Pistone maggiorato", "Ø 52,60 mm", "1982-84"),
         ("11.0125", "Spinotto", "15×44 mm", "1986"), ("11.0126", "Gabbia", "15x19x20", "1986"),
         ("11.0130", "Biella", None, None)]


def pagina(righe, numero="31"):
    return Pagina(pagina=numero, articoli=[dict(zip(("codice", "nome", "misure", "anno"), r)) for r in righe])


def dubbi(e):
    return [(i, c) for i, a in enumerate(e["articoli"]) for c, x in a.items() if x["stato"] != "ok"]


def test_letture_uguali_e_anno_dal_titolo_o_da_sopra():
    e = confronta(pagina(RIGHE), TESTO)
    assert dubbi(e) == [(4, "misure"), (4, "anno")] and e["pagina"]["stato"] == "ok" and e["saltati"] == []


def test_ordine_diverso_non_conta():
    assert len(dubbi(confronta(pagina(RIGHE[::-1]), TESTO))) == 2


def test_codice_senza_la_lettera_non_passa():
    righe = [RIGHE[0], ("11.0120", *RIGHE[1][1:]), *RIGHE[2:]]
    e = confronta(pagina(righe), TESTO)
    assert (1, "codice") in dubbi(e) and e["saltati"] == ["11.0120/B"]


def test_valori_diversi_e_anno_inventato():
    righe = [RIGHE[0][:2] + ("Ø 52,60 mm", "1988"), *RIGHE[1:4], ("11.0130", "Biella", "L 104", "1986")]
    assert dubbi(confronta(pagina(righe, "37"), TESTO)) == [(0, "misure"), (0, "anno"), (4, "misure"), (4, "anno")]
    assert confronta(pagina(righe, "37"), TESTO)["pagina"]["stato"] != "ok"


def test_articolo_saltato():
    assert confronta(pagina(RIGHE[:3]), TESTO)["saltati"] == ["11.0126", "11.0130"]


def test_uscite(tmp_path):
    (tmp_path / "a.jpg").write_bytes(b"x")
    righe = [("=1+1", "</script><b>", "x", "1986"), *RIGHE]
    p = componi({"a.jpg": {"grezzo": pagina(righe).model_dump_json(), "trascrizione": TESTO}})
    scrivi(p, tmp_path, tmp_path / "u", "nota")
    ws = load_workbook(tmp_path / "u" / "catalogo.xlsx")["Articoli"]
    assert ws.max_row == 7 and ws["A2"].data_type == "s" and ws["E3"].value == "31" and ws["F3"].hyperlink.target == "foto/a.jpg"
    assert ws["C3"].fill.fgColor.rgb != "00FFEAA3" and ws["C7"].fill.fgColor.rgb == "00FFEAA3"
    h = (tmp_path / "u" / "catalogo.html").read_text("utf-8")
    assert "</script><b>" not in h and "{{" not in h
    assert json.loads(h.split('type="application/json">')[1].split("</script>")[0])[0]["articoli"][1]["codice"] == "11.0120"


def test_scheda_trascritta_su_piu_righe():
    t = "21.01\nPignone\n13 denti\nanno 1984\n21.02\nCorona\n44 denti\nanno 1982\n— 31 —"
    righe = [("21.01", "Pignone", "13 denti", "1984"), ("21.02", "Corona", "44 denti", "1982")]
    assert dubbi(confronta(pagina(righe), t)) == []
    righe[0] = ("21.01", "Pignone", "44 denti", "1982")  # valori della scheda sotto: non devono passare
    assert dubbi(confronta(pagina(righe), t)) == [(0, "misure"), (0, "anno")]


def test_virgolette_sciolte_dal_codice_e_trattini_vuoti():
    righe = [*RIGHE[:3], RIGHE[3][:3] + ('"',), ("11.0130", "Biella", None, "—")]
    e = confronta(pagina(righe), TESTO)
    assert e["articoli"][3]["anno"]["valore"] == "1986" and dubbi(e) == [(4, "misure"), (4, "anno")]
    assert e["articoli"][4]["anno"]["valore"] is None


def test_misura_illeggibile_non_toglie_l_anno_del_gruppo():
    e = confronta(pagina([("12.01", "Paraolio", None, "1981")]), "Modelli 1981\n12.01 | Paraolio | [?]\n— 31 —")
    assert dubbi(e) == [(0, "misure")]
