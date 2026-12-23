"""Crea le 8 pratiche con la fattura elettronica: python prove/crea_fatture_xml.py

Tutto inventato: aziende, prezzi, partite IVA a zero. Ordine e DDT sono quelli di pratiche gia' esistenti, copiati uguali.
Le soluzioni in dati/soluzioni-xml/ sono scritte a mano, prima del programma che legge gli XML: questo file non le tocca.
La 52 e' anche in busta firmata (.p7m), con una chiave usa e getta creata da openssl e non conservata.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

DATI = Path(__file__).resolve().parent.parent / "dati"
SPAZIO = "http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fatture/v1.2"


def riga(n, codici, descrizione, quantita, um, prezzo, totale, iva="22.00", sconto=""):
    """codici: [(tipo, valore)]. sconto: percentuale."""
    return (f"<DettaglioLinee><NumeroLinea>{n}</NumeroLinea>"
            + "".join(f"<CodiceArticolo><CodiceTipo>{t}</CodiceTipo><CodiceValore>{v}</CodiceValore></CodiceArticolo>"
                      for t, v in codici)
            + f"<Descrizione>{escape(descrizione)}</Descrizione>"
            + (f"<Quantita>{quantita}</Quantita><UnitaMisura>{um}</UnitaMisura>" if quantita else "")
            + f"<PrezzoUnitario>{prezzo}</PrezzoUnitario>"
            + (f"<ScontoMaggiorazione><Tipo>SC</Tipo><Percentuale>{sconto}</Percentuale></ScontoMaggiorazione>"
               if sconto else "")
            + f"<PrezzoTotale>{totale}</PrezzoTotale><AliquotaIVA>{iva}</AliquotaIVA></DettaglioLinee>")


def fattura(fornitore, numero, data, ordine, ddt, righe, riepiloghi, totale, tipo="TD24"):
    """ddt: (numero, data). riepiloghi: [(aliquota, imponibile, imposta)]."""
    sede = ("<Sede><Indirizzo>{}</Indirizzo><CAP>00000</CAP><Comune>Borgo Finto</Comune>"
            "<Provincia>RM</Provincia><Nazione>IT</Nazione></Sede>")
    iva = "<IdFiscaleIVA><IdPaese>IT</IdPaese><IdCodice>00000000000</IdCodice></IdFiscaleIVA>"
    testo = f"""<?xml version="1.0" encoding="UTF-8"?>
<p:FatturaElettronica versione="FPR12" xmlns:p="{SPAZIO}">
<FatturaElettronicaHeader>
<DatiTrasmissione><IdTrasmittente><IdPaese>IT</IdPaese><IdCodice>00000000000</IdCodice></IdTrasmittente><ProgressivoInvio>00001</ProgressivoInvio><FormatoTrasmissione>FPR12</FormatoTrasmissione><CodiceDestinatario>0000000</CodiceDestinatario></DatiTrasmissione>
<CedentePrestatore><DatiAnagrafici>{iva}<Anagrafica><Denominazione>{escape(fornitore)}</Denominazione></Anagrafica><RegimeFiscale>RF01</RegimeFiscale></DatiAnagrafici>{sede.format("Via dei Campi 7")}</CedentePrestatore>
<CessionarioCommittente><DatiAnagrafici>{iva}<Anagrafica><Denominazione>Officine Bellandi Srl</Denominazione></Anagrafica></DatiAnagrafici>{sede.format("Via della Prova 12")}</CessionarioCommittente>
</FatturaElettronicaHeader>
<FatturaElettronicaBody>
<DatiGenerali>
<DatiGeneraliDocumento><TipoDocumento>{tipo}</TipoDocumento><Divisa>EUR</Divisa><Data>{data}</Data><Numero>{numero}</Numero><ImportoTotaleDocumento>{totale}</ImportoTotaleDocumento></DatiGeneraliDocumento>
<DatiOrdineAcquisto><IdDocumento>{ordine}</IdDocumento></DatiOrdineAcquisto>
<DatiDDT><NumeroDDT>{ddt[0]}</NumeroDDT><DataDDT>{ddt[1]}</DataDDT></DatiDDT>
</DatiGenerali>
<DatiBeniServizi>
{chr(10).join(righe)}
{"".join(f"<DatiRiepilogo><AliquotaIVA>{a}</AliquotaIVA><ImponibileImporto>{i}</ImponibileImporto><Imposta>{t}</Imposta><EsigibilitaIVA>I</EsigibilitaIVA></DatiRiepilogo>" for a, i, t in riepiloghi)}
</DatiBeniServizi>
</FatturaElettronicaBody>
</p:FatturaElettronica>
"""
    return testo


F = "Fornitore"
CASI = {
    # nome: (pratica da cui vengono ordine e DDT, descrizione, fattura)
    "51-xml-tutto-torna": ("01-tutto-torna", "Ferramenta Monteverde, fattura elettronica", fattura(
        "Ferramenta Monteverde Srl", "2026/876", "2026-12-11", "OA-2026/101", ("1187", "2026-12-09"),
        [riga(1, [(F, "VT-0830")], "Vite testa esagonale 8x30", "500.00", "PZ", "0.18000000", "90.00"),
         riga(2, [(F, "DD-0008")], "Dado autobloccante M8", "500.00", "PZ", "0.09000000", "45.00"),
         riga(3, [(F, "RN-0816")], "Rondella piana 8x16", "1000.000", "PZ", "0.03000000", "30.00")],
        [("22.00", "165.00", "36.30")], "201.30")),
    "52-xml-prezzo-cambiato": ("05-prezzo-cambiato", "Elettroforniture Lario, fattura elettronica firmata", fattura(
        "Elettroforniture Lario Srl", "1533/2026", "2026-12-14", "OA-2026/112", ("778", "2026-12-10"),
        [riga(1, [(F, "IN-MT16")], "Interruttore magnetotermico 16 A", "30.00", "PZ", "11.40", "342.00"),
         riga(2, [(F, "CV-3G25")], "Cavo 3G2,5 matassa 100 m", "8.00", "PZ", "86.50", "692.00")],
        [("22.00", "1034.00", "227.48")], "1261.48")),
    "53-xml-quantita-non-consegnata": ("02-consegna-parziale", "Idraulica Sorgente, fattura elettronica", fattura(
        "Idraulica Sorgente Snc", "318/B", "2026-12-10", "OA-2026/104", ("554/26", "2026-12-10"),
        [riga(1, [(F, "TB-22R")], "Tubo rame 22 mm barra 5 m", "40.00", "PZ", "31.50", "1260.00"),
         riga(2, [(F, "RC-22")], "Raccordo a pressare 22 mm", "120.00", "PZ", "2.35", "282.00")],
        [("22.00", "1542.00", "339.24")], "1881.24")),
    "54-xml-sconto-in-riga": ("09-codice-scritto-male", "Cuscinetti Meridiana, fattura elettronica con sconto", fattura(
        "Cuscinetti Meridiana Srl", "2210", "2026-12-17", "OA-2026/124", ("1450", "2026-12-15"),
        [riga(1, [(F, "CU-6204-2RS")], "Cuscinetto a sfere 20x47x14", "50.00", "PZ", "4.00", "180.00", sconto="10.00"),
         riga(2, [(F, "CU-6305-ZZ")], "Cuscinetto a sfere 25x62x17", "30.00", "PZ", "5.20", "156.00")],
        [("22.00", "336.00", "73.92")], "409.92")),
    "55-xml-totale-sbagliato": ("08-iva-sbagliata", "Vernici Colle Oppio, fattura elettronica", fattura(
        "Vernici Colle Oppio Srl", "FV-1021", "2026-12-16", "OA-2026/121", ("DT-448", "2026-12-14"),
        [riga(1, [(F, "SM-BI25")], "Smalto bianco 2,5 L", "18.00", "PZ", "27.90", "502.20"),
         riga(2, [(F, "PR-UNI5")], "Primer universale 5 L", "10.00", "PZ", "41.00", "410.00")],
        [("22.00", "912.20", "200.68")], "1212.88")),
    "56-xml-riga-in-piu": ("07-riga-in-piu", "Detergenti Aurelia, fattura elettronica", fattura(
        "Detergenti Aurelia Sas", "661", "2026-12-16", "OA-2026/118", ("0912", "2026-12-14"),
        [riga(1, [], "Vostro ordine OA-2026/118, nostra consegna 0912", "", "", "0.00", "0.00"),
         riga(2, [(F, "DP-5L")], "Detergente pavimenti 5 L", "20.00", "PZ", "9.80", "196.00"),
         riga(3, [(F, "CM-800")], "Carta mani 800 strappi", "36.00", "PZ", "3.20", "115.20"),
         riga(4, [(F, "DS-SAP")], "Dispenser sapone a muro", "6.00", "PZ", "14.50", "87.00")],
        [("22.00", "398.20", "87.60")], "485.80")),
    "57-xml-altro-ddt": ("06-quantita-diversa", "Imballaggi Pontino, fattura elettronica", fattura(
        "Imballaggi Pontino Srl", "2026/2047", "2026-12-15", "OA-2026/115", ("2026/3390", "2026-12-10"),
        [riga(1, [("EAN", "0000000000017"), (F, "SC-403030")], "Scatola cartone 40x30x30", "350.00", "PZ", "0.92", "322.00"),
         riga(2, [("EAN", "0000000000024"), (F, "NA-50T")], "Nastro adesivo trasparente 50 mm", "72.00", "PZ", "1.65", "118.80")],
        [("22.00", "440.80", "96.98")], "537.78")),
    "58-xml-due-aliquote": ("01-tutto-torna", "Ferramenta Monteverde, fattura elettronica con due aliquote", fattura(
        "Ferramenta Monteverde Srl", "2026/877", "2026-12-11", "OA-2026/101", ("1187", "2026-12-09"),
        [riga(1, [(F, "VT-0830")], "Vite testa esagonale 8x30", "500.00", "PZ", "0.18", "90.00"),
         riga(2, [(F, "DD-0008")], "Dado autobloccante M8", "500.00", "PZ", "0.09", "45.00"),
         riga(3, [(F, "RN-0816")], "Rondella piana 8x16", "1000.00", "PZ", "0.03", "30.00", iva="10.00")],
        [("22.00", "135.00", "29.70"), ("10.00", "30.00", "3.00")], "197.70")),
}


def firma(xml: Path, busta: Path):
    """Una busta CAdES come quelle vere nella forma, ma con un certificato inventato."""
    with tempfile.TemporaryDirectory() as t:
        chiave, certificato = f"{t}/k.pem", f"{t}/c.pem"
        for c in (["req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", chiave, "-out", certificato, "-days", "30",
                   "-subj", "/CN=Firma di prova inventata"],
                  ["cms", "-sign", "-binary", "-nodetach", "-cades", "-md", "sha256", "-in", str(xml), "-signer", certificato,
                   "-inkey", chiave, "-outform", "DER", "-out", str(busta)]):
            subprocess.run(["openssl", *c], check=True, capture_output=True)


def main():
    for nome, (origine, titolo, xml) in CASI.items():
        c = DATI / "pratiche-xml" / nome
        c.mkdir(parents=True, exist_ok=True)
        for f in ("ordine.txt", "ddt.txt"):
            shutil.copyfile(DATI / "pratiche" / origine / f, c / f)
        (c / "nome.txt").write_text(titolo + "\n", "utf-8", newline="\n")
        (c / "fattura.xml").write_text(xml, "utf-8", newline="\n")
        if nome.startswith("52"):
            firma(c / "fattura.xml", c / "fattura.xml.p7m")
            (c / "fattura.xml").unlink()  # questa arriva solo firmata
    print(f"{len(CASI)} pratiche")


if __name__ == "__main__":
    sys.exit(main())
