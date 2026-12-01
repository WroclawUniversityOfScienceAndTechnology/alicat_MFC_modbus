"""
scanner.py - rozmowa z Alicatem przez port szeregowy i wyszukiwanie Alicatów na portach COM.

Część pierwsza: port szeregowy, komendy i ramki Alicata (dawniej alicat_driver.py).
Część druga: lista portów COM, szukanie Unit ID, odczyt modelu i zakresu (dawniej skaner.py).
"""
import logging
import re
import string
import threading

import serial

log = logging.getLogger("skaner")


class AlicatBlad(Exception):
    pass


class PortBlad(AlicatBlad):
    pass


class BrakOdpowiedzi(AlicatBlad):
    pass


class Port:

    def __init__(self, nazwa, baudrate=19200, timeout=0.5):
        self.nazwa = nazwa
        self.baudrate = baudrate
        self.timeout = timeout
        self.ser = None
        self.blokada = threading.Lock()

    def _otworz(self):
        if self.ser is not None and self.ser.is_open:
            return
        try:
            self.ser = serial.serial_for_url(
                self.nazwa,
                baudrate=self.baudrate,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=self.timeout,
            )
        except (serial.SerialException, OSError) as e:
            self.ser = None
            raise PortBlad(f"Nie można otworzyć {self.nazwa}: {e}") from e
        try:
            self.ser.rts = False
            self.ser.dtr = False
        except (AttributeError, NotImplementedError, OSError):
            pass

    def zamknij(self):
        with self.blokada:
            if self.ser is not None and self.ser.is_open:
                self.ser.close()
            self.ser = None

    def _na_czas(self, timeout):
        stary = self.ser.timeout
        if timeout is not None:
            self.ser.timeout = timeout
        return stary

    def _awaria_portu(self, e):
        try:
            self.ser.close()
        except Exception:
            pass
        self.ser = None
        raise PortBlad(f"Błąd portu {self.nazwa}: {e}") from e

    def wyslij(self, unit, komenda, timeout=None):
        with self.blokada:
            self._otworz()
            stary = self._na_czas(timeout)
            try:
                self.ser.reset_input_buffer()
                self.ser.write((unit + komenda + "\r").encode("ascii"))
                surowa = self.ser.read_until(b"\r")
            except (serial.SerialException, OSError) as e:
                self._awaria_portu(e)
            finally:
                if self.ser is not None:
                    self.ser.timeout = stary
        if not surowa.endswith(b"\r"):
            raise BrakOdpowiedzi(f"Brak odpowiedzi (timeout) na {unit}{komenda}")
        tekst = surowa.decode("ascii", errors="replace").strip()
        if not tekst:
            raise BrakOdpowiedzi("Pusta odpowiedź")
        return tekst

    def wyslij_wiele(self, unit, komenda, timeout=0.3, maks_linii=60):
        linie = []
        with self.blokada:
            self._otworz()
            stary = self._na_czas(timeout)
            try:
                self.ser.reset_input_buffer()
                self.ser.write((unit + komenda + "\r").encode("ascii"))
                while len(linie) < maks_linii:
                    surowa = self.ser.read_until(b"\r")
                    if not surowa.endswith(b"\r"):
                        break
                    tekst = surowa.decode("ascii", errors="replace").strip()
                    if tekst:
                        linie.append(tekst)
            except (serial.SerialException, OSError) as e:
                self._awaria_portu(e)
            finally:
                if self.ser is not None:
                    self.ser.timeout = stary
        return linie


class MenedzerPortow:

    def __init__(self):
        self.porty = {}

    def pobierz(self, nazwa, baudrate=19200):
        if nazwa not in self.porty:
            self.porty[nazwa] = Port(nazwa, baudrate)
        return self.porty[nazwa]

    def zamknij_wszystkie(self):
        for port in self.porty.values():
            port.zamknij()


def parsuj(tekst, unit):
    czesci = tekst.split()
    if len(czesci) < 7 or czesci[0] != unit:
        raise AlicatBlad(f"Nieprawidłowa ramka: {tekst!r}")
    liczby, slowa = [], []
    for c in czesci[1:]:
        try:
            liczby.append(float(c))
        except ValueError:
            slowa.append(c)
    if len(liczby) < 5:
        raise AlicatBlad(f"Za mało wartości w ramce: {tekst!r}")
    return {
        "cisnienie": liczby[0],
        "temperatura": liczby[1],
        "przeplyw_obj": liczby[2],
        "przeplyw_mas": liczby[3],
        "setpoint": liczby[4],
        "totalizator": liczby[5] if len(liczby) > 5 else None,
        "gaz": slowa[0] if slowa else "",
        "flagi": slowa[1:],
    }


class Alicat:

    def __init__(self, port, unit):
        self.port = port
        self.unit = unit

    def _komenda(self, komenda):
        return parsuj(self.port.wyslij(self.unit, komenda), self.unit)

    def odczyt(self):
        return self._komenda("")

    def ustaw_przeplyw(self, wartosc):
        return self._komenda(f"S {wartosc:.3f}")

    def zamknij_zawor(self):
        return self._komenda("HC")

    def otworz_zawor(self):
        return self._komenda("C")

    def stop(self):
        self.ustaw_przeplyw(0.0)
        return self.zamknij_zawor()


# ====================================================================================================
# Wyszukiwanie Alicatów
# ====================================================================================================


log = logging.getLogger("skaner")

LITERY = string.ascii_uppercase
BAUDRATY = (19200, 9600)
TIMEOUT_SONDY = 0.15
TIMEOUT_INFO = 0.4
IGNORUJ_OPIS = ("bluetooth",)

JEDNOSTKI_NA_SCCM = {"SCCM": 1.0, "CCM": 1.0, "SLPM": 1000.0, "SLM": 1000.0, "LPM": 1000.0}


def lista_portow():
    try:
        from serial.tools import list_ports
    except ImportError:
        if not getattr(lista_portow, "ostrzezono", False):
            lista_portow.ostrzezono = True
            log.warning("Brak serial.tools.list_ports (pyserial): nie można wyszukać portów COM")
        return []
    nazwy = []
    for p in list_ports.comports():
        opis = f"{p.description or ''} {p.hwid or ''}".lower()
        if any(slowo in opis for slowo in IGNORUJ_OPIS):
            continue
        nazwy.append(p.device)
    return sorted(nazwy, key=klucz_portu)


def klucz_portu(nazwa):
    m = re.search(r"(\d+)\s*$", nazwa)
    return (re.sub(r"\d+\s*$", "", nazwa), int(m.group(1)) if m else 0)


def sonduj(port, litery=LITERY, timeout=TIMEOUT_SONDY):
    znalezione = []
    for litera in litery:
        try:
            parsuj(port.wyslij(litera, "", timeout=timeout), litera)
        except PortBlad:
            raise
        except AlicatBlad:
            continue
        znalezione.append(litera)
    return znalezione


def zakres_z_modelu(model):
    if not model:
        return None
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(SCCM|CCM|SLPM|SLM|LPM)\b", model, re.IGNORECASE)
    if not m:
        m = re.search(r"(\d+(?:[.,]\d+)?)(SCCM|CCM|SLPM|SLM|LPM)", model, re.IGNORECASE)
    if not m:
        return None
    return float(m.group(1).replace(",", ".")) * JEDNOSTKI_NA_SCCM[m.group(2).upper()]


_ETYKIETY = (
    ("model", re.compile(r"^model(\s*(number|no\.?|nr))?\s*[:=]?\s*", re.IGNORECASE)),
    ("numer_seryjny", re.compile(r"^serial(\s*(number|no\.?|nr))?\s*[:=]?\s*", re.IGNORECASE)),
    ("firmware", re.compile(r"^(software|firmware)(\s*version)?\s*[:=]?\s*", re.IGNORECASE)),
)


def parsuj_info(linie):
    info = {"model": None, "numer_seryjny": None, "firmware": None,
            "zakres_sccm": None, "surowe": list(linie)}
    for linia in linie:
        tekst = re.sub(r"^\s*[A-Za-z]\s+M\d+\s+", "", linia).strip()
        for klucz, wzor in _ETYKIETY:
            if info[klucz] is None and wzor.match(tekst):
                wartosc = wzor.sub("", tekst).strip()
                if wartosc:
                    info[klucz] = wartosc
    if info["model"] is None:
        for linia in linie:
            m = re.search(r"\b[A-Z]{1,4}-\d+(?:[.,]\d+)?[A-Z]+[-/\w]*", linia)
            if m:
                info["model"] = m.group(0)
                break
    info["zakres_sccm"] = zakres_z_modelu(info["model"])
    return info


def identyfikuj(port, unit):
    try:
        linie = port.wyslij_wiele(unit, "??M*", timeout=TIMEOUT_INFO)
    except PortBlad:
        raise
    except AlicatBlad:
        linie = []
    info = parsuj_info(linie)
    log.info("Alicat %s: model=%s, nr seryjny=%s, firmware=%s (odpowiedź ??M*: %s)",
             unit, info["model"], info["numer_seryjny"], info["firmware"], linie)
    return info
