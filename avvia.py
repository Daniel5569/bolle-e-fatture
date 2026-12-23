"""Un comando solo: python avvia.py"""
import os
import threading
import webbrowser

import uvicorn

from bolle.app import crea_app

if __name__ == "__main__":
    porta = int(os.environ.get("PORTA", "8010"))
    if not os.environ.get("SENZA_BROWSER"):
        threading.Timer(1.5, webbrowser.open, [f"http://127.0.0.1:{porta}"]).start()
    print(f"Pagina: http://127.0.0.1:{porta}   (Ctrl+C per fermare)")
    # Solo questo computer: non ci sono accessi con password.
    uvicorn.run(crea_app(), host="127.0.0.1", port=porta, log_level="warning")
