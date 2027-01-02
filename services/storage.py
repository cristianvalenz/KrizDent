"""
Archivos del sistema: radiografías, fotos, firmas y logos.

Con PostgreSQL se guardan en una carpeta (CARPETA_ARCHIVOS, por defecto
«archivos»); con Supabase, en su bucket. En los dos casos la base guarda una
dirección interna, /archivos/..., que entrega routes/archivos.py solo a quien
inició sesión en la clínica dueña. Por eso el bucket puede, y debe, ser privado.
"""

import io
import os
import re
import uuid
from pathlib import Path

from PIL import Image

from services.base import USA_POSTGRES
from services.constantes import EXT_IMAGEN
from services.entorno import RAIZ

PREFIJO = "/archivos/"
TIPOS = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
         ".webp": "image/webp", ".svg": "image/svg+xml"}
# Las únicas rutas que el sistema crea; cualquier otra se rechaza.
RUTA_VALIDA = re.compile(
    r"(pacientes/\d+/(firmas/)?|clinicas/\d+/)[0-9a-f]{32}\.(jpg|jpeg|png|webp|svg)")


class ErrorSubida(Exception):
    """Se lanza cuando el archivo no es válido o no se pudo guardar."""


# ---------------------------------------------------------------------
# Dónde se guardan
# ---------------------------------------------------------------------

class _EnCarpeta:
    def __init__(self):
        self.carpeta = Path(os.getenv("CARPETA_ARCHIVOS", "").strip() or RAIZ / "archivos")

    def guardar(self, ruta: str, contenido: bytes, _tipo: str) -> None:
        destino = self.carpeta / ruta
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(contenido)

    def leer(self, ruta: str) -> bytes:
        return (self.carpeta / ruta).read_bytes()

    def borrar(self, ruta: str) -> None:
        (self.carpeta / ruta).unlink(missing_ok=True)


class _EnSupabase:
    def _bucket(self):
        from services.supabase_client import BUCKET, sb
        return sb.storage.from_(BUCKET)

    def guardar(self, ruta: str, contenido: bytes, tipo: str) -> None:
        self._bucket().upload(path=ruta, file=contenido,
                              file_options={"content-type": tipo, "upsert": "false"})

    def leer(self, ruta: str) -> bytes:
        return self._bucket().download(ruta)

    def borrar(self, ruta: str) -> None:
        self._bucket().remove([ruta])


_almacen = _EnCarpeta() if USA_POSTGRES else _EnSupabase()


# ---------------------------------------------------------------------
# Direcciones
# ---------------------------------------------------------------------

def ruta_de_url(url: str):
    """
    Ruta interna de un archivo a partir de lo guardado en la base: la dirección
    nueva (/archivos/...) o la pública que usaban las versiones anteriores.
    """
    url = (url or "").split("?")[0]
    if url.startswith(PREFIJO):
        ruta = url[len(PREFIJO):]
    else:
        # https://xxx.supabase.co/storage/v1/object/public/<bucket>/<ruta>
        _, hay, resto = url.partition("/object/public/")
        ruta = resto.partition("/")[2] if hay else ""
    return ruta if RUTA_VALIDA.fullmatch(ruta) else None


def url_privada(url: str) -> str:
    """Filtro Jinja: la dirección que pide sesión, también para archivos antiguos."""
    ruta = ruta_de_url(url)
    return PREFIJO + ruta if ruta else ""


# ---------------------------------------------------------------------
# Operaciones
# ---------------------------------------------------------------------

def leer(ruta: str):
    """(contenido, tipo) del archivo, o None si no existe o no se pudo traer."""
    if not RUTA_VALIDA.fullmatch(ruta or ""):
        return None
    try:
        return _almacen.leer(ruta), TIPOS[os.path.splitext(ruta)[1]]
    except Exception:
        return None


def borrar_imagen(storage_path: str) -> None:
    """Elimina el archivo. Silencioso si ya no existe."""
    if not RUTA_VALIDA.fullmatch(storage_path or ""):
        return
    try:
        _almacen.borrar(storage_path)
    except Exception:
        pass


# Una panorámica digital tiene unos 15 millones de puntos. Un archivo pequeño que
# se abre en una imagen gigantesca podría dejar sin memoria al servidor.
PUNTOS_MAXIMOS = 60_000_000
METADATOS = {"exif", "xmp", "XML:com.adobe.xmp", "photoshop", "comment", "mp"}


def _sin_metadatos(contenido: bytes) -> bytes:
    """
    Quita lo que la cámara guarda a escondidas: lugar, fecha y modelo del celular.
    Conserva el giro de la foto. Si no trae nada de eso (las radiografías
    digitales, casi siempre), el archivo queda idéntico.
    """
    with Image.open(io.BytesIO(contenido)) as imagen:
        if not (METADATOS & set(imagen.info) or getattr(imagen, "text", None)):
            return contenido
        formato = "JPEG" if imagen.format == "MPO" else imagen.format
        limpio = Image.Exif()
        giro = imagen.getexif().get(0x0112)
        if giro:
            limpio[0x0112] = giro
        opciones = {"exif": limpio} if giro else {}
        if imagen.info.get("icc_profile"):
            opciones["icc_profile"] = imagen.info["icc_profile"]
        if formato != "PNG":
            opciones["quality"] = "keep" if imagen.format == "JPEG" else 95
        imagen.load()
        for clave in METADATOS:
            imagen.info.pop(clave, None)
        salida = io.BytesIO()
        imagen.save(salida, formato, **opciones)
        return salida.getvalue()


def _comprobar_imagen(contenido: bytes, nombre: str) -> None:
    """Abre la imagen de verdad: la extensión del nombre la puede poner cualquiera."""
    try:
        with Image.open(io.BytesIO(contenido)) as imagen:
            formato, puntos = imagen.format, imagen.width * imagen.height
            imagen.verify()
    except Exception as e:
        raise ErrorSubida(f"«{nombre}» no es una imagen válida o está dañada.") from e
    if formato not in ("JPEG", "MPO", "PNG", "WEBP"):
        raise ErrorSubida(f"«{nombre}» tiene un formato no aceptado.")
    if puntos > PUNTOS_MAXIMOS:
        raise ErrorSubida(f"«{nombre}» es demasiado grande. Reduce la resolución e inténtalo otra vez.")


def _guardar(ruta: str, contenido: bytes, nombre: str) -> str:
    try:
        _almacen.guardar(ruta, contenido, TIPOS[os.path.splitext(ruta)[1]])
    except Exception as e:
        raise ErrorSubida(f"No se pudo guardar «{nombre}»: {e}") from e
    return PREFIJO + ruta


def _leer_subida(archivo, permitidas, por_defecto: str):
    """(nombre, extensión, contenido) de un archivo del formulario, ya revisado."""
    nombre = archivo.filename or por_defecto
    ext = os.path.splitext(nombre)[1].lower()
    if ext not in permitidas:
        raise ErrorSubida(
            f"«{nombre}» no es una imagen válida. "
            f"Formatos aceptados: {', '.join(sorted(permitidas))}.")
    contenido = archivo.read()
    if not contenido:
        raise ErrorSubida(f"«{nombre}» llegó vacío. Vuelve a seleccionarlo.")
    if ext != ".svg":
        _comprobar_imagen(contenido, nombre)
        try:
            contenido = _sin_metadatos(contenido)
        except Exception as e:
            raise ErrorSubida(f"«{nombre}» no se pudo leer completa. Vuelve a tomarla o a exportarla.") from e
    return nombre, ext, contenido


def subir_imagen(archivo, paciente_id: int) -> dict:
    """
    Guarda una imagen del formulario. El nombre aleatorio evita que dos archivos
    iguales se pisen. Devuelve {"storage_path", "url", "nombre_orig"}.
    """
    nombre, ext, contenido = _leer_subida(archivo, EXT_IMAGEN, "imagen")
    ruta = f"pacientes/{paciente_id}/{uuid.uuid4().hex}{ext}"
    return {"storage_path": ruta, "url": _guardar(ruta, contenido, nombre), "nombre_orig": nombre}


def subir_bytes(contenido: bytes, ruta: str, content_type: str) -> str:
    """Guarda bytes ya en memoria (la firma dibujada, en PNG) y devuelve su dirección."""
    if not contenido:
        raise ErrorSubida("El archivo llegó vacío.")
    _comprobar_imagen(contenido, "la firma")
    return _guardar(ruta, contenido, "la firma")


def subir_logo(archivo, clinica_id: int) -> dict:
    """
    Guarda el logo de una clínica. Acepta SVG además de fotos: muchas clínicas
    tienen su marca en vectorial. El nombre nuevo evita ver el logo viejo en caché.
    """
    nombre, ext, contenido = _leer_subida(archivo, EXT_IMAGEN | {".svg"}, "logo")
    ruta = f"clinicas/{clinica_id}/{uuid.uuid4().hex}{ext}"
    return {"storage_path": ruta, "url": _guardar(ruta, contenido, nombre)}
