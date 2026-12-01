"""
web - program do sterowania masowymi regulatorami przepływu gazu Alicat z przeglądarki.

Podział na pakiety:
  scanner  - rozmowa z urządzeniem (port szeregowy) i wyszukiwanie Alicatów
  control  - obliczenia trybów pracy i wykrywanie awarii komunikacji
  system   - rdzeń: stan urządzeń, pętle regulacji, pliki konfiguracji, zapis pomiarów
  server   - serwer WWW/WebSocket i interfejs w przeglądarce
"""
