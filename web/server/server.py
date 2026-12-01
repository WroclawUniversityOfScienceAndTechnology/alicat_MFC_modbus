"""
server.py - serwer WWW i WebSocket.

Wysyła stronę z interfejsem (index.html i pliki z static/ obok tego pliku), a przez /ws przekazuje
wiadomości między przeglądarkami a rdzeniem programu (web.system.system.System).
"""
import argparse
import asyncio
import json
import logging
import pathlib
import sys
import webbrowser

from aiohttp import WSMsgType, web

from web.system.system import System

HOST = "127.0.0.1"
PORT = 8765
KATALOG_WWW = pathlib.Path(__file__).parent      # index.html i static/

log = logging.getLogger("serwer")

KONFIGURACJA = "config/server.json"


@web.middleware
async def bez_pamieci_podrecznej(request, handler):
    odpowiedz = await handler(request)
    odpowiedz.headers["Cache-Control"] = "no-store"
    return odpowiedz


async def strona(request):
    return web.Response(body=(KATALOG_WWW / "index.html").read_bytes(), content_type="text/html", charset="utf-8")


async def websocket(request):
    ws = web.WebSocketResponse(heartbeat=20)
    await ws.prepare(request)
    system = request.app["system"]
    klienci = request.app["klienci"]
    klienci.add(ws)
    await ws.send_str(json.dumps(system.stan_poczatkowy()))
    try:
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            try:
                odpowiedz = await system.obsluz(json.loads(msg.data))
            except Exception as e:
                log.exception("Błąd obsługi wiadomości")
                odpowiedz = {"typ": "blad", "komunikat": f"Błąd serwera: {e}"}
            if odpowiedz:
                await ws.send_str(json.dumps(odpowiedz))
    finally:
        klienci.discard(ws)
    return ws


def utworz_aplikacje(plik_konfiguracji, plik_warunkow, katalog_pomiarow="pomiary",
                     host=HOST, port=PORT, otworz_przegladarke=True):
    klienci = set()

    async def rozglos(wiadomosc):
        tekst = json.dumps(wiadomosc)
        for ws in list(klienci):
            try:
                await ws.send_str(tekst)
            except Exception:
                klienci.discard(ws)

    async def przy_starcie(app):
        app["system"] = System(plik_konfiguracji=plik_konfiguracji, plik_warunkow=plik_warunkow,
                               wysylaj=rozglos, katalog_pomiarow=katalog_pomiarow)
        await app["system"].start()
        if otworz_przegladarke:
            asyncio.get_running_loop().call_later(1.0, webbrowser.open, f"http://{host}:{port}")

    async def przy_zamknieciu(app):
        await app["system"].zatrzymaj()

    app = web.Application(middlewares=[bez_pamieci_podrecznej])
    app["klienci"] = klienci
    app.router.add_get("/", strona)
    app.router.add_get("/ws", websocket)
    app.router.add_static("/static/", KATALOG_WWW / "static")
    app.on_startup.append(przy_starcie)
    app.on_cleanup.append(przy_zamknieciu)
    return app


def uruchom(plik_konfiguracji, plik_warunkow, katalog_pomiarow="pomiary",
            host=HOST, port=PORT, otworz_przegladarke=True):
    app = utworz_aplikacje(plik_konfiguracji, plik_warunkow, katalog_pomiarow, host, port, otworz_przegladarke)
    web.run_app(app, host=host, port=port)


def plik_warunkow(plik_konfiguracji):
    """config/server.json -> config/server_conditions.json (nastawy trybów, zapisują się same)."""
    sciezka = pathlib.Path(plik_konfiguracji)
    return str(sciezka.with_name(sciezka.stem + "_conditions.json"))


def utworz_parser():
    parser = argparse.ArgumentParser(prog="web.server.server", description="Serwer z interfejsem w przeglądarce.")
    parser.add_argument("--config", default=KONFIGURACJA, help="plik konfiguracji (domyślnie %(default)s)")
    parser.add_argument("--pomiary", default="pomiary", help="katalog na pliki CSV (domyślnie %(default)s)")
    parser.add_argument("--host", default=HOST)
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--bez-przegladarki", action="store_true", help="nie otwieraj przeglądarki automatycznie")
    return parser


def main(argv=None):
    args = utworz_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    uruchom(args.config, plik_warunkow(args.config), args.pomiary, args.host, args.port, not args.bez_przegladarki)
    return 0


if __name__ == "__main__":
    sys.exit(main())
