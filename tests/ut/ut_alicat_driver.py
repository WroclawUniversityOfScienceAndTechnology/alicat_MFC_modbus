"""
ut_alicat_driver.py - parsowanie ramek Alicata.
"""
from web.scanner import scanner as alicat_driver


def test_blad_komunikacji():
    try:
        alicat_driver.parsuj("A bzdura", "A")
        raise AssertionError
    except alicat_driver.AlicatBlad:
        pass
    d = alicat_driver.parsuj("A +014.74 +025.31 +0000.0 +0000.0 +0200.0 +0000000    Air HLD", "A")
    assert d["setpoint"] == 200.0 and d["flagi"] == ["HLD"]
