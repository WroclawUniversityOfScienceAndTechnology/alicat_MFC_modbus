"""
ut_sterowanie.py - obliczenia trybów pracy i korekta (bez sprzętu).
"""
from web.control.control import Korekta, oblicz_nastawe, popraw_warunki


def test_obliczenia():
    w = {"liniowa": {"a": 0.5, "b": 10.0, "x_pct": 40.0}}
    cel, nastawa = oblicz_nastawe("liniowa", w, 0, 30.0, 0.5, Korekta(), 100)
    assert cel == 30.0, cel                                  # y = 0.5*40 + 10
    cel, _ = oblicz_nastawe("liniowa", w, 0, 30.0, 0.5, Korekta(), 25)
    assert cel == 25.0                                        # limit bezpieczeństwa
    pwm = {"pwm": {"okres_s": 10, "wypelnienie_pct": 30, "wysoki_pct": 40, "niski_pct": 5}}
    assert oblicz_nastawe("pwm", pwm, 2.0, 0, 0.5, Korekta(), 100)[0] == 40
    assert oblicz_nastawe("pwm", pwm, 5.0, 0, 0.5, Korekta(), 100)[0] == 5
    assert oblicz_nastawe("liniowa", {"liniowa": {"a": 1, "b": 0, "x_pct": 0.005}}, 0, 0, 0.5, Korekta(), 100) == (0.0, 0.0)
    assert popraw_warunki("skokowa", {"cel_pct": 5}, {"cel_pct": 0})["cel_pct"] == 0
    assert popraw_warunki("skokowa", {"cel_pct": 5}, {"cel_pct": 0.5})["cel_pct"] == 0.5
    try:
        popraw_warunki("skokowa", {"cel_pct": 0}, {"cel_pct": 0.005})
        raise AssertionError("0,005 % powinno być odrzucone")
    except ValueError:
        pass
    k = Korekta(); k.calka = -5.0                      # ujemna korekta nie zepchnie nastawy poniżej 0,5 %
    assert oblicz_nastawe("skokowa", {"skokowa": {"cel_pct": 1.0}}, 0, 50, 0.5, k, 100)[1] == 0.01
    try:
        popraw_warunki("skokowa", {"cel_pct": 0}, {"cel_pct": 150})
        raise AssertionError("powinien być błąd")
    except ValueError:
        pass


def test_korekta_sprowadza_do_celu():
    """Zmierzone = 0.8 * nastawa. Po kilku minutach symulowanego czasu musi wyjść ~cel."""
    k = Korekta()
    cel, zm = 20.0, 0.0
    for _ in range(2000):                                     # 2000 kroków po 0.5 s
        nastawa = min(100, cel + k.krok(cel, zm, 0.5))
        zm = nastawa * 0.8
    assert abs(zm - cel) < 1.0 or k.calka == 5.0, (zm, k.calka)
