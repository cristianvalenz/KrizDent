"""Presupuestos (tratamientos con costo) y pagos por paciente."""

from flask import (Blueprint, Response, abort, flash, redirect, render_template,
                   request, url_for)

from services.caja import CERRADA, esta_cerrada
from services.constantes import ESTADOS_TRATAMIENTO, METODOS_PAGO
from services.dinero import leer_monto
from services.fechas import hoy
from services.presupuesto import mensaje_presupuesto, mensaje_recibo, resumen
from services.presupuesto_pdf import generar_presupuesto_pdf
from services.recibo_pdf import generar_recibo_pdf
from services.auth import dele, ins, sel, upd
from services.whatsapp import enlace


bp = Blueprint("finanzas", __name__)


@bp.route("/presupuestos")
def lista():
    """
    Listado global de presupuestos de todos los pacientes, con filtros y los
    mismos 3 totales que Dentalink: presupuestado, cobrado, falta por cobrar.
    """
    paciente_q = (request.args.get("paciente") or "").strip()
    estado = request.args.get("estado") or ""
    profesional_id = request.args.get("profesional_id") or ""

    consulta = (
        sel("tratamientos", "*, pacientes(id, nombre), profesionales(id, nombre)")
    )
    if estado in ESTADOS_TRATAMIENTO:
        consulta = consulta.eq("estado", estado)
    if profesional_id:
        consulta = consulta.eq("profesional_id", int(profesional_id))

    tratamientos = consulta.order("fecha", desc=True).execute().data or []

    if paciente_q:
        q_low = paciente_q.lower()
        tratamientos = [t for t in tratamientos if q_low in (t.get("pacientes") or {}).get("nombre", "").lower()]

    # El "cobrado" de cada línea = pagos asociados a ese tratamiento específico.
    ids_tratamiento = [t["id"] for t in tratamientos]
    pagos_por_tratamiento = {}
    if ids_tratamiento:
        pagos = (
            sel("pagos", "tratamiento_id, monto")
            .eq("anulado", False).in_("tratamiento_id", ids_tratamiento).execute().data or []
        )
        for p in pagos:
            if p["tratamiento_id"]:
                pagos_por_tratamiento[p["tratamiento_id"]] = pagos_por_tratamiento.get(p["tratamiento_id"], 0) + float(p["monto"])

    for t in tratamientos:
        t["cobrado"] = round(pagos_por_tratamiento.get(t["id"], 0), 2)
        t["falta"] = round(float(t["costo"]) - t["cobrado"], 2)

    total_presupuestado = sum(float(t["costo"]) for t in tratamientos if t["estado"] != "cancelado")
    total_cobrado = sum(t["cobrado"] for t in tratamientos)
    total_falta = round(total_presupuestado - total_cobrado, 2)

    profesionales = sel("profesionales", "id, nombre").eq("activo", True).order("nombre").execute().data or []

    return render_template(
        "finanzas/lista.html",
        tratamientos=tratamientos, paciente_q=paciente_q, estado=estado, profesional_id=profesional_id,
        estados_tratamiento=ESTADOS_TRATAMIENTO, profesionales=profesionales,
        total_presupuestado=total_presupuestado, total_cobrado=total_cobrado, total_falta=total_falta,
    )


def _linea():
    """La línea de presupuesto escrita en el formulario, o None si no es válida."""
    f = request.form
    descripcion = (f.get("descripcion") or "").strip()[:200]
    precio = leer_monto(f.get("precio"), permite_cero=True)
    rebaja = leer_monto(f.get("rebaja") or "0", permite_cero=True)
    if rebaja is not None and precio is not None and f.get("rebaja_tipo") == "porcentaje":
        rebaja = round(precio * rebaja / 100, 2)
    pieza = f.get("pieza", type=int)
    if not descripcion or precio is None:
        flash("El tratamiento necesita descripción y un precio válido.", "danger")
    elif rebaja is None or rebaja > precio:
        flash("La rebaja no puede ser mayor que el precio.", "danger")
    elif f.get("pieza") and not (pieza and 11 <= pieza <= 85):
        flash("La pieza va del 11 al 85.", "danger")
    else:
        return {"descripcion": descripcion, "precio_lista": precio, "costo": round(precio - rebaja, 2),
                "profesional_id": f.get("profesional_id", type=int), "pieza": pieza,
                "estado": f.get("estado") if f.get("estado") in ESTADOS_TRATAMIENTO else "pendiente"}
    return None


@bp.route("/pacientes/<int:paciente_id>/tratamientos", methods=["POST"])
def nuevo_tratamiento(paciente_id):
    datos = _linea()
    if datos:
        ins("tratamientos", {**datos, "paciente_id": paciente_id, "fecha": hoy().isoformat()}).execute()
        flash("Tratamiento agregado al presupuesto.", "success")
    return redirect(url_for("pacientes.detalle", paciente_id=paciente_id))


@bp.route("/tratamientos/<int:tratamiento_id>/editar", methods=["POST"])
def editar_tratamiento(tratamiento_id):
    """Corrige una línea o le aplica una rebaja. El catálogo no cambia."""
    fila = sel("tratamientos", "paciente_id").eq("id", tratamiento_id).limit(1).execute().data
    if not fila:
        abort(404)
    datos = _linea()
    if datos:
        upd("tratamientos", datos).eq("id", tratamiento_id).execute()
        flash("Presupuesto actualizado.", "success")
    return redirect(url_for("pacientes.detalle", paciente_id=fila[0]["paciente_id"]))


def _presupuesto(paciente_id):
    """El paciente y el resumen de su presupuesto."""
    paciente = sel("pacientes", "*").eq("id", paciente_id).limit(1).execute().data
    if not paciente:
        abort(404)
    return paciente[0], resumen(
        sel("tratamientos", "*").eq("paciente_id", paciente_id).order("id").execute().data or [],
        sel("pagos", "monto, anulado").eq("paciente_id", paciente_id).execute().data or [])


@bp.route("/pacientes/<int:paciente_id>/presupuesto.pdf")
def presupuesto_pdf(paciente_id):
    paciente, datos = _presupuesto(paciente_id)
    if not datos["vigentes"]:
        flash("Agrega un tratamiento antes de imprimir el presupuesto.", "warning")
        return redirect(url_for("pacientes.detalle", paciente_id=paciente_id))
    modo = "attachment" if request.args.get("descargar") else "inline"
    return Response(generar_presupuesto_pdf(paciente, datos), mimetype="application/pdf", headers={
        "Content-Disposition": f'{modo}; filename="presupuesto-{paciente_id}.pdf"'})


def _abrir_whatsapp(paciente: dict, mensaje: str):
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


@bp.route("/pacientes/<int:paciente_id>/presupuesto/whatsapp", methods=["POST"])
def presupuesto_whatsapp(paciente_id):
    paciente, datos = _presupuesto(paciente_id)
    if not datos["vigentes"]:
        return {"error": "El presupuesto no tiene tratamientos."}, 409
    return _abrir_whatsapp(paciente, mensaje_presupuesto(paciente, datos))


@bp.route("/pagos/<int:pago_id>/whatsapp", methods=["POST"])
def recibo_whatsapp(pago_id):
    pago = sel("pagos", "*, tratamientos(descripcion)").eq("id", pago_id).limit(1).execute().data
    if not pago:
        abort(404)
    if pago[0]["anulado"]:
        return {"error": "Este pago está anulado."}, 409
    paciente, datos = _presupuesto(pago[0]["paciente_id"])
    return _abrir_whatsapp(paciente, mensaje_recibo(paciente, pago[0], datos["saldo"]))


@bp.route("/tratamientos/<int:tratamiento_id>/estado", methods=["POST"])
def cambiar_estado_tratamiento(tratamiento_id):
    nuevo = request.form.get("estado")
    if nuevo not in ESTADOS_TRATAMIENTO:
        abort(400)
    fila = sel("tratamientos", "paciente_id").eq("id", tratamiento_id).limit(1).execute().data
    if not fila:
        abort(404)
    upd("tratamientos", {"estado": nuevo}).eq("id", tratamiento_id).execute()
    return redirect(url_for("pacientes.detalle", paciente_id=fila[0]["paciente_id"]))


@bp.route("/tratamientos/<int:tratamiento_id>/eliminar", methods=["POST"])
def eliminar_tratamiento(tratamiento_id):
    fila = sel("tratamientos", "paciente_id").eq("id", tratamiento_id).limit(1).execute().data
    if not fila:
        abort(404)
    dele("tratamientos").eq("id", tratamiento_id).execute()
    flash("Tratamiento eliminado del presupuesto.", "info")
    return redirect(url_for("pacientes.detalle", paciente_id=fila[0]["paciente_id"]))


@bp.route("/pacientes/<int:paciente_id>/pagos", methods=["POST"])
def nuevo_pago(paciente_id):
    monto = leer_monto(request.form.get("monto"))

    if monto is None:
        flash("El monto del pago tiene que ser mayor a cero.", "danger")
        return redirect(url_for("pacientes.detalle", paciente_id=paciente_id))
    if esta_cerrada(hoy().isoformat()):
        flash(CERRADA, "warning")
        return redirect(url_for("pacientes.detalle", paciente_id=paciente_id))

    tratamiento_id = request.form.get("tratamiento_id") or None

    ins("pagos", {
        "paciente_id": paciente_id,
        "tratamiento_id": int(tratamiento_id) if tratamiento_id else None,
        "monto": monto,
        "fecha": hoy().isoformat(),
        "metodo": request.form.get("metodo") if request.form.get("metodo") in METODOS_PAGO else "efectivo",
        "notas": (request.form.get("notas") or "").strip() or None,
    }).execute()

    flash(f"Pago de S/ {monto:.2f} registrado.", "success")
    return redirect(url_for("pacientes.detalle", paciente_id=paciente_id))


@bp.route("/pagos/<int:pago_id>/anular", methods=["POST"])
def anular_pago(pago_id):
    """Un pago no se borra: queda anulado, con su motivo y su número de recibo."""
    fila = sel("pagos", "paciente_id, fecha").eq("id", pago_id).limit(1).execute().data
    if not fila:
        abort(404)
    motivo = (request.form.get("motivo") or "").strip()
    if esta_cerrada(fila[0]["fecha"]):
        flash(CERRADA, "warning")
    elif not motivo:
        flash("Escribe por qué se anula el pago.", "danger")
    else:
        upd("pagos", {"anulado": True, "motivo_anulacion": motivo}).eq("id", pago_id).execute()
        flash("Pago anulado.", "info")
    return redirect(url_for("pacientes.detalle", paciente_id=fila[0]["paciente_id"]))


@bp.route("/pagos/<int:pago_id>/recibo")
def recibo(pago_id):
    fila = (sel("pagos", "*, pacientes(nombre, documento, tipo_documento), tratamientos(descripcion)")
            .eq("id", pago_id).limit(1).execute().data)
    if not fila:
        abort(404)
    modo = "attachment" if request.args.get("descargar") else "inline"
    cuenta = _presupuesto(fila[0]["paciente_id"])[1]
    return Response(generar_recibo_pdf(fila[0], cuenta), mimetype="application/pdf", headers={
        "Content-Disposition": f'{modo}; filename="recibo-{fila[0]["numero"] or pago_id:06d}.pdf"'})
