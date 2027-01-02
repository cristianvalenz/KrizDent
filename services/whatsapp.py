"""
Mensajes de WhatsApp sin servicios de pago: se arma un enlace con el texto
ya escrito, y quien atiende lo revisa y lo envía desde el número del consultorio.
"""

import re
from urllib.parse import quote

from flask import request

from services.auth import upd


def numero(telefono: str):
    """El número en formato internacional, o None si no es un celular usable."""
    cifras = re.sub(r"\D", "", telefono or "").removeprefix("00")
    if re.fullmatch(r"9\d{8}", cifras):
        return "51" + cifras
    return cifras if 11 <= len(cifras) <= 15 else None


def enlace(telefono: str, mensaje: str):
    """
    Abre el chat directo en WhatsApp Web. En la PC no se pasa por wa.me ni por
    api.whatsapp.com: esa página intermedia cambia los emojis por «�». En un
    celular, base.html lo cambia por el enlace que abre la aplicación.
    """
    destino = numero(telefono)
    return f"https://web.whatsapp.com/send?phone={destino}&text={quote(mensaje, safe='')}" if destino else None


def abrir_chat(paciente: dict, mensaje: str):
    """
    Guarda el celular si llega uno y devuelve el enlace con el mensaje escrito.
    No envía nada: el mensaje lo revisa y lo manda una persona.
    """
    if paciente["no_contactar"]:
        return {"error": "Este paciente pidió que no le escriban."}, 409
    telefono = (request.form.get("telefono") or "").strip()[:30] or paciente["telefono"]
    direccion = enlace(telefono, mensaje)
    if not direccion:
        return {"error": "Escribe un celular de 9 cifras que empiece con 9."}, 400
    if telefono != paciente["telefono"]:
        upd("pacientes", {"telefono": telefono}).eq("id", paciente["id"]).execute()
    return {"enlace": direccion}
