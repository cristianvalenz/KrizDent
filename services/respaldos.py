"""
Copias de seguridad de la base de datos y de los archivos (radiografías, firmas).

Cada copia es un ZIP en la carpeta «respaldos» (o CARPETA_RESPALDOS) y se
comprueba antes de darla por buena. Contiene datos de salud: no la compartas.
"""

import os
import shutil
import subprocess
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from services.entorno import RAIZ
from services.fechas import LIMA, ahora

CONSERVAR = 30
PREFIJO = "krizdent-"


def carpeta() -> Path:
    return Path(os.getenv("CARPETA_RESPALDOS", "").strip() or RAIZ / "respaldos")


def copias() -> list:
    return sorted(carpeta().glob(f"{PREFIJO}*.zip"), reverse=True) if carpeta().is_dir() else []


def ultima_copia():
    """Fecha y hora de la copia más reciente, o None."""
    todas = copias()
    return datetime.fromtimestamp(todas[0].stat().st_mtime, LIMA) if todas else None


def programa(nombre: str) -> str:
    """pg_dump o pg_restore: del PATH o de la instalación de PostgreSQL en Windows."""
    encontrado = shutil.which(nombre)
    if encontrado:
        return encontrado
    base = Path(os.getenv("ProgramFiles", r"C:\Program Files")) / "PostgreSQL"
    for version in sorted(base.glob("*/bin"), key=lambda p: int(p.parent.name) if p.parent.name.isdigit() else 0,
                          reverse=True) if base.is_dir() else []:
        if (version / f"{nombre}.exe").exists():
            return str(version / f"{nombre}.exe")
    raise RuntimeError(f"No se encontró {nombre}. Instala las herramientas de PostgreSQL.")


def ejecutar(orden: list, **extra) -> subprocess.CompletedProcess:
    hecho = subprocess.run(orden, capture_output=True, text=True, errors="replace", **extra)
    if hecho.returncode:
        raise RuntimeError(hecho.stderr.strip()[-600:] or f"Falló {Path(orden[0]).stem}")
    return hecho


def entorno_pg(datos: dict) -> dict:
    """La contraseña va en el entorno y no en el comando, donde otros la verían."""
    return {**os.environ, "PGHOST": datos["host"], "PGPORT": str(datos["port"]), "PGUSER": datos["user"],
            "PGPASSWORD": datos["password"], "PGDATABASE": datos["dbname"]}


def hacer_copia(datos: dict, archivos: Path) -> Path:
    destino = carpeta()
    destino.mkdir(parents=True, exist_ok=True)
    final = destino / f"{PREFIJO}{ahora():%Y-%m-%d-%H%M%S}.zip"
    with tempfile.TemporaryDirectory(dir=destino) as tmp:
        volcado, parcial = Path(tmp) / "base.dump", Path(tmp) / "copia.zip"
        ejecutar([programa("pg_dump"), "--format=custom", "--no-owner", f"--file={volcado}"], env=entorno_pg(datos))
        contenido = ejecutar([programa("pg_restore"), "--list", str(volcado)]).stdout
        if "TABLE DATA public pacientes" not in contenido:
            raise RuntimeError("La copia salió incompleta: no incluye a los pacientes.")
        with zipfile.ZipFile(parcial, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(volcado, "base.dump")
            for f in sorted(archivos.rglob("*")) if archivos.is_dir() else []:
                if f.is_file():
                    z.write(f, Path("archivos") / f.relative_to(archivos))
        with zipfile.ZipFile(parcial) as z:
            if z.testzip():
                raise RuntimeError("La copia salió dañada.")
        parcial.replace(final)               # solo aparece cuando está completa
    for vieja in copias()[CONSERVAR:]:
        vieja.unlink()
    return final
