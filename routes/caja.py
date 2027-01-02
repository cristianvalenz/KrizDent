"""Caja del día: con cuánto se abre, qué entra, qué sale y si cuadra al cerrar."""

from datetime import date, timedelta

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from services.auth import es_titular, ins, requiere_titular, sel, upd
from services.caja import CERRADA, caja_del, esta_cerrada, resumen
from services.constantes import CATEGORIAS_GASTO, METODOS_PAGO
from services.dinero import leer_monto
from services.fechas import hoy

bp = Blueprint("caja", __name__, url_prefix="/caja")


def _fecha(texto) -> str:
    """Fecha válida y no futura; si no, hoy."""
    try:
        elegida = date.fromisoformat(texto or "")
    except ValueError:
        elegida = hoy()
    return min(elegida, hoy()).isoformat()


def _volver(fecha):
    return redirect(url_for("caja.index", fecha=fecha))


@bp.route("/")
def index():
    fecha = _fecha(request.args.get("fecha"))
    dia = date.fromisoformat(fecha)
    return render_template(
        "caja/index.html", fecha=fecha, es_hoy=dia == hoy(), **resumen(fecha),
        anterior=(dia - timedelta(days=1)).isoformat(), siguiente=(dia + timedelta(days=1)).isoformat(),
        metodos=METODOS_PAGO, categorias=CATEGORIAS_GASTO, titular=es_titular())


@bp.route("/abrir", methods=["POST"])
def abrir():
    fecha = _fecha(request.form.get("fecha"))
    monto = leer_monto(request.form.get("monto_inicial") or "0", permite_cero=True)
    if monto is None:
        flash("Escribe con cuánto efectivo empiezas.", "danger")
    elif caja_del(fecha):
        flash("La caja de ese día ya estaba abierta.", "info")
    else:
        ins("cajas", {"fecha": fecha, "monto_inicial": monto}).execute()
        flash("Caja abierta.", "success")
    return _volver(fecha)


@bp.route("/gastos", methods=["POST"])
def nuevo_gasto():
    fecha = _fecha(request.form.get("fecha"))
    concepto = (request.form.get("concepto") or "").strip()
    monto = leer_monto(request.form.get("monto"))
    categoria, metodo = request.form.get("categoria"), request.form.get("metodo")
    if esta_cerrada(fecha):
        flash(CERRADA, "warning")
    elif not concepto or monto is None:
        flash("El gasto necesita un concepto y un monto mayor a cero.", "danger")
    else:
        ins("gastos", {
            "fecha": fecha, "concepto": concepto, "monto": monto,
            "categoria": categoria if categoria in CATEGORIAS_GASTO else "otros",
            "metodo": metodo if metodo in METODOS_PAGO else "efectivo",
        }).execute()
        flash(f"Gasto de S/ {monto:.2f} registrado.", "success")
    return _volver(fecha)


@bp.route("/gastos/<int:gasto_id>/anular", methods=["POST"])
def anular_gasto(gasto_id):
    fila = sel("gastos", "fecha").eq("id", gasto_id).limit(1).execute().data
    if not fila:
        abort(404)
    fecha = fila[0]["fecha"]
    motivo = (request.form.get("motivo") or "").strip()
    if esta_cerrada(fecha):
        flash(CERRADA, "warning")
    elif not motivo:
        flash("Escribe por qué se anula el gasto.", "danger")
    else:
        upd("gastos", {"anulado": True, "motivo_anulacion": motivo}).eq("id", gasto_id).execute()
        flash("Gasto anulado.", "info")
    return _volver(fecha)


@bp.route("/cerrar", methods=["POST"])
def cerrar():
    fecha = _fecha(request.form.get("fecha"))
    contado = leer_monto(request.form.get("contado"), permite_cero=True)
    datos = resumen(fecha)
    if not datos["caja"]:
        flash("Primero abre la caja de ese día.", "warning")
    elif datos["caja"]["cerrada"]:
        flash(CERRADA, "warning")
    elif contado is None:
        flash("Escribe cuánto efectivo contaste.", "danger")
    else:
        upd("cajas", {
            "cerrada": True, "esperado": datos["efectivo"], "contado": contado,
            "notas": (request.form.get("notas") or "").strip() or None,
        }).eq("id", datos["caja"]["id"]).execute()
        diferencia = round(contado - datos["efectivo"], 2)
        flash("Caja cerrada. " + ("Cuadra exacto." if diferencia == 0 else
              f"{'Sobran' if diferencia > 0 else 'Faltan'} S/ {abs(diferencia):.2f}."),
              "success" if diferencia == 0 else "warning")
    return _volver(fecha)


@bp.route("/reabrir", methods=["POST"])
@requiere_titular
def reabrir():
    fecha = _fecha(request.form.get("fecha"))
    upd("cajas", {"cerrada": False, "esperado": None, "contado": None}).eq("fecha", fecha).execute()
    flash("Caja reabierta. Queda anotado en Actividad.", "info")
    return _volver(fecha)
