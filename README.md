# application

## Opis

Ten program (katalog `application/`) służy do sterowania masowymi regulatorami przepływu gazu **Alicat** (seria MC) z komputera,
przez port szeregowy RS-232. Obsługuje się go w przeglądarce: program uruchamia lokalny serwer, a strona z interfejsem
pokazuje pomiary na żywo, pozwala zadawać przepływ i zapisuje wyniki do plików CSV.

Program powstał w ramach pracy inżynierskiej o programowanym układzie regulacji przepływu gazu w procesie
**reaktywnego napylania magnetronowego**. W takim procesie skład atmosfery gazowej w komorze decyduje o właściwościach
osadzanej warstwy, a niewielkie zmiany przepływu gazu reaktywnego potrafią mocno zmienić warunki wyładowania.
Dlatego przepływ trzeba nie tylko ustawić, ale też powiązać z tym, co dzieje się w plazmie, czyli z parametrami
zasilacza magnetronu (napięciem, prądem i mocą). Program łączy te dwie rzeczy: czyta dane zasilacza i na ich
podstawie ustawia lub koryguje przepływ w regulatorze Alicat.

Można go używać także bez zasilacza i bez napylania, jako zwykłego panelu do sterowania przepływem jednego lub kilku
Alicatów.

### Co potrafi

- Sam wyszukuje podłączone Alicaty na portach COM, odczytuje ich model, numer seryjny i zakres, a po przełożeniu kabla
  na inny port rozpoznaje je ponownie.
- Obsługuje kilka regulatorów naraz (osobne kable albo kilka urządzeń na jednej magistrali RS-485).
- Daje trzy tryby pracy każdego regulatora:
  - **skokowy**: stały przepływ zadany wartością,
  - **liniowy**: przepływ wynika z mocy zasilacza według wzoru `y = a·x + b`,
  - **PWM**: przepływ przełącza się okresowo między wartością wysoką i niską.
- Rysuje wykres przepływu i nastawy na żywo oraz zapisuje pomiary do pliku CSV (opcjonalnie także wykres jako PNG).
- Pozwala ograniczyć sumaryczny przepływ ze wszystkich regulatorów.
- Wykrywa awarie komunikacji (brak odpowiedzi, utrata połączenia, nieprzyjęta nastawa) i pokazuje, co zrobić.
- Ma symulator, więc można go uruchomić i przetestować bez sprzętu.

## Jak to działa

```
 przeglądarka  <-- WebSocket -->  serwer (aiohttp)  -->  rdzeń programu  -->  port szeregowy  -->  Alicat
 (interfejs)                      web/server              web/system            web/scanner
                                                              |
                                                       tryby, awarie
                                                       web/control
```

- **Komunikacja z urządzeniem:** protokół tekstowy (ASCII) Alicata przez RS-232 (domyślnie 19200 bodów, potem 9600).
  Nie jest to Modbus, mimo takiej nazwy repozytorium.
- **Dane zasilacza:** napięcie, prąd i maksymalną moc można wpisać w oknie „Zasilacz” na stronie, albo przesłać z innego
  programu przez WebSocket (wiadomość `{"typ": "zasilacz", "napiecie": ..., "prad": ..., "p_max": ...}`).
- **Wartości wewnątrz programu** są liczone w procentach zakresu urządzenia, więc ten sam kod działa dla Alicata
  1000 sccm i dla 10 SLPM. Przeliczenie na jednostki urządzenia następuje tuż przed wysłaniem komendy.

## Wymagania

- Python 3.10 lub nowszy (testy przechodzą na Pythonie 3.13)
- biblioteki `aiohttp` i `pyserial`
- do pracy z prawdziwym regulatorem: Alicat serii MC z gniazdem DB9 oraz adapter USB–RS-232.


## Instalacja

Sposób 1, zwykły (pip), Windows PowerShell:

```powershell
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Polecenie `Set-ExecutionPolicy` pozwala uruchomić skrypt aktywujący tylko w bieżącym oknie PowerShella
(bez niego Windows może zablokować `Activate.ps1`). Po aktywacji na początku linii pojawia się `(.venv)`.
Środowiska nie trzeba aktywować: można też wywoływać `.venv\Scripts\python.exe -m pip install -r requirements.txt`
oraz `.venv\Scripts\python.exe run.py -s`. Można je też pominąć i zainstalować biblioteki
w systemowym Pythonie (`pip install -r requirements.txt`).

Linux i macOS:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Uruchomienie

Wszystkie polecenia uruchamia się z katalogu `application/` (tam, gdzie leży `run.py`).

Z prawdziwymi Alicatami:

```bash
python run.py -s
```

Otworzy się przeglądarka z adresem http://127.0.0.1:8765.

Bez sprzętu (symulator):

```bash
python run.py -m
```

Symulator uruchamia dwa udawane Alicaty (A: 1000 sccm, B: 5000 sccm) i serwer, który je znajduje tak samo jak
prawdziwe. Zatrzymanie: Ctrl+C. Symulator nie udaje zasilacza: napięcie, prąd i maksymalną moc wpisuje się ręcznie
w oknie „Zasilacz”.

## Jak program znajduje urządzenia

Co 3 sekundy serwer sprawdza listę portów COM (`serial.tools.list_ports`). Na każdym nowym porcie:

1. Pyta po kolei `A\r`, `B\r`, ..., `Z\r` (zwykły odczyt, nic nie ustawia). Kto odpowie ramką Alicata, ten jest.
   Najpierw próbuje 19200 bodów, potem 9600. Kilka Alicatów na jednym kablu (RS-485) wychodzi z tego samo,
   bo każdy ma inny Unit ID.
2. Od każdego znalezionego czyta dane producenta (`<ID>??M*`): model, numer seryjny i wersję oprogramowania.
3. Z nazwy modelu wyciąga zakres (np. `MC-1SLPM-D-...` to 1 SLPM, czyli 1000 sccm).
4. Dopisuje urządzenie do ekranu. Nazwa, zakres, jednostka i limit bezpieczeństwa są zapamiętywane w
   `config/server.json` pod numerem seryjnym, więc po przełożeniu kabla na inny port te same ustawienia wracają.

Po wyjęciu kabla Alicat robi się szary („rozłączony”), a regulacja jest wyłączona. Po ponownym podłączeniu (nawet pod
innym COM) urządzenie wraca samo. Przycisk „Szukaj ponownie” sprawdza wszystkie porty od nowa. Port zajęty przez inny
program jest zgłaszany pod paskiem połączenia.

**Uwaga:** skaner wysyła tekst `A\r`...`Z\r` do każdego portu COM. Jeśli do komputera jest podłączone inne urządzenie
z portem szeregowym (np. zasilacz magnetronu), wyłącz je ze skanowania w `config/server.json`:
`"ignoruj_porty": ["COM9"]`, albo ogranicz szukanie do wybranych portów: `"tylko_porty": ["COM3", "COM6"]`.

## Tryby pracy

Wartości można wpisywać w jednostkach urządzenia (np. sccm) albo w procentach zakresu. Przełącznik jest nad trybami.
Wpisane wartości zaczynają działać dopiero po kliknięciu „Start regulacji” (albo przycisku Start na wykresie).

| Tryb | Co robi |
|---|---|
| skokowy | utrzymuje stałą wartość; gdy zasilacz podaje dane, wolna korekta całkująca (maks. ±5 %) dociąga zmierzony przepływ do celu |
| liniowy | `y = a·x + b`, gdzie x to moc zasilacza w %, a y to przepływ; w jednostkach: a to sccm na 1 % mocy, b to sccm przy mocy 0 |
| PWM | przepływ przełącza się między wartością wysoką i niską (okres i wypełnienie) |

Nastawa jest ograniczona do limitu bezpieczeństwa urządzenia, a najmniejsza niezerowa nastawa to 0,01 % zakresu
(stała `MIN_PCT` w `web/control/control.py`). Producent gwarantuje regulację od 0,5 % zakresu, więc
nastawy poniżej tej wartości są mało dokładne.

## Wykres i zapis pomiarów

Wykres zaczyna się od zera przy pierwszym początku przepływu: po „Start regulacji” albo „Otwórz zawór”, albo gdy
zmierzony przepływ przekroczy 0,5 % zakresu. Równolegle zapisuje się plik CSV w katalogu `pomiary/`
(np. `A_20261119_235533.csv`). Wykres można otworzyć w osobnej karcie przeglądarki („Wykres w nowej zakładce”).

- „Zapisz…”: zapisuje to, co widać na wykresie, jako CSV (do Excela) albo obraz PNG.
- „Wyczyść”: kasuje wykres i czeka na nowy początek przepływu.
- „Odśwież”: kończy ten pomiar i od razu zaczyna nowy.
- „Zakres X / Y”: ustawia przedział osi (puste pole to zakres automatyczny). Wykres trzyma do 50000 punktów.

## Zabezpieczenia

- Zmiana trybu, Stop i zamknięcie programu: nastawa 0 i zawór zamknięty.
- Pięć błędów komunikacji z rzędu: regulacja wyłączona, urządzenie oznaczone jako rozłączone.
- Zmiana zakresu urządzenia zatrzymuje jego regulację (procenty zmieniają wtedy znaczenie).
- Ograniczenie sumy przepływu ze wszystkich Alicatów (okno „Zużycie gazu”).

## Struktura projektu

```
application/
├── run.py                      pomocnik: uruchamianie, testy, formatowanie
├── config/
│   ├── server.json               ustawienia Alicatów i opcje szukania (praca ze sprzętem)
│   └── simulation.json           to samo dla symulatora
├── web/
│   ├── server/
│   │   ├── server.py             serwer WWW i WebSocket (aiohttp); obok index.html i static/ z interfejsem
│   │   └── static/               style.css i app.js
│   ├── scanner/
│   │   └── scanner.py            port szeregowy, komendy i ramki Alicata; lista portów COM, szukanie Unit ID
│   ├── control/
│   │   └── control.py            tryby skokowy / liniowy / PWM (w % zakresu) oraz scenariusze awarii komunikacji
│   └── system/
│       └── system.py             rdzeń: stałe, pliki JSON, stan urządzenia, pętle regulacji, zapis CSV, wiadomości
├── simulation/
│   ├── simulator.py              udawane Alicaty (protokół Alicata przez gniazdo TCP)
│   └── simulation_app.py         uruchamia symulator razem z serwerem
├── tests/                      testy: ut/ (jednostkowe), it/ (integracyjne), helpers/ (udawany sprzęt)
├── requirements.txt            zależności do instalacji przez pip
└── README.md
```


### Pliki konfiguracji

| Plik | Zawartość |
|---|---|
| `config/server.json` | ustawienia zapamiętane dla każdego Alicata (nazwa, zakres, jednostka, limit) oraz opcje wyszukiwania |
| `config/simulation.json` | to samo dla trybu symulatora |
| `config/server_conditions.json`, `config/simulation_conditions.json` | nastawy trybów, zapisują się same przy każdej zmianie (pliki nie są w repozytorium) |

## Testy i jakość kodu

Testy działają bez sprzętu: porty szeregowe są udawane, a testy integracyjne używają symulatora Alicatów na gnieździe
TCP.

```bash
python run.py -u        # testy jednostkowe (tests/ut)
python run.py -t        # testy integracyjne (tests/it)
python run.py -f        # formatowanie (isort + black)
python run.py -l        # kontrola stylu (flake8)
python run.py -a        # formatowanie, styl i wszystkie testy
```

Bezpośrednio: `python -m pytest`. Narzędzia do formatowania i stylu (pytest, black, isort, flake8, pre-commit) instaluje się osobno: `pip install pytest black isort flake8 pre-commit`.
Do repozytorium dołączono konfigurację `pre-commit` (`.pre-commit-config.yaml`):

```bash
pre-commit install              # raz, po sklonowaniu repozytorium
pre-commit run --all-files      # ręczne uruchomienie kontroli
```

## Komunikaty WebSocket

Interfejs rozmawia z serwerem przez `/ws`, wiadomościami JSON z polem `typ`.

| Od przeglądarki do serwera | Znaczenie |
|---|---|
| `ustaw_tryb`, `ustaw_warunki` | wybór trybu i wpisanie jego wartości |
| `start`, `stop` | start i zatrzymanie regulacji jednego Alicata |
| `zawor` | otwarcie lub zamknięcie zaworu |
| `limit_sumy` | włączenie i ustawienie limitu sumy przepływów |
| `zasilacz` | dane zasilacza (napięcie, prąd, moc lub moc w %) |
| `ustaw_urzadzenie`, `dodaj_urzadzenie`, `usun_urzadzenie` | zarządzanie urządzeniami |
| `wyczysc`, `odswiez`, `skanuj` | czyszczenie wykresu, nowy pomiar, ponowne szukanie portów |

Serwer odpowiada wiadomościami m.in. `stan_poczatkowy`, `pomiar`, `regulacja`, `urzadzenie_dodane`,
`urzadzenie_stan`, `skanowanie` i `blad`.
