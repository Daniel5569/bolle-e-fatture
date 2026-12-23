"""Otto pratiche nuove per gli ordini scritti come e-mail, scritte DOPO la correzione su quel punto.

Sei hanno l'ordine in una mail, scritta ogni volta in un modo diverso; due hanno un ordine normale.
Cinque contengono un errore, tre sono giuste. Tutto inventato.
La soluzione e' scritta qui e salvata in git prima della prova. La prova si fa una volta sola.
"""
import json
import shutil

from crea_nuove import d
from crea_pratiche import RADICE, err

CASI = {
"31-ordine-dal-telefono": ("Utensileria Bisenzio, ordine scritto dal telefono", [], {
"ordine": ("""Da: Piero Officina <piero@bellandi.example>
A: vendite@bisenzio.example
Data: 10/12/2026
Oggetto: ordine

buongiorno sono Piero di Officine Bellandi Srl, per Utensileria Bisenzio Srl
mi servono una dozzina di punte PNT-HSS-8 a 3,20 l'una
e venticinque dischi da taglio DSC-125 a 1,10 l'uno
segnate come ordine 2217 grazie

Inviato dal mio telefono
""", d("Utensileria Bisenzio Srl", "2217", "10/12/2026", [
    ("PNT-HSS-8", "punte", "una dozzina", "3,20", None),
    ("DSC-125", "dischi da taglio", "venticinque", "1,10", None)])),
"ddt": ("""UTENSILERIA BISENZIO SRL
Documento di trasporto n. 5521 del 14/12/2026
Destinatario: Officine Bellandi Srl
Vostro ordine 2217

PNT-HSS-8   Punta HSS diametro 8          PZ   12
DSC-125     Disco da taglio 125 mm        PZ   25
""", d("UTENSILERIA BISENZIO SRL", "5521", "14/12/2026", [
    ("PNT-HSS-8", "Punta HSS diametro 8", "12", None, None),
    ("DSC-125", "Disco da taglio 125 mm", "25", None, None)], riferimento_ordine="2217")),
"fattura": ("""UTENSILERIA BISENZIO SRL
Fattura n. 1904 del 15/12/2026
Cliente: Officine Bellandi Srl
Vostro ordine 2217 - DDT 5521

PNT-HSS-8   Punta HSS diametro 8          PZ   12   3,20    38,40
DSC-125     Disco da taglio 125 mm        PZ   25   1,10    27,50

Imponibile 65,90
IVA 22% 14,50
Totale 80,40
""", d("UTENSILERIA BISENZIO SRL", "1904", "15/12/2026", [
    ("PNT-HSS-8", "Punta HSS diametro 8", "12", "3,20", "38,40"),
    ("DSC-125", "Disco da taglio 125 mm", "25", "1,10", "27,50")], riferimento_ordine="2217",
    imponibile="65,90", aliquota_iva="22", iva="14,50", totale="80,40"))}),

"32-mail-formale": ("Tubi Bientina, mail formale con numero in fondo", [
    err("prezzo", "fattura", "16.50")], {
"ordine": ("""Da: Ufficio Acquisti - Officine Bellandi Srl
A: Tubi Bientina Spa
Data: 9 dicembre 2026
Oggetto: Conferma acquisto tubi e curve

Spettabile Tubi Bientina Spa,

con la presente confermiamo l'acquisto di quanto segue:

trentatré tubi zincati da 1 pollice, vostro codice TZ-100, al prezzo unitario di euro 14,50;
diciotto curve a 90 gradi, vostro codice CV90-1, al prezzo unitario di euro 2,80.

Vi preghiamo di riportare su bolla e fattura il nostro riferimento OBS/2026/318.

Distinti saluti
Laura Nenci
Officine Bellandi Srl
""", d("Tubi Bientina Spa", "OBS/2026/318", "9 dicembre 2026", [
    ("TZ-100", "tubi zincati da 1 pollice", "trentatré", "14,50", None),
    ("CV90-1", "curve a 90 gradi", "diciotto", "2,80", None)])),
"ddt": ("""Tubi Bientina Spa                         DDT 880/A del 14/12/2026
Spett.le Officine Bellandi Srl              Rif. OBS/2026/318

Codice     Descrizione                      Quantità
TZ-100     Tubo zincato 1"                  33
CV90-1     Curva 90 gradi 1"                18
""", d("Tubi Bientina Spa", "880/A", "14/12/2026", [
    ("TZ-100", "Tubo zincato 1\"", "33", None, None),
    ("CV90-1", "Curva 90 gradi 1\"", "18", None, None)], riferimento_ordine="OBS/2026/318")),
"fattura": ("""Tubi Bientina Spa                         FATTURA 2026/4471 del 15/12/2026
Spett.le Officine Bellandi Srl              Rif. OBS/2026/318

Codice     Descrizione                      Quantità   Prezzo    Importo
TZ-100     Tubo zincato 1"                  33         15,00     495,00
CV90-1     Curva 90 gradi 1"                18         2,80      50,40

Imponibile                                                       545,40
IVA 22%                                                          119,99
Totale                                                           665,39
""", d("Tubi Bientina Spa", "2026/4471", "15/12/2026", [
    ("TZ-100", "Tubo zincato 1\"", "33", "15,00", "495,00"),
    ("CV90-1", "Curva 90 gradi 1\"", "18", "2,80", "50,40")], riferimento_ordine="OBS/2026/318",
    imponibile="545,40", aliquota_iva="22", iva="119,99", totale="665,39"))}),

"33-risposta-con-mail-vecchia": ("Elettronica Cecina, risposta con sotto la mail vecchia", [
    err("quantita", "fattura", "57.00")], {
"ordine": ("""Da: acquisti@bellandi.example
A: ordini@cecina.example
Data: 11/12/2026
Oggetto: R: Offerta 7731 sensori

Buongiorno Elettronica Cecina Srl,
ok per l'offerta 7731, con una modifica: i sensori diventano quaranta. Quindi:
SNS-PT100, sonda PT100, quaranta pezzi a 9,50 euro
CNT-M12, connettore M12, quaranta pezzi a 3,75 euro
Il nostro ordine è il 26-1187.
Officine Bellandi Srl, Laura

> Il 10/12/2026 Elettronica Cecina Srl ha scritto:
> offerta 7731: trenta sonde PT100 a 9,90 euro e trenta connettori M12 a 3,75 euro
""", d("Elettronica Cecina Srl", "26-1187", "11/12/2026", [
    ("SNS-PT100", "sonda PT100", "quaranta", "9,50", None),
    ("CNT-M12", "connettore M12", "quaranta", "3,75", None)])),
"ddt": ("""Elettronica Cecina Srl
DDT n. 3307 - 16/12/2026
Cliente: Officine Bellandi Srl - ordine 26-1187

SNS-PT100  Sonda PT100 cavo 2 m    34 pz
CNT-M12    Connettore M12 4 poli   40 pz
""", d("Elettronica Cecina Srl", "3307", "16/12/2026", [
    ("SNS-PT100", "Sonda PT100 cavo 2 m", "34", None, None),
    ("CNT-M12", "Connettore M12 4 poli", "40", None, None)], riferimento_ordine="26-1187")),
"fattura": ("""Elettronica Cecina Srl
Fattura n. 2119 - 17/12/2026
Cliente: Officine Bellandi Srl - ordine 26-1187 - DDT 3307

SNS-PT100  Sonda PT100 cavo 2 m    40 pz   9,50   380,00
CNT-M12    Connettore M12 4 poli   40 pz   3,75   150,00

Imponibile 530,00
IVA 22% 116,60
Totale 646,60
""", d("Elettronica Cecina Srl", "2119", "17/12/2026", [
    ("SNS-PT100", "Sonda PT100 cavo 2 m", "40", "9,50", "380,00"),
    ("CNT-M12", "Connettore M12 4 poli", "40", "3,75", "150,00")], riferimento_ordine="26-1187",
    imponibile="530,00", aliquota_iva="22", iva="116,60", totale="646,60"))}),

"34-prezzi-a-parole": ("Vernici Orcia, anche i prezzi a parole", [
    err("riga_in_piu", "fattura", "35.00")], {
"ordine": ("""Oggetto: Ordine n. 903 per Vernici Orcia Snc
Da: magazzino@bellandi.example
Data: 14/12/2026

Ciao Franco,
mandaci duecento barattoli BRT-05 a due euro e cinquanta l'uno
e sei pennelli PNL-50 a quattro euro l'uno.
Consegna in officina, Officine Bellandi Srl, dalle otto alle dodici.
Grazie
Sandra
""", d("Vernici Orcia Snc", "903", "14/12/2026", [
    ("BRT-05", "barattoli", "duecento", "due euro e cinquanta", None),
    ("PNL-50", "pennelli", "sei", "quattro", None)])),
"ddt": ("""Vernici Orcia Snc
Bolla 418 del 16/12/2026 per Officine Bellandi Srl, ordine 903

BRT-05  Barattolo smalto 0,5 L    200
PNL-50  Pennello piatto 50 mm     6
""", d("Vernici Orcia Snc", "418", "16/12/2026", [
    ("BRT-05", "Barattolo smalto 0,5 L", "200", None, None),
    ("PNL-50", "Pennello piatto 50 mm", "6", None, None)], riferimento_ordine="903")),
"fattura": ("""Vernici Orcia Snc
Fattura 655 del 17/12/2026 a Officine Bellandi Srl, ordine 903

BRT-05  Barattolo smalto 0,5 L    200   2,50   500,00
PNL-50  Pennello piatto 50 mm     6     4,00   24,00
TRS-01  Contributo consegna       1     35,00  35,00

Imponibile 559,00
IVA 22% 122,98
Totale 681,98
""", d("Vernici Orcia Snc", "655", "17/12/2026", [
    ("BRT-05", "Barattolo smalto 0,5 L", "200", "2,50", "500,00"),
    ("PNL-50", "Pennello piatto 50 mm", "6", "4,00", "24,00"),
    ("TRS-01", "Contributo consegna", "1", "35,00", "35,00")], riferimento_ordine="903",
    imponibile="559,00", aliquota_iva="22", iva="122,98", totale="681,98"))}),

"35-testo-a-capo": ("Cuscinetti Merse, frasi spezzate su più righe", [], {
"ordine": ("""Da: acquisti@bellandi.example
A: info@merse.example
Data: 15 dicembre 2026
Oggetto: richiesta urgente

Gentile Cuscinetti Merse Srl,
per l'ordine PO-5540 avremmo bisogno di sessanta
cuscinetti 6204-2RS al prezzo di
4,35 euro ciascuno, e poi di otto
supporti UCP-205 al prezzo di 11,90
euro ciascuno.

Cordialmente,
Officine Bellandi Srl
""", d("Cuscinetti Merse Srl", "PO-5540", "15 dicembre 2026", [
    ("6204-2RS", "cuscinetti", "sessanta", "4,35", None),
    ("UCP-205", "supporti", "otto", "11,90", None)])),
"ddt": ("""CUSCINETTI MERSE SRL
DDT 12044 del 17/12/2026
Officine Bellandi Srl - Vs. ordine PO-5540

6204-2RS   Cuscinetto a sfere 20x47x14   60
UCP-205    Supporto ritto albero 25      8
""", d("CUSCINETTI MERSE SRL", "12044", "17/12/2026", [
    ("6204-2RS", "Cuscinetto a sfere 20x47x14", "60", None, None),
    ("UCP-205", "Supporto ritto albero 25", "8", None, None)], riferimento_ordine="PO-5540")),
"fattura": ("""CUSCINETTI MERSE SRL
FATTURA 8816 del 18/12/2026
Officine Bellandi Srl - Vs. ordine PO-5540

6204-2RS   Cuscinetto a sfere 20x47x14   60    4,35   261,00
UCP-205    Supporto ritto albero 25      8    11,90    95,20

Imponibile 356,20
IVA 22% 78,36
Totale 434,56
""", d("CUSCINETTI MERSE SRL", "8816", "18/12/2026", [
    ("6204-2RS", "Cuscinetto a sfere 20x47x14", "60", "4,35", "261,00"),
    ("UCP-205", "Supporto ritto albero 25", "8", "11,90", "95,20")], riferimento_ordine="PO-5540",
    imponibile="356,20", aliquota_iva="22", iva="78,36", totale="434,56"))}),

"36-elenco-misto": ("Imballaggi Elsa, cifre e parole insieme", [
    err("iva", "fattura", "9.00")], {
"ordine": ("""Da: Officine Bellandi Srl <acquisti@bellandi.example>
A: Imballaggi Elsa Srl
Data: 16/12/2026
Oggetto: ORDINE 0042/B

Salve, ecco l'ordine:
1) SCT-40 scatole 40x30x30, 150 pezzi, 0,80 euro
2) PLB-50 pluriball rotolo 50 m, tre pezzi, 18,00 euro
3) NST-66 nastro avana, due dozzine, 1,50 euro
Pagamento 30 giorni come al solito.
""", d("Imballaggi Elsa Srl", "0042/B", "16/12/2026", [
    ("SCT-40", "scatole 40x30x30", "150", "0,80", None),
    ("PLB-50", "pluriball rotolo 50 m", "tre", "18,00", None),
    ("NST-66", "nastro avana", "due dozzine", "1,50", None)])),
"ddt": ("""Imballaggi Elsa Srl - DDT 771 - 18/12/2026
Officine Bellandi Srl - ordine 0042/B

SCT-40  Scatola 40x30x30        150
PLB-50  Pluriball rotolo 50 m   3
NST-66  Nastro avana 66 m       24
""", d("Imballaggi Elsa Srl", "771", "18/12/2026", [
    ("SCT-40", "Scatola 40x30x30", "150", None, None),
    ("PLB-50", "Pluriball rotolo 50 m", "3", None, None),
    ("NST-66", "Nastro avana 66 m", "24", None, None)], riferimento_ordine="0042/B")),
"fattura": ("""Imballaggi Elsa Srl - Fattura 1033 - 18/12/2026
Officine Bellandi Srl - ordine 0042/B

SCT-40  Scatola 40x30x30        150   0,80   120,00
PLB-50  Pluriball rotolo 50 m   3    18,00    54,00
NST-66  Nastro avana 66 m       24    1,50    36,00

Imponibile 210,00
IVA 22% 55,20
Totale 265,20
""", d("Imballaggi Elsa Srl", "1033", "18/12/2026", [
    ("SCT-40", "Scatola 40x30x30", "150", "0,80", "120,00"),
    ("PLB-50", "Pluriball rotolo 50 m", "3", "18,00", "54,00"),
    ("NST-66", "Nastro avana 66 m", "24", "1,50", "36,00")], riferimento_ordine="0042/B",
    imponibile="210,00", aliquota_iva="22", iva="55,20", totale="265,20"))}),

"37-ordine-normale-giusto": ("Lubrificanti Pesa, ordine normale", [], {
"ordine": ("""OFFICINE BELLANDI SRL
ORDINE DI ACQUISTO N. OA-2026/140 DEL 11/12/2026
Fornitore: Lubrificanti Pesa Srl

Codice      Descrizione               Q.tà   Prezzo
OL-1040     Olio motore 10W40 5 L     16     21,40
GR-LT2      Grasso al litio 1 kg      10     7,60
""", d("Lubrificanti Pesa Srl", "OA-2026/140", "11/12/2026", [
    ("OL-1040", "Olio motore 10W40 5 L", "16", "21,40", None),
    ("GR-LT2", "Grasso al litio 1 kg", "10", "7,60", None)])),
"ddt": ("""Lubrificanti Pesa Srl
DDT 640 del 15/12/2026
Destinatario: Officine Bellandi Srl
Rif. ordine OA-2026/140

OL-1040     Olio motore 10W40 5 L     16
GR-LT2      Grasso al litio 1 kg      10
""", d("Lubrificanti Pesa Srl", "640", "15/12/2026", [
    ("OL-1040", "Olio motore 10W40 5 L", "16", None, None),
    ("GR-LT2", "Grasso al litio 1 kg", "10", None, None)], riferimento_ordine="OA-2026/140")),
"fattura": ("""Lubrificanti Pesa Srl
FATTURA 1377 del 16/12/2026
Cliente: Officine Bellandi Srl
Rif. ordine OA-2026/140

OL-1040     Olio motore 10W40 5 L     16   21,40   342,40
GR-LT2      Grasso al litio 1 kg      10    7,60    76,00

Imponibile 418,40
IVA 22% 92,05
Totale 510,45
""", d("Lubrificanti Pesa Srl", "1377", "16/12/2026", [
    ("OL-1040", "Olio motore 10W40 5 L", "16", "21,40", "342,40"),
    ("GR-LT2", "Grasso al litio 1 kg", "10", "7,60", "76,00")], riferimento_ordine="OA-2026/140",
    imponibile="418,40", aliquota_iva="22", iva="92,05", totale="510,45"))}),

"38-ordine-normale-totale-sbagliato": ("Idraulica Greve, totale che non torna", [
    err("totale", "fattura", "10.00")], {
"ordine": ("""Ordine d'acquisto 7/2026-C
Data 12/12/2026
Da: Officine Bellandi Srl
A: Idraulica Greve Srl

VLV-34 | Valvola a sfera 3/4 | 20 | 8,90
FLT-Y1 | Filtro a Y 1 pollice | 5 | 13,20
""", d("Idraulica Greve Srl", "7/2026-C", "12/12/2026", [
    ("VLV-34", "Valvola a sfera 3/4", "20", "8,90", None),
    ("FLT-Y1", "Filtro a Y 1 pollice", "5", "13,20", None)])),
"ddt": ("""Idraulica Greve Srl
D.D.T. 2290 del 16/12/2026
Officine Bellandi Srl, vs ordine 7/2026-C

VLV-34 | Valvola a sfera 3/4 | 20
FLT-Y1 | Filtro a Y 1 pollice | 5
""", d("Idraulica Greve Srl", "2290", "16/12/2026", [
    ("VLV-34", "Valvola a sfera 3/4", "20", None, None),
    ("FLT-Y1", "Filtro a Y 1 pollice", "5", None, None)], riferimento_ordine="7/2026-C")),
"fattura": ("""Idraulica Greve Srl
Fattura 3051 del 17/12/2026
Officine Bellandi Srl, vs ordine 7/2026-C

VLV-34 | Valvola a sfera 3/4 | 20 | 8,90 | 178,00
FLT-Y1 | Filtro a Y 1 pollice | 5 | 13,20 | 66,00

Imponibile 244,00
IVA 22% 53,68
Totale 307,68
""", d("Idraulica Greve Srl", "3051", "17/12/2026", [
    ("VLV-34", "Valvola a sfera 3/4", "20", "8,90", "178,00"),
    ("FLT-Y1", "Filtro a Y 1 pollice", "5", "13,20", "66,00")], riferimento_ordine="7/2026-C",
    imponibile="244,00", aliquota_iva="22", iva="53,68", totale="307,68"))}),
}


def main():
    pratiche, soluzioni = RADICE / "dati" / "pratiche-email", RADICE / "dati" / "soluzioni-email"
    for c in (pratiche, soluzioni):
        shutil.rmtree(c, ignore_errors=True)
        c.mkdir(parents=True)
    for cartella, (nome, errori, documenti) in CASI.items():
        (pratiche / cartella).mkdir()
        (pratiche / cartella / "nome.txt").write_text(nome + "\n", "utf-8", newline="\n")
        for tipo, (testo, _) in documenti.items():
            (pratiche / cartella / f"{tipo}.txt").write_text(testo, "utf-8", newline="\n")
        (soluzioni / f"{cartella}.json").write_text(json.dumps(
            {"errori": errori, "documenti": {t: s for t, (_, s) in documenti.items()}},
            ensure_ascii=False, indent=1) + "\n", "utf-8", newline="\n")


if __name__ == "__main__":
    main()
