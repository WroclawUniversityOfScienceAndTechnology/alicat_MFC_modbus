"""
ut_system.py - rdzeń programu na udawanych portach: wyszukiwanie, regulacja, zapis.
"""
import asyncio
import json
import os

from tests.helpers.fakes import Swiat, UdawanaMagistrala, UdawanyAlicat, czekaj, nowy_system


async def test_wyszukiwanie():
    a6, b3 = UdawanyAlicat("A", numer="1001"), UdawanyAlicat("A", "MC-5SLPM-D", "2002")
    swiat = Swiat(UdawaneMagistrale6 := UdawanaMagistrala("COM6", a6))   # jeden Alicat na COM6
    s, wyslane, pk, pw, _ = nowy_system(swiat)
    await s.start()

    # 1. Alicat na COM6 jest znaleziony sam, zakres i model pochodzą z urządzenia
    await czekaj(lambda: "SN1001" in s.urzadzenia)
    u = s.urzadzenia["SN1001"]
    assert u.konfig["port"] == "COM6" and u.konfig["unit"] == "A" and u.konfig["baudrate"] == 19200
    assert u.konfig["full_scale"] == 1000.0 and u.konfig["zakres_zrodlo"] == "model"
    assert u.konfig["model"] == "MC-1SLPM-D-DB9M-PCV10" and u.konfig["max_pct"] == 50.0
    assert any(m["typ"] == "urzadzenie_dodane" for m in wyslane)
    assert any(m["typ"] == "skanowanie" and m["trwa"] for m in wyslane)

    # 2. drugi Alicat (też Unit ID A!) na innym porcie: oba są rozróżnione po numerze seryjnym
    swiat.podlacz(UdawanaMagistrala("COM3", b3))
    await czekaj(lambda: "SN2002" in s.urzadzenia)
    assert s.urzadzenia["SN2002"].konfig["full_scale"] == 5000.0
    assert s.urzadzenia["SN2002"].konfig["nazwa"] == "A (COM3)"          # powtórzona nazwa dostaje port

    # 3. kilka Alicatów na jednym kablu (RS-485)
    swiat.podlacz(UdawanaMagistrala("COM8", UdawanyAlicat("B", numer="3003"), UdawanyAlicat("C", numer="3004")))
    await czekaj(lambda: {"SN3003", "SN3004"} <= set(s.urzadzenia))
    assert s.urzadzenia["SN3003"].konfig["port"] == s.urzadzenia["SN3004"].konfig["port"] == "COM8"

    # 4. port zajęty przez inny program: komunikat zamiast urządzenia
    swiat.podlacz(UdawanaMagistrala("COM9", UdawanyAlicat("A", numer="9"), zajety=True))
    await czekaj(lambda: "COM9" in s.bledy_portow)
    assert "SN9" not in s.urzadzenia

    # 5. kabel wyjęty: urządzenie szare, regulacja wyłączona; po podłączeniu pod INNYM COM wraca
    swiat.odlacz("COM6")
    await czekaj(lambda: not s.urzadzenia["SN1001"].polaczony)
    assert any(m["typ"] == "urzadzenie_stan" and m["id"] == "SN1001" and not m["polaczony"] for m in wyslane)
    swiat.podlacz(UdawanaMagistrala("COM7", a6))
    await czekaj(lambda: s.urzadzenia["SN1001"].polaczony)
    assert s.urzadzenia["SN1001"].konfig["port"] == "COM7" and len(s.urzadzenia) == 4

    # 6. zmiana nazwy, zakresu i limitu jest zapamiętana w pliku (po numerze seryjnym)
    odp = await s.obsluz({"typ": "ustaw_urzadzenie", "id": "SN1001",
                          "dane": {"nazwa": "Argon", "full_scale": 2000, "max_pct": 30}})
    assert odp is None
    assert (await s.obsluz({"typ": "ustaw_urzadzenie", "id": "SN1001", "dane": {"max_pct": 500}}))["typ"] == "blad"
    zapisane = json.load(open(pk))["ustawienia"]["SN1001"]
    assert zapisane["nazwa"] == "Argon" and zapisane["full_scale"] == 2000 and zapisane["zakres_zrodlo"] == "ręczny"
    await s.zatrzymaj()

    # 7. po restarcie (inny port, ten sam Alicat) ustawienia wracają
    s2, wyslane2, *_ = nowy_system(Swiat(UdawanaMagistrala("COM12", a6)))
    s2.plik_konfiguracji = pk
    await s2.start()
    await czekaj(lambda: "SN1001" in s2.urzadzenia)
    k = s2.urzadzenia["SN1001"].konfig
    assert k["nazwa"] == "Argon" and k["full_scale"] == 2000 and k["max_pct"] == 30 and k["port"] == "COM12"
    await s2.zatrzymaj()


async def test_ignorowane_porty_i_stary_format():
    swiat = Swiat(UdawanaMagistrala("COM1", UdawanyAlicat("A", numer="1")),
                  UdawanaMagistrala("COM2", UdawanyAlicat("A", numer="2")))
    s, _, pk, pw, _ = nowy_system(swiat, {
        "ignoruj_porty": ["com1"],
        "urzadzenia": [{"id": "COM2_A", "nazwa": "Stary", "port": "COM2", "unit": "A",
                        "full_scale": 777, "jednostka": "sccm", "max_pct": 40}]})
    await s.start()
    await asyncio.sleep(0.5)
    assert list(s.urzadzenia) == ["SN2"]                    # COM1 pominięty
    assert not any(p == "COM1" for p, _x in [(m.nazwa, 0) for m in [swiat.magistrale["COM1"]] if m.pytania])
    assert s.konfig["ustawienia"]["COM2_A"]["full_scale"] == 777      # stary format zamieniony na ustawienia
    await s.zatrzymaj()


async def test_system():
    a = UdawanyAlicat("A", numer="1001")
    swiat = Swiat(UdawanaMagistrala("COM6", a))
    s, wyslane, pk, pw, katalog = nowy_system(swiat)
    await s.start()
    await czekaj(lambda: "SN1001" in s.urzadzenia)
    u = s.urzadzenia["SN1001"]
    ID = "SN1001"

    # bez Start: pomiar "na żywo" płynie, ale wykres ogólny czeka na początek przepływu
    await czekaj(lambda: len(u.zywe) > 3)
    assert not u.nagrywa and len(u.historia) == 0 and u.uzbrojony

    # wybór trybu i nastawa 20 % (200 sccm)
    assert await s.obsluz({"typ": "ustaw_tryb", "id": ID, "tryb": "skokowa"}) is None
    assert await s.obsluz({"typ": "ustaw_warunki", "id": ID, "tryb": "skokowa", "dane": {"cel_pct": 20}}) is None
    odp = await s.obsluz({"typ": "ustaw_warunki", "id": ID, "tryb": "skokowa", "dane": {"cel_pct": 500}})
    assert odp["typ"] == "blad"
    assert await s.obsluz({"typ": "start", "id": ID}) is None
    assert u.nagrywa and u.plik_nazwa
    u.korekta.ki = 50.0                                       # przyspieszamy test
    await asyncio.sleep(0.6)
    pomiar = [m for m in wyslane if m["typ"] == "pomiar" and m["dane"]][-1]
    assert pomiar["dane"]["setpoint"] == 200 and pomiar["korekta"] is False   # przypadek podstawowy: bez zasilacza stała nastawa
    assert abs(pomiar["dane"]["przeplyw_pct"] - 16) < 0.5

    async def nadawaj():                                      # zasilacz zaczyna nadawać: komputer koryguje
        while True:
            await s.obsluz({"typ": "zasilacz", "moc_pct": 50})
            await asyncio.sleep(0.2)
    zadanie = asyncio.create_task(nadawaj())
    await asyncio.sleep(2.0)
    pomiar = [m for m in wyslane if m["typ"] == "pomiar" and m["dane"]][-1]["dane"]
    assert abs(pomiar["przeplyw_pct"] - 20) < 1.0, pomiar
    assert pomiar["setpoint"] > 200
    zadanie.cancel()

    # zasilacz podaje napięcie i prąd: serwer liczy moc i procent
    await s.obsluz({"typ": "zasilacz", "napiecie": 300, "prad": 0.1, "p_max": 100, "zrodlo": "test"})
    st = s.stan_zasilacza()
    assert abs(st["moc_pct"] - 30) < 1e-9 and abs(st["p_w"] - 30) < 1e-9 and st["napiecie"] == 300, st
    await s.obsluz({"typ": "zasilacz", "napiecie": 500, "prad": 1, "p_max": 100})
    assert s.stan_zasilacza()["moc_pct"] == 100                      # powyżej maksimum: obcięte do 100 %
    for zle in ({"napiecie": "abc", "prad": 1, "p_max": 100}, {"napiecie": 1, "prad": 1}, {"napiecie": 1, "prad": 1, "p_max": 0}):
        assert (await s.obsluz({"typ": "zasilacz", **zle}))["typ"] == "blad", zle

    # limit bezpieczeństwa 50 %: cel 90 % nie może przekroczyć 500 sccm
    s.warunki["urzadzenia"][ID]["skokowa"]["cel_pct"] = 50.0
    await asyncio.sleep(0.4)
    assert a.setpoint <= 500.001

    # Stop zamyka zawór, ale wykres ogólny rośnie dalej (pomiar trwa do Wyczyść / Odśwież)
    await s.obsluz({"typ": "stop", "id": ID})
    assert a.setpoint == 0 and a.hold and u.nagrywa
    n = len(u.historia)
    await asyncio.sleep(0.4)
    assert len(u.historia) > n and u.nagrywa
    wiersze = open(os.path.join(katalog, "pom", u.plik_nazwa)).read().strip().splitlines()
    assert wiersze[0].startswith("t,") and abs(len(wiersze) - 1 - len(u.historia)) <= 1

    # Odśwież: nowy plik i nowy wykres od zera, natychmiast
    pierwszy = u.plik_nazwa
    await s.obsluz({"typ": "odswiez", "id": ID})
    assert u.nagrywa and u.plik_nazwa != pierwszy and len(u.historia) <= 1
    assert len(os.listdir(os.path.join(katalog, "pom"))) == 2

    # Wyczyść: wykres pusty, pomiar stoi i czeka; samo przejście przez zero i nowy przepływ go wznawia
    await s.obsluz({"typ": "wyczysc", "id": ID})
    assert not u.nagrywa and len(u.historia) == 0 and not u.uzbrojony
    await asyncio.sleep(0.3)
    assert not u.nagrywa                                      # przepływ jest 0, ale to nie "nowy początek"... jeszcze
    # (zmierzony przepływ 0 < 0,5 % uzbroił pomiar) -> teraz przepływ się zaczyna
    assert u.uzbrojony
    a.hold = False
    a.setpoint = 100.0                                        # ktoś otworzył gaz poza programem (np. z panelu)
    await czekaj(lambda: u.nagrywa, 2)
    assert len(u.historia) >= 1

    # Wyczyść przy płynącym gazie nie wznawia pomiaru sam z siebie
    await s.obsluz({"typ": "wyczysc", "id": ID})
    await asyncio.sleep(0.4)
    assert not u.nagrywa and not u.uzbrojony
    # ale otwarcie zaworu poleceniem zaczyna nowy pomiar
    await s.obsluz({"typ": "zawor", "id": ID, "akcja": "otworz"})
    assert u.nagrywa
    await s.obsluz({"typ": "zawor", "id": ID, "akcja": "zamknij"})
    assert u.nagrywa and a.hold                               # zamknięty zawór nie kończy pomiaru

    # zmiana trybu zatrzymuje regulację
    await s.obsluz({"typ": "start", "id": ID})
    await s.obsluz({"typ": "ustaw_tryb", "id": ID, "tryb": "liniowa"})
    assert not u.aktywny

    # utrata komunikacji: Alicat rozłączony, regulacja wyłączona, po powrocie działa dalej
    await s.obsluz({"typ": "ustaw_tryb", "id": ID, "tryb": "skokowa"})
    await s.obsluz({"typ": "start", "id": ID})
    magistrala = swiat.magistrale["COM6"]
    magistrala.alicaty.clear()                                # Alicat przestaje odpowiadać
    await czekaj(lambda: not u.polaczony, 3)
    assert not u.aktywny
    odp = await s.obsluz({"typ": "start", "id": ID})
    assert odp["typ"] == "blad" and "rozłączony" in odp["komunikat"]
    magistrala.alicaty["A"] = a
    await czekaj(lambda: u.polaczony, 3)

    # nastawy trybów wracają z pliku po restarcie
    s.warunki["urzadzenia"][ID]["skokowa"]["cel_pct"] = 33.0
    s.zapisz_warunki()
    await s.zatrzymaj()
    assert not any(f.endswith(".csv") and os.path.getsize(os.path.join(katalog, "pom", f)) == 0
                   for f in os.listdir(os.path.join(katalog, "pom")))
    s2, *_ = nowy_system(swiat)
    s2.plik_warunkow = pw
    s2.plik_konfiguracji = pk
    await s2.start()
    await czekaj(lambda: ID in s2.urzadzenia)
    assert s2.warunki["urzadzenia"][ID]["skokowa"]["cel_pct"] == 33.0
    await s2.zatrzymaj()
