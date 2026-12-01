#!/usr/bin/env python3
"""
run.py - pomocnik do uruchamiania programu, testów i kontroli jakości kodu.

  python run.py -s     serwer z prawdziwymi Alicatami (opcje: --config, --pomiary, --host, --port, --bez-przegladarki)
  python run.py -m     symulator (bez sprzętu)
  python run.py -u     testy jednostkowe (tests/ut)
  python run.py -t     testy integracyjne (tests/it)
  python run.py -f     formatowanie (isort + black)
  python run.py -l     sprawdzenie stylu (flake8)
  python run.py -a     formatowanie, styl i wszystkie testy
"""
import argparse
import subprocess
import sys
from pathlib import Path

KATALOG = Path(__file__).resolve().parent
KOD = ["web", "simulation", "tests", "run.py"]


def uruchom(*polecenie):
    print("$", " ".join(polecenie))
    return subprocess.call(polecenie, cwd=KATALOG)


def utworz_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-s", "--serwer", action="store_true")
    parser.add_argument("-m", "--symulator", action="store_true")
    parser.add_argument("-u", "--unit", action="store_true")
    parser.add_argument("-t", "--integracyjne", action="store_true")
    parser.add_argument("-f", "--format", action="store_true")
    parser.add_argument("-l", "--lint", action="store_true")
    parser.add_argument("-a", "--wszystko", action="store_true")
    return parser


def main():
    args, reszta = utworz_parser().parse_known_args()
    py = sys.executable
    kody = []
    if args.serwer:
        kody.append(uruchom(py, "-m", "web.server.server", *reszta))
    if args.symulator:
        kody.append(uruchom(py, "-m", "simulation.simulation_app"))
    if args.format or args.wszystko:
        kody.append(uruchom(py, "-m", "isort", *KOD))
        kody.append(uruchom(py, "-m", "black", *KOD))
    if args.lint or args.wszystko:
        kody.append(uruchom(py, "-m", "flake8", *KOD))
    if args.unit or args.wszystko:
        kody.append(uruchom(py, "-m", "pytest", "tests/ut"))
    if args.integracyjne or args.wszystko:
        kody.append(uruchom(py, "-m", "pytest", "tests/it"))
    if not kody:
        utworz_parser().print_help()
        return 0
    return 1 if any(kody) else 0


if __name__ == "__main__":
    sys.exit(main())
