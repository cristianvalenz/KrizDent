"""Seguimiento: citas por confirmar, controles, saldos, cumpleaños y pacientes que no volvieron."""

from datetime import date

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from services.auth import ins, puede, sel, upd
from services.avisos import anotar
from services.constantes import MOTIVOS_CONTACTO
from services.fechas import hoy
from services.seguimiento import MESES_SIN_VENIR, listas

bp = Blueprint("seguimiento", __name__, url_prefix="/seguimiento")


@bp.route("/")
def index():
    motivos = {c: n for c, n in MOTIVOS_CONTACTO.items() if c != "saldo" or puede("presupuestos")}
    return render_template("seguimiento/index.html", listas=listas(), motivos=motivos,
                           meses=MESES_SIN_VENIR)


@bp.route("/contacto/<int:paciente_id>/<motivo>", methods=["POST"])
def contacto(paciente_id, motivo):
    """Anota que se abrió WhatsApp para este paciente. El envío lo hace la persona."""
    if motivo not in MOTIVOS_CONTACTO:
        abort(404)
    cita = request.args.get("cita", type=int)
    if motivo == "cita" and cita:
        fila = sel("citas", "id, paciente_id, fecha_hora").eq("id", cita).eq("paciente_id", paciente_id).limit(1).execute().data
        if not fila:
            abort(404)
        anotar(fila[0])             # cuenta también para la campana
        return "", 204
    ins("contactos", {"paciente_id": paciente_id, "motivo": motivo}).execute()
    return "", 204


@bp.route("/controles/<int:paciente_id>", methods=["POST"])
def nuevo_control(paciente_id):
    motivo = (request.form.get("motivo") or "").strip()
    try:
        fecha = date.fromisoformat(request.form.get("fecha") or "")
    except ValueError:
        fecha = None
    if not motivo or not fecha or fecha < hoy():
        flash("El control necesita un motivo y una fecha desde hoy.", "danger")
    else:
        ins("controles", {"paciente_id": paciente_id, "motivo": motivo, "fecha": fecha.isoformat()}).execute()
        flash("Control programado. Aparecerá en Seguimiento una semana antes.", "success")
    return redirect(url_for("pacientes.detalle", paciente_id=paciente_id))


@bp.route("/controles/<int:control_id>/hecho", methods=["POST"])
def control_hecho(control_id):
    fila = sel("controles", "paciente_id").eq("id", control_id).limit(1).execute().data
    if not fila:
        abort(404)
    upd("controles", {"hecho": True}).eq("id", control_id).execute()
    flash("Control marcado como hecho.", "success")
    if request.form.get("volver") == "ficha":
        return redirect(url_for("pacientes.detalle", paciente_id=fila[0]["paciente_id"]))
    return redirect(url_for("seguimiento.index"))
