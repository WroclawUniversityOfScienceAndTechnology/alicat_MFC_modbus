"""
conftest.py - wspólne ustawienia testów.

- gdy nie ma pyserial, podstawia atrapę (testy nie wymagają sprzętu ani biblioteki)
- uruchamia testy napisane jako `async def` bez dodatkowych wtyczek
- skraca okresy pętli programu, żeby testy trwały sekundy
"""
import asyncio
import inspect

import pytest

try:
    import serial  # noqa: F401
except ImportError:
    from tests.helpers.serial_stub import zainstaluj_atrape

    zainstaluj_atrape()


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem):
    if inspect.iscoroutinefunction(pyfuncitem.obj):
        argumenty = {n: pyfuncitem.funcargs[n] for n in pyfuncitem._fixtureinfo.argnames}
        asyncio.run(pyfuncitem.obj(**argumenty))
        return True
    return None


@pytest.fixture(autouse=True)
def krotkie_okresy(monkeypatch):
    from web.system import system

    monkeypatch.setattr(system, "OKRES", 0.05)
    monkeypatch.setattr(system, "OKRES_ROZLACZONY", 0.1)
    monkeypatch.setattr(system, "SKAN_PUSTE_OKRES", 0.15)
