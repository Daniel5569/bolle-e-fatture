"""Sconti in riga e più aliquote IVA. I casi sono stati scritti prima del codice."""
import pytest

from bolle.schema import Documento
from tests.casi import doc, esito, gravi, riga


def ordine(*righe, aliquota="22"):
    return doc("OA-1", list(righe), aliquota=aliquota)


def fattura(righe, imponibile, iva, totale, aliquota="22"):
    return doc("F-9", righe, imponibile, aliquota, iva, totale, ordine="OA-1")


# Ordine: 100 pezzi a 2,00 con sconto 10% -> netto 1,80
SCONTATO = riga("AB-100", "100", "2,00", sconto="10%")


def test_sconto_uguale_all_ordine_tutto_torna():
    r = esito(ordine=ordine(SCONTATO),
              fattura=fattura([riga("AB-100", "100", "2,00", "180,00", sconto="10%")], "180,00", "39,60", "219,60"))
    assert gravi(r) == [] and r["mail"] == ""


def test_sconto_ordinato_e_non_applicato():
    r = esito(ordine=ordine(SCONTATO), fattura=fattura([riga("AB-100", "100", "2,00", "200,00")], "200,00", "44,00", "244,00"))
    assert gravi(r) == [("prezzo", "errore", "20.00")] and "sconto 10%" in r["mail"]


def test_prezzo_netto_nell_ordine_e_listino_scontato_in_fattura():
    r = esito(ordine=ordine(riga("AB-100", "100", "1,80")),
              fattura=fattura([riga("AB-100", "100", "2,00", "180,00", sconto="10%")], "180,00", "39,60", "219,60"))
    assert gravi(r) == []


def test_sconti_in_cascata():
    # 10+5: 100 -> 90 -> 85,50
    r = esito(ordine=ordine(riga("AB-100", "2", "85,50")),
              fattura=fattura([riga("AB-100", "2", "100,00", "171,00", sconto="10+5")], "171,00", "37,62", "208,62"))
    assert gravi(r) == []


def test_importo_di_riga_che_ignora_lo_sconto_scritto():
    r = esito(ordine=ordine(SCONTATO),
              fattura=fattura([riga("AB-100", "100", "2,00", "200,00", sconto="10%")], "200,00", "44,00", "244,00"))
    assert gravi(r) == [("importo_riga", "errore", "20.00")]


def test_sconto_in_fattura_che_l_ordine_non_riporta_lo_guarda_una_persona():
    r = esito(ordine=ordine(riga("AB-100", "100", "2,00")),
              fattura=fattura([riga("AB-100", "100", "2,00", "180,00", sconto="10%")], "180,00", "39,60", "219,60"))
    assert gravi(r) == [("sconto_in_riga", "controllare", None)]


@pytest.mark.parametrize("sconto", ["2,00 €", "omaggio", "120%"])
def test_sconto_non_chiaro_nessun_euro_inventato(sconto):
    r = esito(ordine=ordine(SCONTATO),
              fattura=fattura([riga("AB-100", "100", "2,00", "180,00", sconto=sconto)], "180,00", "39,60", "219,60"))
    assert [(t, l) for t, l, _ in gravi(r)] == [("valore_non_verificato", "controllare")]


def test_quantita_in_piu_contata_al_prezzo_netto():
    r = esito(ordine=ordine(SCONTATO),
              fattura=fattura([riga("AB-100", "110", "2,00", "198,00", sconto="10%")], "198,00", "43,56", "241,56"))
    assert gravi(r) == [("quantita", "errore", "18.00")]


# ---- più aliquote ----
ORDINE_DUE = (riga("AB-100", "10", "10,00", iva="22"), riga("CD-200", "5", "8,00", iva="10"))
RIGHE_DUE = [riga("AB-100", "10", "10,00", "100,00", iva="22"), riga("CD-200", "5", "8,00", "40,00", iva="10")]


def test_due_aliquote_giuste():
    r = esito(ordine=ordine(*ORDINE_DUE, aliquota=None),
              fattura=fattura(RIGHE_DUE, "140,00", "26,00", "166,00", aliquota=None))
    assert gravi(r) == []


def test_due_aliquote_imposta_sbagliata():
    r = esito(ordine=ordine(*ORDINE_DUE, aliquota=None),
              fattura=fattura(RIGHE_DUE, "140,00", "30,80", "170,80", aliquota=None))
    assert gravi(r) == [("iva", "errore", "4.80")]


def test_aliquota_di_una_riga_diversa_dall_ordine():
    righe = [RIGHE_DUE[0], riga("CD-200", "5", "8,00", "40,00", iva="22")]
    r = esito(ordine=ordine(*ORDINE_DUE, aliquota=None), fattura=fattura(righe, "140,00", "30,80", "170,80", aliquota=None))
    assert gravi(r) == [("iva_riga", "errore", "4.80")]


def test_ordine_con_una_sola_aliquota_la_differenza_la_guarda_una_persona():
    r = esito(ordine=ordine(riga("AB-100", "10", "10,00"), riga("CD-200", "5", "8,00")),
              fattura=fattura(RIGHE_DUE, "140,00", "26,00", "166,00", aliquota=None))
    assert gravi(r) == [("iva_riga", "controllare", None)]


def test_aliquota_manca_su_una_riga_il_conto_non_si_fa():
    righe = [RIGHE_DUE[0], RIGHE_DUE[1], riga("EF-300", "1", "1,00", "1,00")]
    r = esito(fattura=doc("F-9", righe, "141,00", None, "26,22", "167,22"))
    assert ("iva_non_controllabile", "controllare", None) in gravi(r)


def test_aliquota_di_testata_copiata_su_ogni_riga_non_fa_falsi_allarmi():
    testo, campi = fattura([riga("AB-100", "10", "10,00", "100,00")], "100,00", "22,00", "122,00")
    campi = {**campi, "righe": [{**campi["righe"][0], "aliquota_iva": "22"}]}
    r = esito(ordine=ordine(riga("AB-100", "10", "10,00")), fattura=(testo, campi))
    assert gravi(r) == []


def test_le_risposte_vecchie_senza_i_campi_nuovi_si_leggono_ancora():
    vecchia = {k: None for k in ("fornitore", "numero", "data", "riferimento_ordine", "imponibile", "aliquota_iva",
                                 "iva", "totale")}
    vecchia["righe"] = [{k: None for k in ("codice", "descrizione", "quantita", "prezzo_unitario", "importo")}]
    d = Documento.model_validate(vecchia)
    assert d.righe[0].sconto is None and d.riferimento_fattura is None
    riga_schema = Documento.model_json_schema()["$defs"]["Riga"]
    assert set(riga_schema["required"]) == set(riga_schema["properties"])  # lo vuole la modalità "strict"
