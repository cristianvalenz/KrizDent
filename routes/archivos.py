"""Entrega radiografías, fotos, firmas y logos solo a quien puede verlos."""

from flask import Blueprint, Response, abort

from services.auth import clinica_actual, es_superadmin, puede, sel
from services.storage import RUTA_VALIDA, leer

bp = Blueprint("archivos", __name__)


def _permitido(ruta: str) -> bool:
    carpeta, numero = ruta.split("/")[:2]
    if carpeta == "clinicas":
        propia = clinica_actual()
        return es_superadmin() or bool(propia and propia["id"] == int(numero))
    # El administrador de la plataforma nunca ve imágenes de pacientes.
    if es_superadmin() or not puede("pacientes"):
        return False
    return bool(sel("pacientes", "id").eq("id", int(numero)).limit(1).execute().data)


@bp.route("/archivos/<path:ruta>")
def ver(ruta):
    # 404 también cuando falta permiso: no se confirma que el archivo exista.
    if not RUTA_VALIDA.fullmatch(ruta) or not _permitido(ruta):
        abort(404)
    encontrado = leer(ruta)
    if not encontrado:
        abort(404)
    contenido, tipo = encontrado
    respuesta = Response(contenido, mimetype=tipo)
    # Un SVG puede traer código: así se ve como imagen, pero no ejecuta nada.
    respuesta.headers["Content-Security-Policy"] = (
        "default-src 'none'; style-src 'unsafe-inline'; sandbox; frame-ancestors 'self'")
    return respuesta
