"""
simulation_app.py - udaje dwa Alicaty, żeby serwer działał bez sprzętu.

Uruchamia serwer TCP na 127.0.0.1:9100 z protokołem Alicata (simulator.py): Unit ID A (1000 sccm)
i B (5000 sccm), a potem serwer WWW z plikiem config/simulation.json.
"""
import logging
import pathlib
import subprocess
import sys
import threading

from simulation.simulator import SerwerAlicatow, SymulowanyAlicat, petla_fizyki

HOST = "127.0.0.1"
PORT_ALICATOW = 9100
KATALOG = pathlib.Path(__file__).resolve().parents[1]
KONFIGURACJA_SYMULATORA = str(KATALOG / "config" / "simulation.json")

ALICATY = [
    {"unit": "A", "full_scale": 1000},
    {"unit": "B", "full_scale": 5000},
]


def main():
    logging.basicConfig(level=logging.INFO)
    alicaty = [SymulowanyAlicat(a["unit"], a["full_scale"]) for a in ALICATY]
    stop = threading.Event()

    tcp = SerwerAlicatow((HOST, PORT_ALICATOW), alicaty)
    threading.Thread(target=tcp.serve_forever, daemon=True).start()
    threading.Thread(target=petla_fizyki, args=(alicaty, stop), daemon=True).start()
    print(f"Alicaty (symulacja): socket://{HOST}:{PORT_ALICATOW}   Unit ID: "
          + ", ".join(a["unit"] for a in ALICATY))

    serwer = subprocess.Popen([sys.executable, "-m", "web.server.server", "--config", KONFIGURACJA_SYMULATORA],
                             cwd=KATALOG)
    try:
        serwer.wait()
        print("Serwer zakończył działanie, zatrzymuję symulator.")
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        tcp.shutdown()
        if serwer.poll() is None:
            serwer.terminate()
            try:
                serwer.wait(timeout=10)
            except subprocess.TimeoutExpired:
                serwer.kill()


if __name__ == "__main__":
    main()
