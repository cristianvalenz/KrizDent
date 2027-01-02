"""Ficha médica del paciente y registro de su presión."""

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from services.auth import ins, sel, upd, ups
from services.fechas import ahora
from services.ficha_medica import (TEXTOS, grupos_para, leer_formulario, leer_nivel, leer_presion,
                                   resumen)

bp = Blueprint("ficha_medica", __name__, url_prefix="/pacientes/<int:paciente_id>/ficha-medica")


def _paciente(paciente_id: int) -> dict:
    fila = sel("pacientes", "*").eq("id", paciente_id).limit(1).execute().data
    if not fila:
        abort(404)
    return fila[0]


@bp.route("")
def ver(paciente_id):
    paciente = _paciente(paciente_id)
    presiones = (sel("presiones", "*").eq("paciente_id", paciente_id)
                 .order("id", desc=True).limit(6).execute().data or [])
    for p in presiones:
        p["nivel"], p["nombre"], _ = leer_nivel(p, paciente)
    return render_template("pacientes/ficha_medica.html", paciente=paciente, ficha=resumen(paciente_id),
                           grupos=grupos_para(paciente), presiones=presiones, largos=TEXTOS)


@bp.route("", methods=["POST"])
def guardar(paciente_id):
    paciente = _paciente(paciente_id)
    alergias = (request.form.get("alergias") or "").strip()[:500]
    if request.form.get("tiene_alergias") == "si" and not alergias:
        flash("Escribe a qué es alérgico(a).", "danger")
        return redirect(url_for("ficha_medica.ver", paciente_id=paciente_id))
    ups("fichas_medicas", {"paciente_id": paciente_id, "datos": leer_formulario(request.form, paciente),
                           "actualizado_en": ahora().isoformat()}, on_conflict="paciente_id").execute()
    if request.form.get("tiene_alergias") in ("si", "no"):
        nuevas = alergias if request.form["tiene_alergias"] == "si" else None
        if nuevas != paciente["alergias"]:
            upd("pacientes", {"alergias": nuevas}).eq("id", paciente_id).execute()
    faltan = resumen(paciente_id)["pendientes"]
    flash("Ficha médica guardada." if not faltan else
          f"Ficha médica guardada. Falta{'n' if faltan > 1 else ''} {faltan} pregunta{'s' if faltan > 1 else ''} por responder.", "success")
    return redirect(url_for("pacientes.detalle", paciente_id=paciente_id))


@bp.route("/sigue-igual", methods=["POST"])
def sigue_igual(paciente_id):
    """El paciente confirmó que nada cambió: solo se renueva la fecha."""
    _paciente(paciente_id)
    if not upd("fichas_medicas", {"actualizado_en": ahora().isoformat()}).eq("paciente_id", paciente_id).execute().data:
        abort(404)
    flash("Ficha médica confirmada hoy.", "success")
    return redirect(url_for("pacientes.detalle", paciente_id=paciente_id))


@bp.route("/presion", methods=["POST"])
def anotar_presion(paciente_id):
    paciente = _paciente(paciente_id)
    datos, error = leer_presion(request.form)
    if error:
        flash(error, "danger")
    else:
        ins("presiones", {"paciente_id": paciente_id, **datos}).execute()
        nivel, nombre, nota = leer_nivel(datos, paciente)
        flash(f"Presión anotada: {datos['sistolica']}/{datos['diastolica']}. {nombre}. {nota}".strip(),
              "warning" if nivel else "success")
    return redirect(url_for("ficha_medica.ver", paciente_id=paciente_id))
