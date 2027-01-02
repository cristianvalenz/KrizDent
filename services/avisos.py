"""
La campana: qué citas falta avisar. Cada cita se avisa dos veces, 2 días antes y
1 día antes, y cada aviso se anota aparte: el primero no oculta al segundo.
"""

from datetime import datetime, timedelta

from flask import current_app

from services.auth import ins, puede, sel, upd
from services.constantes import CITAS_POR_VENIR
from services.fechas import LIMA, ahora, hoy
from services.seguimiento import DIAS, enlace_cita

DIAS_ANTES = 2


def _faltan(cita: dict) -> int:
    return (datetime.fromisoformat(cita["fecha_hora"]).astimezone(LIMA).date() - hoy()).days


def columna(cita: dict):
    """Qué aviso toca hoy. El mismo día vale el de 1 día antes, si no se llegó a mandar."""
    return {2: "aviso_2d", 1: "aviso_1d", 0: "aviso_1d"}.get(_faltan(cita))


def anotar(cita: dict) -> None:
    """Se abrió WhatsApp para esta cita. El envío lo hace la persona."""
    toca = columna(cita)
    upd("citas", {"recordatorio_enviado": True, **({toca: ahora().isoformat()} if toca else {})}).eq("id", cita["id"]).execute()
    ins("contactos", {"paciente_id": cita["paciente_id"], "motivo": "cita"}).execute()


def citas_por_avisar():
    """{dias: [(título, filas)], pendientes: n}, o None para quien no ve la agenda."""
    if not puede("agenda"):
        return None
    try:
        citas = (sel("citas", "*, pacientes(id, nombre, telefono, no_contactar, activo)")
                 .gte("fecha_hora", ahora().isoformat()).lt("fecha_hora", f"{hoy() + timedelta(days=DIAS_ANTES + 1)}T00:00:00")
                 .in_("estado", list(CITAS_POR_VENIR)).order("fecha_hora").execute().data or [])
    except Exception:       # la campana sale en todas las pantallas: si falla, no las tumba
        current_app.logger.exception("No se pudo armar la campana de citas")
        return None
    dias, pendientes = {}, 0
    for c in citas:
        n = _faltan(c)
        fecha = hoy() + timedelta(days=n)
        titulo = f"{('Hoy', 'Mañana', 'Pasado mañana')[n]}, {DIAS[fecha.weekday()]} {fecha:%d/%m}"
        avisado = c[columna(c)]
        puede_recibir = not c["pacientes"]["no_contactar"]
        pendientes += bool(puede_recibir and not avisado)
        dias.setdefault(titulo, []).append({**c, "avisado": avisado, "enlace": enlace_cita(c), "puede_recibir": puede_recibir})
    return {"dias": list(dias.items()), "pendientes": pendientes}
