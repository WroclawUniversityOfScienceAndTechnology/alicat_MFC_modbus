"""
serial_stub.py - atrapa biblioteki pyserial dla środowisk, w których jej nie ma.

Obsługuje adresy socket://host:port, czyli to, czego używa symulator Alicatów.
Na prawdziwym komputerze z zainstalowanym pyserial ten plik nie jest używany.
"""
import socket
import sys
import types


class _Gniazdo:
    """Udaje obiekt serial.Serial dla adresów socket://host:port."""

    def __init__(self, url, timeout=0.5, **kw):
        host, port = url[len("socket://"):].split(":")
        self.s = socket.create_connection((host, int(port)))
        self._timeout = timeout
        self.s.settimeout(timeout)
        self.is_open = True
        self.rts = self.dtr = None

    def reset_input_buffer(self):
        self.s.setblocking(False)
        try:
            while self.s.recv(4096):
                pass
        except (BlockingIOError, OSError):
            pass
        self.s.settimeout(self._timeout)

    @property
    def timeout(self):
        return self._timeout

    @timeout.setter
    def timeout(self, v):
        self._timeout = v
        self.s.settimeout(v)

    def write(self, dane):
        self.s.sendall(dane)

    def read_until(self, koniec):
        wynik = b""
        try:
            while not wynik.endswith(koniec):
                bajt = self.s.recv(1)
                if not bajt:                       # połączenie zamknięte
                    break
                wynik += bajt
        except (socket.timeout, OSError):
            pass
        return wynik

    def close(self):
        self.is_open = False
        self.s.close()


def zainstaluj_atrape():
    sys.modules["serial"] = types.SimpleNamespace(
        Serial=None,
        serial_for_url=lambda url, **kw: _Gniazdo(url, kw.get("timeout", 0.5)),
        SerialException=OSError, EIGHTBITS=8, PARITY_NONE="N", STOPBITS_ONE=1)
