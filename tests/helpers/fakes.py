"""
fakes.py - udawany sprzęt do testów: porty szeregowe z Alicatami i "świat" widocznych portów COM.
"""
import asyncio
import json
import os
import tempfile

from web.system import system as sysmod
from web.scanner.scanner import BrakOdpowiedzi, PortBlad


class UdawanyAlicat:
    """Udaje jednego Alicata: przepływ = setpoint * wydajność (np. 0.8, bo 'napięcie spadło')."""

    def __init__(self, unit, model="MC-1SLPM-D-DB9M-PCV10", numer="1001", wydajnosc=0.8):
        self.unit, self.model, self.numer, self.wydajnosc = unit, model, numer, wydajnosc
        self.setpoint = 0.0
        self.hold = False

    def ramka(self, tylko_ramka=False):
        przeplyw = 0.0 if self.hold else self.setpoint * self.wydajnosc
        flagi = " HLD" if self.hold else ""
        return (f"{self.unit} +014.74 +025.31 +0000.0 {przeplyw:+08.1f} "
                f"{self.setpoint:+08.1f} +0000000    Air{flagi}")


class UdawanaMagistrala:
    """Udaje port z jednym lub kilkoma Alicatami (RS-485: kilka Unit ID na jednym kablu)."""

    def __init__(self, nazwa, *alicaty, zajety=False, baudrate=19200):
        self.nazwa, self.baudrate, self.zajety = nazwa, baudrate, zajety
        self.alicaty = {a.unit: a for a in alicaty}
        self.zamkniety = 0
        self.pytania = []

    def zamknij(self):
        self.zamkniety += 1

    def _alicat(self, unit):
        if self.zajety:
            raise PortBlad(f"Nie można otworzyć {self.nazwa}: zajęty")
        if unit not in self.alicaty:
            raise BrakOdpowiedzi("timeout")
        return self.alicaty[unit]

    usterka = None      # wstrzykiwana awaria (patrz test_awarie): cisza, brak_odczytu, blad_zapisu, ignoruj_zapis

    def wyslij(self, unit, komenda, timeout=None):
        self.pytania.append((unit, komenda))
        a = self._alicat(unit)
        if self.usterka == "cisza":                                # 3. nic nie odpowiada
            raise BrakOdpowiedzi("timeout")
        if self.usterka == "port":
            raise PortBlad("kabel wyjęty")
        if self.usterka == "brak_odczytu" and komenda == "":       # 2. odpowiedzi na odczyt nie dochodzą
            raise BrakOdpowiedzi("timeout")
        if self.usterka == "blad_zapisu" and komenda.startswith("S "):   # 1. polecenie nie dochodzi
            raise BrakOdpowiedzi("timeout")
        if self.usterka == "ignoruj_zapis" and komenda.startswith("S "):   # 1. Alicat odpowiada, ale nie zmienia nastawy
            return a.ramka()
        if komenda.startswith("S "):
            a.setpoint = float(komenda[2:])
        elif komenda == "HC":
            a.hold = True
        elif komenda == "C":
            a.hold = False
        elif komenda != "":
            return f"{unit} ?"
        return a.ramka()

    def wyslij_wiele(self, unit, komenda, timeout=0.3, maks_linii=60):
        a = self._alicat(unit)
        assert komenda == "??M*"
        return [f"{unit} M00 Alicat Scientific", f"{unit} M05 Model Number {a.model}",
                f"{unit} M06 Serial Number {a.numer}", f"{unit} M10 Software Version 10v23.0-R24"]


class Swiat:
    """Wszystkie udawane porty + lista portów 'widocznych w systemie' (można podłączać i odłączać)."""

    def __init__(self, *magistrale):
        self.magistrale = {m.nazwa: m for m in magistrale}
        self.widoczne = [m.nazwa for m in magistrale]

    def lista_portow(self):
        return list(self.widoczne)

    def nowy_port(self, nazwa, baud):
        m = self.magistrale[nazwa]
        if baud != m.baudrate:                 # zły baudrate: nikt nie odpowiada
            return UdawanaMagistrala(nazwa)
        return m

    def podlacz(self, m):
        self.magistrale[m.nazwa] = m
        self.widoczne.append(m.nazwa)

    def odlacz(self, nazwa):
        self.widoczne.remove(nazwa)
        self.magistrale[nazwa].alicaty = {}          # wyjęty kabel: nikt już nie odpowiada


class UdawanyMenedzer:
    def __init__(self, swiat):
        self.swiat = swiat
        self.porty = {}

    def pobierz(self, nazwa, baudrate=19200):
        return self.porty.setdefault(nazwa, self.swiat.magistrale[nazwa])

    def zamknij_wszystkie(self):
        pass


async def czekaj(warunek, limit=4.0):
    koniec = asyncio.get_running_loop().time() + limit
    while not warunek():
        if asyncio.get_running_loop().time() > koniec:
            raise AssertionError("minął czas oczekiwania na warunek")
        await asyncio.sleep(0.02)


def nowy_system(swiat, konfig=None, warunki=None):
    katalog = tempfile.mkdtemp()
    pk, pw = os.path.join(katalog, "k.json"), os.path.join(katalog, "w.json")
    if konfig is not None:
        json.dump(konfig, open(pk, "w"))
    if warunki is not None:
        json.dump(warunki, open(pw, "w"))
    wyslane = []

    async def wysylaj(m):
        wyslane.append(m)

    s = sysmod.System(pk, pw, wysylaj, katalog_pomiarow=os.path.join(katalog, "pom"),
                      lista_portow=swiat.lista_portow, nowy_port=swiat.nowy_port, skan_okres=0.05)
    s.porty = UdawanyMenedzer(swiat)
    return s, wyslane, pk, pw, katalog
