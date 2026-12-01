"""
ut_awarie.py - wykrywanie awarii komunikacji PC <-> Alicat.
"""
import asyncio

from web.control import control as awarie
from tests.helpers.fakes import Swiat, UdawanaMagistrala, UdawanyAlicat, czekaj, nowy_system


async def test_awarie():
    """Trzy scenariusze awarii z awarie.py: nastawa nie przechodzi, brak odczytu, brak połączenia."""

    async def kody(u):
        return [a["kod"] for a in u.monitor.aktywne()]

    for usterka, oczekiwany in (("blad_zapisu", "NASTAWA_NIEPRZYJETA"), ("ignoruj_zapis", "NASTAWA_NIEPRZYJETA"),
                                ("brak_odczytu", "BRAK_ODCZYTU"), ("cisza", "BRAK_POLACZENIA"), ("port", "BRAK_POLACZENIA")):
        a = UdawanyAlicat("A", numer="1001")
        m = UdawanaMagistrala("COM6", a)
        swiat = Swiat(m)
        s, wyslane, pk, pw, katalog = nowy_system(swiat)
        await s.start()
        await czekaj(lambda: "SN1001" in s.urzadzenia)
        u = s.urzadzenia["SN1001"]
        await s.obsluz({"typ": "ustaw_tryb", "id": "SN1001", "tryb": "skokowa"})
        await s.obsluz({"typ": "ustaw_warunki", "id": "SN1001", "tryb": "skokowa", "dane": {"cel_pct": 20}})
        await czekaj(lambda: len(u.zywe) > 2)
        assert await kody(u) == [], "bez usterki nie ma awarii"
        await s.obsluz({"typ": "start", "id": "SN1001"})
        await czekaj(lambda: u.monitor.zadana == 200.0)             # normalna praca: nastawa dotarła
        m.usterka = usterka
        if usterka in ("blad_zapisu", "ignoruj_zapis"):
            await s.obsluz({"typ": "ustaw_warunki", "id": "SN1001", "tryb": "skokowa", "dane": {"cel_pct": 40}})
            u.stosowane = {**s.warunki["urzadzenia"]["SN1001"]}      # wpisane wartości działają dopiero od Start, tu symulujemy ten moment
        await czekaj(lambda: oczekiwany in u.awarie_kody, limit=5)
        pomiary = [x for x in wyslane if x["typ"] == "pomiar" and x.get("awarie")]
        assert pomiary and any(w["kod"] == oczekiwany and w["wskazowka"] for w in pomiary[-1]["awarie"]), usterka
        if oczekiwany == "BRAK_POLACZENIA":
            await czekaj(lambda: not u.polaczony)                    # regulacja wyłączona, panel szary
            assert any("Brak połączenia" in x["komunikat"] or "utrata komunikacji" in x["komunikat"]
                       for x in wyslane if x["typ"] == "blad")
        m.usterka = None                                            # usterka znika: awaria sama ustępuje
        await czekaj(lambda: not u.awarie_kody, limit=6)
        await s.zatrzymaj()
    # nowy scenariusz dopisuje się jednym dekoratorem
    n = len(awarie.SCENARIUSZE)
    @awarie.scenariusz("TEST", awarie.POZIOM_OSTRZEZENIE, "t", "o", "w")
    def _t(mon):
        return mon.nastawa_rozna == 99
    assert len(awarie.SCENARIUSZE) == n + 1 and awarie.Monitor().aktywne() == []
    awarie.SCENARIUSZE.pop()
