"""
ut_skaner.py - rozpoznawanie modelu, zakresu i Unit ID.
"""
from web.scanner import scanner as skaner
from web.scanner.scanner import PortBlad
from tests.helpers.fakes import UdawanaMagistrala, UdawanyAlicat


def UdawaneMagistralaZajeta():
    return UdawanaMagistrala("COM5", UdawanyAlicat("A"), zajety=True)


def test_skaner_parsowanie():
    assert skaner.zakres_z_modelu("MC-1SLPM-D-DB9M-PCV10") == 1000.0
    assert skaner.zakres_z_modelu("MC-100SCCM-D") == 100.0
    assert skaner.zakres_z_modelu("MC-0.5SLPM-D") == 500.0
    assert skaner.zakres_z_modelu("MC-10SLPM-D") == 10000.0
    assert skaner.zakres_z_modelu("COS-MODEL") is None and skaner.zakres_z_modelu(None) is None
    info = skaner.parsuj_info(["A M00 Alicat Scientific", "A M05 Model Number MC-1SLPM-D-DB9M-PCV10",
                               "A M06 Serial Number 123456", "A M10 Software Version 10v23.0-R24"])
    assert info["model"] == "MC-1SLPM-D-DB9M-PCV10" and info["numer_seryjny"] == "123456"
    assert info["firmware"] == "10v23.0-R24" and info["zakres_sccm"] == 1000.0
    inny = skaner.parsuj_info(["A M01 MC-5SLPM-D wyprodukowany 2020"])     # bez etykiet: model po wzorze
    assert inny["model"] == "MC-5SLPM-D" and inny["zakres_sccm"] == 5000.0
    pusty = skaner.parsuj_info([])
    assert pusty["model"] is None and pusty["zakres_sccm"] is None
    assert skaner.klucz_portu("COM2") < skaner.klucz_portu("COM10")
    m = UdawanaMagistrala("COM4", UdawanyAlicat("A"), UdawanyAlicat("D"))
    assert skaner.sonduj(m) == ["A", "D"]
    try:
        skaner.sonduj(UdawaneMagistralaZajeta())
        raise AssertionError("port zajęty powinien przerwać szukanie")
    except PortBlad:
        pass
