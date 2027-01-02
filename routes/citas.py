"""Agenda: vista por horas, mes y lista, registro de citas y cambio de estado."""

from datetime import date, timedelta
from urllib.parse import urlsplit

from flask import (Blueprint, abort, flash, redirect, render_template, request,
                   url_for)

from services.agenda import armar_agenda, buscar_choques, leer_fecha, leer_inicio
from services.avisos import anotar
from services.constantes import CITAS_LIBERADAS, ESTADOS_CITA
from services.ficha_medica import resumenes
from services.fechas import ahora, hoy as hoy_lima
from services.auth import dele, ins, puede, sel, upd
from services.seguimiento import mensaje_cita
from services.whatsapp import abrir_chat


bp = Blueprint("citas", __name__, url_prefix="/citas")


@bp.route("/")
def lista():
    """
    Agenda agrupada por día.
    Filtros por querystring: ?desde=2026-03-01&hasta=2026-03-31&estado=pendiente
    Por defecto muestra desde hoy hasta 14 días adelante.
    """
    hoy = hoy_lima()
    desde = (leer_fecha(request.args.get("desde")) or hoy).isoformat()
    hasta = (leer_fecha(request.args.get("hasta")) or hoy + timedelta(days=14)).isoformat()
    estado = request.args.get("estado") or ""
    profesional_id = request.args.get("profesional_id", type=int) or ""

    consulta = (
        sel("citas", "*, pacientes(id, nombre, telefono, no_contactar), profesionales(id, nombre)")
        .gte("fecha_hora", f"{desde}T00:00:00")
        .lte("fecha_hora", f"{hasta}T23:59:59")
    )
    if estado in ESTADOS_CITA:
        consulta = consulta.eq("estado", estado)
    if profesional_id:
        consulta = consulta.eq("profesional_id", profesional_id)

    citas = consulta.order("fecha_hora").execute().data or []

    # Agrupamos en Python (no en SQL) porque el volumen es pequeño
    # y así la plantilla queda simple: {"2026-03-14": [cita, cita], ...}
    por_dia = {}
    for c in citas:
        clave = (c["fecha_hora"] or "")[:10]
        por_dia.setdefault(clave, []).append(c)

    return render_template(
        "citas/lista.html",
        por_dia=por_dia, medicos=_medicos(citas),
        total=len(citas),
        desde=desde,
        hasta=hasta,
        estado=estado,
        profesional_id=profesional_id,
        estados=ESTADOS_CITA,
        profesionales=_profesionales_activos(),
    )


@bp.route("/agenda")
def agenda():
    """Agenda por horas. ?vista=dia|semana&fecha=2026-03-14"""
    hoy = hoy_lima()
    vista = "dia" if request.args.get("vista") == "dia" else "semana"
    fecha = leer_fecha(request.args.get("fecha")) or hoy
    profesional_id = request.args.get("profesional_id", type=int)

    primero = fecha if vista == "dia" else fecha - timedelta(days=fecha.weekday())
    dias = [primero + timedelta(days=i) for i in range(1 if vista == "dia" else 7)]
    consulta = (
        sel("citas", "*, pacientes(id, nombre, telefono, no_contactar), profesionales(id, nombre)")
        .gte("fecha_hora", f"{dias[0]}T00:00:00").lte("fecha_hora", f"{dias[-1]}T23:59:59")
    )
    if profesional_id:
        consulta = consulta.eq("profesional_id", profesional_id)
    citas = consulta.order("fecha_hora").execute().data or []

    salto = timedelta(days=len(dias))
    return render_template(
        "citas/agenda.html",
        **armar_agenda(citas, dias), dias=dias, vista=vista, fecha=fecha, hoy=hoy, ahora=ahora(),
        anterior=(fecha - salto).isoformat(), siguiente=(fecha + salto).isoformat(),
        profesional_id=profesional_id, profesionales=_profesionales_activos(),
        estados=ESTADOS_CITA, total=len(citas), medicos=_medicos(citas),
        sin_confirmar=sum(c["estado"] == "pendiente" for c in citas),
    )


@bp.route("/nueva", methods=["GET", "POST"])
def nueva():
    if request.method == "POST":
        return _guardar(None)
    inicio = leer_inicio(request.args.get("fecha_hora"))
    return _formulario({
        "paciente_id": request.args.get("paciente_id", type=int),
        "profesional_id": request.args.get("profesional_id", type=int),
        "fecha_hora": inicio.isoformat(timespec="minutes") if inicio else None,
    }, "nueva")


@bp.route("/<int:cita_id>/editar", methods=["GET", "POST"])
def editar(cita_id):
    cita = _obtener_cita(cita_id)
    if request.method == "POST":
        return _guardar(cita)
    return _formulario(cita, "editar")


@bp.route("/<int:cita_id>/estado", methods=["POST"])
def cambiar_estado(cita_id):
    """Cambio rápido de estado desde los botones del listado."""
    nuevo = request.form.get("estado")
    if nuevo not in ESTADOS_CITA:
        flash("Ese estado no existe.", "danger")
        return _volver()

    upd("citas", {"estado": nuevo}).eq("id", cita_id).execute()
    flash(f"Cita marcada como {ESTADOS_CITA[nuevo]['etiqueta'].lower()}.", "success")
    return _volver()


@bp.route("/<int:cita_id>/eliminar", methods=["POST"])
def eliminar(cita_id):
    dele("citas").eq("id", cita_id).execute()
    flash("Cita eliminada de la agenda.", "info")
    return redirect(url_for("citas.agenda"))


@bp.route("/<int:cita_id>/recordatorio", methods=["POST"])
def marcar_recordatorio(cita_id):
    """
    No hay integración con una API de WhatsApp de pago: el botón abre un
    enlace wa.me con el mensaje ya escrito (el navegador abre WhatsApp Web
    o la app), y esta llamada solo anota que ya se avisó, para no repetir.
    """
    anotar(_cita(cita_id))
    return ("", 204)


@bp.route("/<int:cita_id>/avisar", methods=["POST"])
def avisar(cita_id):
    """Para quien no tiene celular en su ficha: lo guarda y devuelve el enlace."""
    cita = _cita(cita_id)
    respuesta = abrir_chat(cita["pacientes"], mensaje_cita(cita["pacientes"], cita["fecha_hora"]))
    if "enlace" in respuesta:
        anotar(cita)
    return respuesta


@bp.route("/calendario")
def calendario():
    """Vista mensual. ?mes=2026-03, si no se indica usa el mes actual."""
    hoy = hoy_lima()
    mes_param = request.args.get("mes")
    try:
        anio, mes = (int(x) for x in mes_param.split("-")) if mes_param else (hoy.year, hoy.month)
        primer_dia = date(anio, mes, 1)
        if not 1900 < anio < 2200:
            raise ValueError
    except ValueError:
        primer_dia = hoy.replace(day=1)
    anio, mes = primer_dia.year, primer_dia.month
    ultimo_dia = date(anio + (mes == 12), (mes % 12) + 1, 1) - timedelta(days=1)
    profesional_id = request.args.get("profesional_id", type=int) or ""

    consulta = (
        sel("citas", "*, pacientes(id, nombre), profesionales(id, nombre)")
        .gte("fecha_hora", f"{primer_dia.isoformat()}T00:00:00")
        .lte("fecha_hora", f"{ultimo_dia.isoformat()}T23:59:59")
    )
    if profesional_id:
        consulta = consulta.eq("profesional_id", profesional_id)
    citas = consulta.order("fecha_hora").execute().data or []
    por_dia = {}
    for c in citas:
        por_dia.setdefault((c["fecha_hora"] or "")[:10], []).append(c)

    # Cuadrícula de semanas completas (lunes a domingo) para dibujar el mes.
    primer_lunes = primer_dia - timedelta(days=primer_dia.weekday())
    ultimo_domingo = ultimo_dia + timedelta(days=6 - ultimo_dia.weekday())
    semanas, semana_actual, d = [], [], primer_lunes
    while d <= ultimo_domingo:
        semana_actual.append(d)
        if len(semana_actual) == 7:
            semanas.append(semana_actual)
            semana_actual = []
        d += timedelta(days=1)

    mes_anterior = (primer_dia - timedelta(days=1)).strftime("%Y-%m")
    mes_siguiente = (ultimo_dia + timedelta(days=1)).strftime("%Y-%m")

    nombres_mes = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
                   "agosto", "setiembre", "octubre", "noviembre", "diciembre"]

    # Cuántas citas tiene cada profesional este mes, para la barra lateral
    # de "Especialistas" (igual que el conteo por especialista de Dentalink).
    conteo_profesional = {}
    sin_asignar = 0
    for c in citas:
        if c.get("profesionales"):
            conteo_profesional[c["profesionales"]["nombre"]] = conteo_profesional.get(c["profesionales"]["nombre"], 0) + 1
        else:
            sin_asignar += 1

    return render_template(
        "citas/calendario.html",
        semanas=semanas, por_dia=por_dia, mes_actual=primer_dia,
        mes_etiqueta=f"{nombres_mes[mes - 1]} {anio}",
        mes_anterior=mes_anterior, mes_siguiente=mes_siguiente, hoy=hoy,
        profesional_id=profesional_id, profesionales=_profesionales_activos(),
        conteo_profesional=conteo_profesional, sin_asignar=sin_asignar,
    )


# --- Utilidades internas ---------------------------------------------------

def _cita(cita_id: int) -> dict:
    fila = (sel("citas", "*, pacientes(id, nombre, telefono, no_contactar)")
            .eq("id", cita_id).limit(1).execute().data)
    if not fila:
        abort(404)
    return fila[0]


def _medicos(citas) -> dict:
    """Los avisos médicos de quienes tienen cita, solo para quien puede ver fichas."""
    return resumenes(c["paciente_id"] for c in citas) if puede("pacientes") else {}


def _volver():
    """Regresa a la página de donde vino el clic, si es de este sistema."""
    partes = urlsplit(request.referrer or "")
    if partes.netloc == request.host and partes.path:
        return redirect(partes.path + (f"?{partes.query}" if partes.query else ""))
    return redirect(url_for("citas.agenda"))


def _formulario(cita: dict, modo: str, choques=(), codigo: int = 200):
    return render_template(
        "citas/formulario.html", cita=cita, modo=modo, choques=choques,
        pacientes=_pacientes_activos(cita.get("paciente_id")), estados=ESTADOS_CITA,
        profesionales=_profesionales_activos(),
    ), codigo


def _guardar(cita):
    """Crea (cita=None) o corrige una cita. Si cruza con otra, avisa primero."""
    f = request.form
    modo = "editar" if cita else "nueva"
    inicio = leer_inicio(f.get("fecha_hora"))
    duracion = f.get("duracion_min", type=int, default=30)
    datos = {
        "paciente_id": f.get("paciente_id", type=int),
        "fecha_hora": inicio.isoformat(timespec="minutes") if inicio else None,
        "duracion_min": duracion,
        "motivo": (f.get("motivo") or "").strip()[:200] or None,
        "estado": f.get("estado") or "pendiente",
        "notas": (f.get("notas") or "").strip()[:2000] or None,
        "profesional_id": f.get("profesional_id", type=int),
    }
    escrito = {**(cita or {}), **datos}

    error = None
    if not datos["paciente_id"] or not inicio:
        error = "Elige un paciente y una fecha para la cita."
    elif not 5 <= duracion <= 600:
        error = "La duración va de 5 a 600 minutos."
    elif datos["estado"] not in ESTADOS_CITA:
        error = "Ese estado no existe."
    if error:
        flash(error, "danger")
        return _formulario(escrito, modo, codigo=400)

    if datos["estado"] not in CITAS_LIBERADAS and f.get("aunque_cruce") != "1":
        choques = buscar_choques(inicio, duracion, datos["paciente_id"], datos["profesional_id"],
                                 cita["id"] if cita else None)
        if choques:
            return _formulario(escrito, modo, choques, 409)

    if cita:
        # Si cambia la hora, el aviso anterior ya no sirve.
        if (cita["fecha_hora"] or "")[:16] != datos["fecha_hora"]:
            datos.update(recordatorio_enviado=False, aviso_2d=None, aviso_1d=None)
        upd("citas", datos).eq("id", cita["id"]).execute()
    else:
        ins("citas", datos).execute()
    flash("Cita actualizada." if cita else "Cita agendada.", "success")
    return redirect(url_for("citas.agenda", fecha=inicio.date().isoformat()))


def _pacientes_activos(incluir=None):
    filas = sel("pacientes", "id, nombre, activo").order("nombre").execute().data or []
    # El de la cita que se edita siempre aparece, aunque esté archivado.
    return [p for p in filas if p["activo"] or p["id"] == incluir]


def _profesionales_activos():
    return (
        sel("profesionales", "id, nombre")
        .eq("activo", True).order("nombre").execute().data or []
    )


def _obtener_cita(cita_id: int) -> dict:
    resp = sel("citas", "*").eq("id", cita_id).limit(1).execute()
    if not resp.data:
        abort(404)
    return resp.data[0]
