"""
it_symulator.py - test integracyjny: symulator Alicatów (prawdziwe gniazdo TCP) + rdzeń programu.
Sprawdza protokół Alicata, fizykę i regulację przy zmianach mocy symulowanego zasilacza.
"""
import asyncio
import json
import os
import socket
import tempfile
import threading

from web.system import system as sysmod
from simulation.simulator import SerwerAlicatow, SymulowanyAlicat, petla_fizyki
from tests.helpers.sym_zasilacz import I_MAX, P_MAX, U_MAX, Zasilacz


def rozmowa(port, tekst):
    with socket.create_connection(("127.0.0.1", port), timeout=1) as s:
        s.sendall(tekst.encode())
        return s.recv(200).decode()


def uruchom(urzadzenia):
    serwer = SerwerAlicatow(("127.0.0.1", 0), urzadzenia)
    threading.Thread(target=serwer.serve_forever, daemon=True).start()
    stop = threading.Event()
    threading.Thread(target=petla_fizyki, args=(urzadzenia, stop, 0.02), daemon=True).start()
    return serwer, stop, serwer.server_address[1]


def test_zasilacz():
    z = Zasilacz()
    assert abs(z.p - 50) < 1e-9
    z.ustaw("U", U_MAX)
    assert abs(z.p - P_MAX) < 1e-6 and z.i <= I_MAX            # moc nie przekracza 100 W
    z.ustaw("P", 40)
    assert abs(z.p - 40) < 1e-6
    z.ustaw("P", 0)
    assert z.p == 0
    z.ustaw("P", 80)                                           # z mocy 0 wraca do sensownego U, I
    assert abs(z.p - 80) < 1e-6 and z.u <= U_MAX and z.i <= I_MAX
    z.ustaw("I", 0.1)
    assert abs(z.p - z.u * z.i) < 1e-9 and z.p <= P_MAX + 1e-9
    try:
        z.ustaw("X", 1)
        raise AssertionError
    except ValueError:
        pass


def test_protokol_i_fizyka():
    z = Zasilacz()                                             # 50 W = 50 % => wydajność 1,0
    a = SymulowanyAlicat("A", 1000, zasilacz=z, tau=0.05, szum=0)
    serwer, stop, port = uruchom([a])
    try:
        r = rozmowa(port, "AS 200.000\r")
        assert r.startswith("A ") and r.endswith("\r") and "+0200.0" in r, r
        import time; time.sleep(0.6)
        ramka = rozmowa(port, "A\r").split()
        assert ramka[0] == "A" and abs(float(ramka[4]) - 200) < 1, ramka       # przepływ masowy
        assert float(ramka[5]) == 200.0                                        # setpoint
        z.ustaw("P", 100)                                                      # moc 100 % => 0,8
        time.sleep(0.6)
        assert abs(float(rozmowa(port, "A\r").split()[4]) - 160) < 1
        assert "HLD" in rozmowa(port, "AHC\r")
        time.sleep(0.6)
        r = rozmowa(port, "A\r")
        assert float(r.split()[4]) == 0 and "HLD" in r                         # zawór zamknięty
        assert "HLD" not in rozmowa(port, "AC\r")
        before = a.setpoint
        rozmowa(port, "AS 5000\r")                                             # poza zakresem: odrzucone
        assert a.setpoint == before
        assert rozmowa(port, "AVE\r").startswith("A ")
        assert rozmowa(port, "ABZDURA\r").strip() == "?"
    finally:
        stop.set(); serwer.shutdown()


async def test_system_z_symulatorem():
    """serwer (system.py) + symulator na gnieździe: stały przepływ mimo zmian mocy zasilacza."""
    z = Zasilacz()
    a = SymulowanyAlicat("A", 1000, zasilacz=z, tau=0.1, szum=0)
    b = SymulowanyAlicat("B", 5000, zasilacz=z, tau=0.1, szum=0)
    serwer, stop, port = uruchom([a, b])
    katalog = tempfile.mkdtemp()
    pk, pw = os.path.join(katalog, "k.json"), os.path.join(katalog, "w.json")
    adres = f"socket://127.0.0.1:{port}"
    # nic nie wpisujemy na stałe: tylko adres portu wirtualnego do przeszukania, urządzenia znajdzie skaner
    json.dump({"porty_dodatkowe": [adres], "tylko_porty": [adres],
               "ustawienia": {"SNSYM65": {"max_pct": 100}, "SNSYM66": {"max_pct": 100}}}, open(pk, "w"))
    s = sysmod.System(pk, pw, None, katalog_pomiarow=os.path.join(katalog, "pom"), skan_okres=0.1)
    await s.start()
    try:
        ida, idb = "SNSYM65", "SNSYM66"
        for _ in range(200):                                   # skaner pyta A...Z, potem czyta ??M*
            if ida in s.urzadzenia and idb in s.urzadzenia:
                break
            await asyncio.sleep(0.1)
        assert ida in s.urzadzenia and idb in s.urzadzenia, list(s.urzadzenia)
        assert s.urzadzenia[ida].konfig["full_scale"] == 1000 and s.urzadzenia[idb].konfig["full_scale"] == 5000
        assert s.urzadzenia[idb].konfig["model"] == "MC-5SLPM-D-SYM"
        await s.obsluz({"typ": "ustaw_tryb", "tryb": "skokowa"})
        await s.obsluz({"typ": "ustaw_warunki", "id": ida, "tryb": "skokowa", "dane": {"cel_pct": 20}})
        await s.obsluz({"typ": "ustaw_warunki", "id": idb, "tryb": "skokowa", "dane": {"cel_pct": 10}})
        for i in (ida, idb):
            s.urzadzenia[i].korekta.ki = 40.0
            assert await s.obsluz({"typ": "start", "id": i}) is None
        async def nadawaj():                                   # symulator zasilacza nadaje moc do serwera
            while True:
                await s.obsluz({"typ": "zasilacz", "moc_pct": z.moc_pct()})
                await asyncio.sleep(0.2)
        zadanie = asyncio.create_task(nadawaj())
        z.ustaw("P", 100)                                      # zasilacz zmienił warunki: przepływ spada
        await asyncio.sleep(3.0)
        assert abs(a.przeplyw - 200) < 8, a.przeplyw           # Alicat A (1000 sccm): 20 % = 200 sccm
        assert abs(b.przeplyw - 500) < 20, b.przeplyw          # Alicat B (5000 sccm): 10 % = 500 sccm
        assert a.setpoint > 215                                # regulacja podniosła nastawę
        z.ustaw("P", 0)                                        # i w drugą stronę
        await asyncio.sleep(3.0)
        assert abs(a.przeplyw - 200) < 8, a.przeplyw
        assert a.setpoint < 190

        # tryb liniowy: x = moc zasilacza przychodząca przez WebSocket
        z.ustaw("P", 40)                                       # x = 40 %
        for i in (ida, idb):
            await s.obsluz({"typ": "stop", "id": i})
        await s.obsluz({"typ": "ustaw_tryb", "tryb": "liniowa"})
        await s.obsluz({"typ": "ustaw_warunki", "id": ida, "tryb": "liniowa",
                        "dane": {"a": 0.5, "b": 5, "x_pct": 40}})
        await s.obsluz({"typ": "start", "id": ida})
        s.urzadzenia[ida].korekta.ki = 40.0
        await asyncio.sleep(3.0)
        assert abs(a.przeplyw - 250) < 10, a.przeplyw          # y = 0,5*40 + 5 = 25 % = 250 sccm
        await s.obsluz({"typ": "stop", "id": ida})
        await asyncio.sleep(0.5)
        assert a.hold and a.setpoint == 0
        zadanie.cancel()
    finally:
        await s.zatrzymaj()
        stop.set(); serwer.shutdown()
