"""
sym_zasilacz.py - symulator zasilacza magnetronu (napięcie U, prąd I, moc P) i przekazywanie
mocy do serwera przez WebSocket.

Trzy wielkości są powiązane: P = U * I. Ruszasz jedną, reszta się dopasowuje, a moc nie
przekroczy P_MAX (zasilacz ogranicza prąd / napięcie).
"""
import asyncio
import json
import threading

U_MAX = 500.0     # V
I_MAX = 0.2       # A
P_MAX = 100.0     # W (moc do 100 W)


def ogranicz(x, dol, gora):
    return max(dol, min(gora, x))


class Zasilacz:
    def __init__(self):
        self.u = 250.0
        self.i = 0.2
        self.blokada = threading.Lock()
        self.polaczony = False          # czy symulator ma połączenie z serwerem (WebSocket)

    @property
    def p(self):
        return self.u * self.i

    def moc_pct(self):
        return self.p / P_MAX * 100.0

    def ustaw(self, co, wartosc):
        """co = 'U', 'I' albo 'P'. Pozostałe wielkości dopasowują się tak, by P = U * I."""
        w = float(wartosc)
        with self.blokada:
            if co == "U":
                self.u = ogranicz(w, 0.0, U_MAX)
                if self.u * self.i > P_MAX:
                    self.i = P_MAX / self.u
            elif co == "I":
                self.i = ogranicz(w, 0.0, I_MAX)
                if self.u * self.i > P_MAX:
                    self.u = P_MAX / self.i
            elif co == "P":
                p = ogranicz(w, 0.0, P_MAX)
                if self.u <= 0:
                    self.u = U_MAX / 2
                self.i = p / self.u
                if self.i > I_MAX:                 # za duży prąd: podnieś napięcie
                    self.i = I_MAX
                    self.u = p / I_MAX if p > 0 else 0.0
            else:
                raise ValueError(f"Nieznana wielkość: {co}")

    def stan(self):
        with self.blokada:
            return {"U": round(self.u, 2), "I": round(self.i, 4), "P": round(self.p, 2),
                    "P_pct": round(self.p / P_MAX * 100, 2),
                    "U_max": U_MAX, "I_max": I_MAX, "P_max": P_MAX,
                    "polaczony": self.polaczony}


# ---------------------------------------------------------------- połączenie z serwerem
def uruchom_przekazywanie(zasilacz, url, stop):
    """Wątek: łączy się z serwer.py przez WebSocket i wysyła moc zasilacza (w %).
    Przy braku połączenia ponawia próbę co 3 s."""
    threading.Thread(target=lambda: asyncio.run(_petla(zasilacz, url, stop)), daemon=True).start()


async def _petla(zasilacz, url, stop):
    try:
        import aiohttp
    except ImportError:
        print("Brak biblioteki aiohttp: moc nie będzie wysyłana do serwera (pip install aiohttp).")
        return
    while not stop.is_set():
        try:
            async with aiohttp.ClientSession() as sesja:
                async with sesja.ws_connect(url, heartbeat=20) as ws:
                    zasilacz.polaczony = True
                    print("Połączono z serwerem:", url)
                    await _rozmowa(zasilacz, ws, aiohttp, stop)
        except Exception as e:
            if zasilacz.polaczony:
                print("Rozłączono z serwerem:", e)
        zasilacz.polaczony = False
        await asyncio.sleep(3)


async def _rozmowa(zasilacz, ws, aiohttp, stop):
    """Wysyła do serwera {"typ": "zasilacz", "moc_pct": ...} przy zmianie mocy i co sekundę
    (serwer uznaje zasilacz za odłączony, gdy dane nie przychodzą przez kilka sekund)."""
    ostatnio_x, ostatnio_t = None, 0.0
    petla = asyncio.get_running_loop()
    while not stop.is_set():
        try:
            msg = await ws.receive(timeout=0.3)               # odbieramy i ignorujemy wiadomości serwera
            if msg.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.CLOSING,
                            aiohttp.WSMsgType.ERROR):
                return
        except asyncio.TimeoutError:
            pass
        x = round(zasilacz.moc_pct(), 2)
        if x != ostatnio_x or petla.time() - ostatnio_t >= 1.0:
            await ws.send_str(json.dumps({"typ": "zasilacz", "moc_pct": x}))
            ostatnio_x, ostatnio_t = x, petla.time()
