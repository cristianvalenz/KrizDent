"""Historial clínico: entradas por paciente con imágenes adjuntas."""

from flask import Blueprint, abort, flash, jsonify, redirect, request, url_for

from services.storage import ErrorSubida, borrar_imagen, subir_imagen
from services.dientes import PIEZAS_VALIDAS
from services.fechas import hoy
from services.auth import dele, ins, requiere_titular, sel, upd


bp = Blueprint("historial", __name__, url_prefix="/historial")


def _pieza():
    """El diente elegido en el formulario, o None si es de toda la boca."""
    texto = request.form.get("pieza") or ""
    return int(texto) if texto.isdecimal() and int(texto) in PIEZAS_VALIDAS else None


def _guardar_imagenes(entrada_id, paciente_id) -> tuple:
    """Sube las imágenes del formulario a una entrada. Devuelve (subidas, [errores])."""
    subidas, fallos = 0, []
    for archivo in [f for f in request.files.getlist("imagenes") if f and f.filename]:
        try:
            datos = subir_imagen(archivo, paciente_id)
        except ErrorSubida as e:
            fallos.append(str(e))
            continue
        ins("historial_imagenes", {
            "historial_id": entrada_id,
            "storage_path": datos["storage_path"],
            "url": datos["url"],
            "nombre_orig": datos["nombre_orig"],
            "pieza": _pieza(),
        }).execute()
        subidas += 1
    return subidas, fallos


@bp.route("/<int:paciente_id>/foto", methods=["POST"])
def foto_de_pieza(paciente_id):
    """Sube fotos desde el panel de un diente. Las del mismo día van en una sola evolución."""
    pieza = _pieza()
    if not pieza:
        return jsonify({"ok": False, "error": "Pieza inválida."}), 400
    if not any(f.filename for f in request.files.getlist("imagenes")):
        return jsonify({"ok": False, "error": "Elige una foto."}), 400
    datos = {"paciente_id": paciente_id, "fecha": hoy().isoformat(), "diagnostico": f"Fotos de la pieza {pieza}"}
    entrada = (sel("historial", "id").eq("paciente_id", paciente_id).eq("fecha", datos["fecha"])
               .eq("diagnostico", datos["diagnostico"]).limit(1).execute().data)
    nueva_entrada = not entrada
    if nueva_entrada:
        entrada = ins("historial", datos).execute().data
    subidas, fallos = _guardar_imagenes(entrada[0]["id"], paciente_id)
    if not subidas:
        if nueva_entrada:                # no dejar una evolución vacía
            dele("historial").eq("id", entrada[0]["id"]).execute()
        return jsonify({"ok": False, "error": fallos[0]}), 400
    return jsonify({"ok": True, "subidas": subidas, "error": fallos[0] if fallos else None})


@bp.route("/imagen/<int:imagen_id>/pieza", methods=["POST"])
def asignar_pieza(imagen_id):
    """Dice de qué diente es una imagen ya guardada."""
    hecho = upd("historial_imagenes", {"pieza": _pieza()}).eq("id", imagen_id).execute().data
    return (jsonify({"ok": True}), 200) if hecho else (jsonify({"ok": False, "error": "No se encontró la imagen."}), 404)


@bp.route("/<int:paciente_id>/nueva", methods=["POST"])
def nueva(paciente_id):
    """
    Crea una entrada de historial y sube las imágenes que la acompañen.
    El formulario vive dentro de la ficha del paciente (modal "Nueva entrada").
    """
    diagnostico = (request.form.get("diagnostico") or "").strip()
    tratamiento = (request.form.get("tratamiento") or "").strip()

    if not diagnostico and not tratamiento:
        flash("Escribe al menos un diagnóstico o un tratamiento.", "danger")
        return redirect(url_for("pacientes.detalle", paciente_id=paciente_id))

    entrada = ins("historial", {
        "paciente_id": paciente_id,
        "fecha": request.form.get("fecha") or hoy().isoformat(),
        "diagnostico": diagnostico or None,
        "tratamiento": tratamiento or None,
        "notas": (request.form.get("notas") or "").strip() or None,
    }).execute().data[0]

    subidas, fallos = _guardar_imagenes(entrada["id"], paciente_id)

    if subidas:
        flash(f"Entrada guardada con {subidas} imagen(es).", "success")
    else:
        flash("Entrada guardada en el historial.", "success")
    for f in fallos:
        flash(f, "warning")

    return redirect(url_for("pacientes.detalle", paciente_id=paciente_id))


@bp.route("/<int:entrada_id>/editar", methods=["POST"])
def editar(entrada_id):
    paciente_id = int(request.form["paciente_id"])

    # La entrada debe existir, ser de esta clínica y de este paciente: si no,
    # se subirían imágenes a la carpeta de otro.
    if not (sel("historial", "id").eq("id", entrada_id)
            .eq("paciente_id", paciente_id).limit(1).execute().data):
        abort(404)

    upd("historial", {
        "fecha": request.form.get("fecha") or hoy().isoformat(),
        "diagnostico": (request.form.get("diagnostico") or "").strip() or None,
        "tratamiento": (request.form.get("tratamiento") or "").strip() or None,
        "notas": (request.form.get("notas") or "").strip() or None,
    }).eq("id", entrada_id).execute()

    for fallo in _guardar_imagenes(entrada_id, paciente_id)[1]:
        flash(fallo, "warning")

    flash("Evolución corregida.", "success")
    return redirect(url_for("pacientes.detalle", paciente_id=paciente_id))


@bp.route("/<int:entrada_id>/eliminar", methods=["POST"])
@requiere_titular
def eliminar(entrada_id):
    paciente_id = int(request.form["paciente_id"])

    # Borramos primero los archivos del bucket; el ON DELETE CASCADE
    # se encarga después de las filas de historial_imagenes.
    imagenes = (
        sel("historial_imagenes", "storage_path")
        .eq("historial_id", entrada_id).execute().data or []
    )
    for img in imagenes:
        borrar_imagen(img["storage_path"])

    dele("historial").eq("id", entrada_id).execute()
    flash("Entrada eliminada del historial.", "info")
    return redirect(url_for("pacientes.detalle", paciente_id=paciente_id))


@bp.route("/imagen/<int:imagen_id>/eliminar", methods=["POST"])
@requiere_titular
def eliminar_imagen(imagen_id):
    paciente_id = int(request.form["paciente_id"])

    resp = sel("historial_imagenes", "storage_path").eq("id", imagen_id).execute()
    if resp.data:
        borrar_imagen(resp.data[0]["storage_path"])

    dele("historial_imagenes").eq("id", imagen_id).execute()
    flash("Imagen eliminada.", "info")
    return redirect(url_for("pacientes.detalle", paciente_id=paciente_id))
