"""
Periodontograma: la medida de la encía en 6 sitios por pieza.

La carta se dibuja y se llena en el navegador (static/js/periodontograma.js),
con los mismos dientes del odontograma. Al guardar llega todo el examen junto,
en el campo «datos», y aquí se revisa y se calculan sus índices.
"""

import json

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from services.auth import dele, ins, requiere_titular, sel, upd
from services.dientes import filas, leer
from services.fechas import hoy
from services.periodonto import GUARDADOS, filas_de, limpiar, resumen


bp = Blueprint("periodontograma", __name__, url_prefix="/periodontograma")


def _del_formulario(filas_: dict, guardado: dict) -> dict:
    """El examen enviado. Si la página no lo manda, se conserva el que había."""
    texto = request.form.get("datos")
    if not texto:
        return guardado
    try:
        return limpiar(json.loads(texto), filas_)
    except ValueError:
        abort(400)


def _desde_odontograma(paciente_id, filas_: dict) -> dict:
    """Un examen nuevo ya sabe qué piezas faltan y cuáles son implantes."""
    marcas = {"ausente": "ausencia", "implante": "implante"}
    return limpiar({p: {marcas[d["estado"]]: True} for p, d in leer(paciente_id)[0].items()
                    if d["estado"] in marcas}, filas_)


def _anterior(paciente, registro=None):
    """Índices del examen previo, para ver si el paciente mejoró."""
    consulta = sel("periodontogramas", "*").eq("paciente_id", paciente["id"])
    previos = [p for p in consulta.order("fecha", desc=True).order("id", desc=True).execute().data or []
               if not registro or (str(p["fecha"]), p["id"]) < (str(registro["fecha"]), registro["id"])]
    if not previos:
        return None
    datos = previos[0].get("datos") or {}
    return {"fecha": str(previos[0]["fecha"])[:10], **resumen(datos, filas_de(datos, paciente))}


def _pagina(paciente, datos, filas_, accion, registro=None):
    return render_template(
        "periodontograma/carta.html", paciente=paciente, p=registro, accion=accion,
        carta={"filas": filas_, "datos": datos, "anterior": _anterior(paciente, registro)},
        notas=(registro or {}).get("notas") or "")


def _fila(datos: dict, filas_: dict) -> dict:
    indices = resumen(datos, filas_)
    return {"datos": datos, "notas": (request.form.get("notas") or "").strip() or None,
            **{c: indices[c] for c in GUARDADOS}}


@bp.route("/pacientes/<int:paciente_id>/nuevo", methods=["GET", "POST"])
def nuevo(paciente_id):
    paciente = _obtener_paciente(paciente_id)
    filas_ = filas(paciente)
    if request.method == "POST":
        datos = _del_formulario(filas_, limpiar({}, filas_))
        creado = ins("periodontogramas", {"paciente_id": paciente_id, "fecha": hoy().isoformat(),
                                          **_fila(datos, filas_)}).execute().data
        flash("Periodontograma guardado.", "success")
        return redirect(url_for("periodontograma.ver", periodontograma_id=creado[0]["id"]))
    return _pagina(paciente, _desde_odontograma(paciente_id, filas_), filas_,
                   url_for("periodontograma.nuevo", paciente_id=paciente_id))


@bp.route("/<int:periodontograma_id>", methods=["GET", "POST"])
def ver(periodontograma_id):
    fila = sel("periodontogramas", "*").eq("id", periodontograma_id).limit(1).execute().data
    if not fila:
        abort(404)
    registro = fila[0]
    paciente, datos = _obtener_paciente(registro["paciente_id"]), registro.get("datos") or {}
    filas_ = filas_de(datos, paciente)
    if request.method == "POST":
        upd("periodontogramas", _fila(_del_formulario(filas_, datos), filas_)).eq("id", periodontograma_id).execute()
        flash("Periodontograma actualizado.", "success")
        return redirect(url_for("periodontograma.ver", periodontograma_id=periodontograma_id))
    return _pagina(paciente, datos, filas_, url_for("periodontograma.ver", periodontograma_id=periodontograma_id),
                   registro)


@bp.route("/<int:periodontograma_id>/eliminar", methods=["POST"])
@requiere_titular
def eliminar(periodontograma_id):
    fila = sel("periodontogramas", "paciente_id").eq("id", periodontograma_id).limit(1).execute().data
    if not fila:
        abort(404)
    dele("periodontogramas").eq("id", periodontograma_id).execute()
    flash("Periodontograma eliminado.", "info")
    return redirect(url_for("pacientes.detalle", paciente_id=fila[0]["paciente_id"]))


def _obtener_paciente(paciente_id: int) -> dict:
    resp = sel("pacientes", "*").eq("id", paciente_id).limit(1).execute()
    if not resp.data:
        abort(404)
    return resp.data[0]
