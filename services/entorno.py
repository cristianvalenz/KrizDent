"""Carga la configuración antes de que nadie la lea."""

from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent


def cargar() -> None:
    """
    Primero .env.local (pruebas en esta PC, lo escribe preparar_base.py) y
    después .env. Lo que ya está definido no se pisa, así que .env.local manda
    mientras exista; en un servidor mandan las variables del propio servicio.
    """
    load_dotenv(RAIZ / ".env.local")
    load_dotenv(RAIZ / ".env")
