"""Para publicar en un servidor Linux:  gunicorn app:app"""

import os

# Un solo proceso con varios hilos: el límite de intentos de ingreso se cuenta en
# memoria, y con varios procesos cada uno llevaría su propia cuenta.
workers = 1
threads = 8
timeout = 60
bind = f"0.0.0.0:{os.getenv('PORT', '8000')}"
