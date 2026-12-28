"""Schema dei dati che il modello deve restituire.

Il modello COPIA i valori come sono scritti nel documento (stringhe).
La conversione in numeri e date la fa il codice, in `numeri.py`.
"""
from typing import Optional

from pydantic import BaseModel, ConfigDict, field_validator, model_validator


class Base(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def _campi_aggiunti_dopo(cls, v):
        """Nelle risposte registrate prima di questi campi mancano: valgono vuoti. Nello schema restano obbligatori."""
        if isinstance(v, dict):
            v = {**{k: None for k in AGGIUNTI_DOPO if k in cls.model_fields}, **v}
        return v

    @field_validator("*", mode="before")
    @classmethod
    def _null_scritto_a_parole(cls, v):
        """I modelli piccoli a volte scrivono la parola "null" invece di lasciare vuoto."""
        return None if isinstance(v, str) and v.strip().lower() == "null" else v


class Riga(Base):
    codice: Optional[str]
    descrizione: Optional[str]
    quantita: Optional[str]
    prezzo_unitario: Optional[str]
    importo: Optional[str]
    sconto: Optional[str]
    aliquota_iva: Optional[str]


class Documento(Base):
    fornitore: Optional[str]
    numero: Optional[str]
    data: Optional[str]
    riferimento_ordine: Optional[str]
    righe: list[Riga]
    imponibile: Optional[str]
    aliquota_iva: Optional[str]
    iva: Optional[str]
    totale: Optional[str]
    riferimento_fattura: Optional[str]


AGGIUNTI_DOPO = ("sconto", "aliquota_iva", "riferimento_fattura")
TIPI = ("ordine", "ddt", "fattura", "nota")  # nota: nota di credito
CAMPI_TESTATA = ("fornitore", "numero", "data", "riferimento_ordine",
                 "imponibile", "aliquota_iva", "iva", "totale")
CAMPI_RIGA = ("codice", "descrizione", "quantita", "prezzo_unitario", "importo")
# Ci sono solo se la riga li scrive. La fattura elettronica ha i suoi (vedi fatturapa.py).
CAMPI_RIGA_IN_PIU = ("sconto", "aliquota_iva")

# Senza questi campi una persona deve guardare il documento.
OBBLIGATORI = {
    "ordine": ("fornitore", "numero", "data"),
    "ddt": ("fornitore", "numero", "data"),
    "fattura": ("fornitore", "numero", "data", "imponibile", "aliquota_iva", "iva", "totale"),
    "nota": ("fornitore", "numero", "data", "imponibile", "iva", "totale"),
}
OBBLIGATORI_RIGA = {
    "ordine": ("codice", "quantita", "prezzo_unitario"),
    "ddt": ("codice", "quantita"),
    "fattura": ("codice", "quantita", "prezzo_unitario", "importo"),
    "nota": ("codice", "importo"),
}
