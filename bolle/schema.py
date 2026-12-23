"""Schema dei dati che il modello deve restituire.

Il modello COPIA i valori come sono scritti nel documento (stringhe).
La conversione in numeri e date la fa il codice, in `numeri.py`.
"""
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, field_validator


class Base(BaseModel):
    model_config = ConfigDict(extra="forbid")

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


TIPI = ("ordine", "ddt", "fattura")
Tipo = Literal["ordine", "ddt", "fattura"]
CAMPI_TESTATA = ("fornitore", "numero", "data", "riferimento_ordine",
                 "imponibile", "aliquota_iva", "iva", "totale")
CAMPI_RIGA = ("codice", "descrizione", "quantita", "prezzo_unitario", "importo")

# Senza questi campi una persona deve guardare il documento.
OBBLIGATORI = {
    "ordine": ("fornitore", "numero", "data"),
    "ddt": ("fornitore", "numero", "data"),
    "fattura": ("fornitore", "numero", "data", "imponibile", "aliquota_iva", "iva", "totale"),
}
OBBLIGATORI_RIGA = {
    "ordine": ("codice", "quantita", "prezzo_unitario"),
    "ddt": ("codice", "quantita"),
    "fattura": ("codice", "quantita", "prezzo_unitario", "importo"),
}
