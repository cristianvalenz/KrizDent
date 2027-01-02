"""
Copias de seguridad de KrizDent (solo con PostgreSQL).

    python respaldar.py                        hace una copia ahora
    python respaldar.py --si-hace-falta        solo si hoy no hay ninguna (lo usa iniciar.bat)
    python respaldar.py --probar copia.zip     la restaura en una base nueva y cuenta los datos

La prueba pide la contraseña de «postgres», crea la base krizdent_restaurada y no
toca la base que está en uso.
"""

import argparse
import os
import sys
import tempfile
import zipfile
from getpass import getpass
from pathlib import Path
from urllib.parse import unquote, urlsplit

from services.entorno import RAIZ, cargar
from services.fechas import hoy
from services.respaldos import ejecutar, entorno_pg, hacer_copia, programa, ultima_copia

RESTAURADA = "krizdent_restaurada"


def _datos(url: str) -> dict:
    u = urlsplit(url)
    return {"host": u.hostname, "port": u.port or 5432, "user": unquote(u.username or ""),
            "password": unquote(u.password or ""), "dbname": unquote(u.path.lstrip("/"))}


def probar(copia: Path, datos: dict) -> None:
    import psycopg
    datos = {**datos, "user": "postgres",
             "password": os.getenv("PGPASSWORD") or getpass("Contraseña del usuario postgres: ")}
    with psycopg.connect(**{**datos, "dbname": "postgres"}, autocommit=True) as con:
        if con.execute("select 1 from pg_database where datname = %s", (RESTAURADA,)).fetchone():
            raise RuntimeError(f"Ya existe la base {RESTAURADA}. Bórrala o cámbiale el nombre antes de probar.")
        con.execute(f"create database {RESTAURADA} template template0 encoding 'UTF8'")
    datos["dbname"] = RESTAURADA
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(copia) as z:
        volcado = z.extract("base.dump", tmp)
        imagenes = sum(n.startswith("archivos/") for n in z.namelist())
        ejecutar([programa("pg_restore"), "--no-owner", "--exit-on-error", "--single-transaction",
                  f"--dbname={RESTAURADA}", volcado], env=entorno_pg(datos))
    with psycopg.connect(**datos) as con:
        for tabla in ("pacientes", "citas", "historial", "pagos"):
            print(f"  {tabla}: {con.execute(f'select count(*) from {tabla}').fetchone()[0]}")
    print(f"  archivos: {imagenes}\nLa copia se restauró bien en la base {RESTAURADA}.")


def main() -> int:
    p = argparse.ArgumentParser(description="Copias de seguridad de KrizDent.")
    p.add_argument("--si-hace-falta", action="store_true")
    p.add_argument("--probar", type=Path, metavar="COPIA.zip")
    a = p.parse_args()
    cargar()
    url = os.getenv("RESPALDO_URL", "")
    if not url:
        print("Falta RESPALDO_URL. Ejecuta preparar.bat para crear el usuario de las copias.")
        return 1
    try:
        if a.probar:
            probar(a.probar, _datos(url))
            return 0
        ultima = ultima_copia()
        if a.si_hace_falta and ultima and ultima.date() == hoy():
            return 0
        final = hacer_copia(_datos(url), Path(os.getenv("CARPETA_ARCHIVOS", "").strip() or RAIZ / "archivos"))
        print(f"Copia de seguridad lista: {final.name}")
        return 0
    except Exception as e:
        print(f"NO se pudo completar: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
