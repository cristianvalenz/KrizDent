"""
Lo usa iniciar.bat: abre el navegador cuando KrizDent ya responde.

    python abrir_navegador.py          espera hasta un minuto y abre
    python abrir_navegador.py --ya     abre solo si ya estaba encendido (si no, sale con 1)
"""

import sys
import time
import urllib.request
import webbrowser

DIRECCION = "http://localhost:5000/"


def encendido() -> bool:
    # Sin proxy: es esta misma PC. El nombre descarta otro programa en el puerto.
    abridor = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with abridor.open("http://127.0.0.1:5000/", timeout=2) as r:
            return "KrizDent" in r.read().decode("utf-8", "replace")
    except (OSError, ValueError):
        return False


def main() -> int:
    limite = time.monotonic() + (0 if "--ya" in sys.argv else 60)
    while not encendido():
        if time.monotonic() >= limite:
            return 1
        time.sleep(0.5)
    webbrowser.open(DIRECCION)
    return 0


if __name__ == "__main__":
    sys.exit(main())
