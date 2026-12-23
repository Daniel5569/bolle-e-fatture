"""Server SMTP finto: non spedisce niente, salva ogni mail in un file .eml."""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "py"))
from aiosmtpd.controller import Controller
CASELLA = Path(__file__).parent.parent / "posta"; CASELLA.mkdir(exist_ok=True)
class Salva:
    n = 0
    async def handle_DATA(self, server, session, e):
        Salva.n += 1
        (CASELLA / f"mail-{Salva.n}.eml").write_bytes(e.content)
        print("arrivata", Salva.n, e.mail_from, e.rcpt_tos, flush=True)
        return "250 OK"
c = Controller(Salva(), hostname="127.0.0.1", port=2525); c.start()
print("SMTP finto su 127.0.0.1:2525", flush=True)
while True: time.sleep(1)
