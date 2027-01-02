"""Presupuestos (tratamientos con costo) y pagos por paciente."""

from flask import (Blueprint, Response, abort, flash, redirect, render_template,
                   request, url_for)

from services.caja import CERRADA, esta_cerrada
from services.constantes import ESTADOS_TRATAMIENTO, METODOS_PAGO
from services.dinero import leer_monto
from services.fechas import hoy
from services.recibo_pdf import generar_recibo_pdf
from services.auth import dele, ins, sel, upd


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


@bp.route("/pacientes/<int:paciente_id>/tratamientos", methods=["POST"])
def nuevo_tratamiento(paciente_id):
    descripcion = (request.form.get("descripcion") or "").strip()
    costo = leer_monto(request.form.get("costo") or "0", permite_cero=True)

    if not descripcion or costo is None:
        flash("El tratamiento necesita descripción y un costo válido.", "danger")
        return redirect(url_for("pacientes.detalle", paciente_id=paciente_id))

    profesional_id = request.form.get("profesional_id") or None
    pieza = request.form.get("pieza") or None

    ins("tratamientos", {
        "paciente_id": paciente_id,
        "descripcion": descripcion,
        "costo": costo,
        "fecha": hoy().isoformat(),
        "estado": request.form.get("estado") or "pendiente",
        "profesional_id": int(profesional_id) if profesional_id else None,
        "pieza": int(pieza) if pieza else None,
    }).execute()

    flash("Tratamiento agregado al presupuesto.", "success")
    return redirect(url_for("pacientes.detalle", paciente_id=paciente_id))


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
    return Response(generar_recibo_pdf(fila[0]), mimetype="application/pdf", headers={
        "Content-Disposition": f'inline; filename="recibo-{fila[0]["numero"] or pago_id:06d}.pdf"'})
