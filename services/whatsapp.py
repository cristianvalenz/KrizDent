"""
Mensajes de WhatsApp sin servicios de pago: se arma un enlace wa.me con el texto
ya escrito, y quien atiende lo revisa y lo envía desde el número del consultorio.
"""

import re
from urllib.parse import quote


def numero(telefono: str):
    """El número en formato internacional, o None si no es un celular usable."""
    cifras = re.sub(r"\D", "", telefono or "").removeprefix("00")
    if re.fullmatch(r"9\d{8}", cifras):
        return "51" + cifras
    return cifras if 11 <= len(cifras) <= 15 else None


def enlace(telefono: str, mensaje: str):
    destino = numero(telefono)
    return f"https://wa.me/{destino}?text={quote(mensaje, safe='')}" if destino else None
