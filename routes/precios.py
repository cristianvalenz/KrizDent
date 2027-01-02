"""Catálogo de precios sugeridos. Cambiarlo no toca los presupuestos ya hechos."""

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from services.auth import ins, requiere_titular, sel, upd
from services.dinero import leer_monto
from services.fechas import ahora
from services.precios_sugeridos import CATEGORIAS_PRECIO, filas_sugeridas

bp = Blueprint("precios", __name__, url_prefix="/precios")


def catalogo(solo_activos: bool = True) -> dict:
    """{categoría: [precios]}, en el orden de CATEGORIAS_PRECIO."""
    consulta = sel("precios", "*")
    if solo_activos:
        consulta = consulta.eq("activo", True)
    filas = consulta.order("nombre").execute().data or []
    grupos = {clave: [f for f in filas if f["categoria"] == clave] for clave in CATEGORIAS_PRECIO}
    return {clave: lista for clave, lista in grupos.items() if lista}


@bp.route("/")
def lista():
    grupos = catalogo(solo_activos=False)
    return render_template(
        "precios/lista.html", grupos=grupos, categorias=CATEGORIAS_PRECIO,
        ultima=max((p["actualizado_en"] for g in grupos.values() for p in g), default=None))


def _datos():
    """Lo escrito en el formulario, o None si falta el nombre o el precio."""
    nombre = (request.form.get("nombre") or "").strip()[:120]
    precio = leer_monto(request.form.get("precio"), permite_cero=True)
    categoria = request.form.get("categoria")
    if not nombre or precio is None or categoria not in CATEGORIAS_PRECIO:
        flash("Escribe el tratamiento y un precio válido.", "danger")
        return None
    return {"nombre": nombre, "precio": precio, "categoria": categoria, "sugerido": False,
            "actualizado_en": ahora().isoformat()}


@bp.route("/nuevo", methods=["POST"])
@requiere_titular
def nuevo():
    datos = _datos()
    if datos:
        ins("precios", datos).execute()
        flash(f"«{datos['nombre']}» agregado al catálogo.", "success")
    return redirect(url_for("precios.lista"))


@bp.route("/<int:precio_id>/editar", methods=["POST"])
@requiere_titular
def editar(precio_id):
    datos = _datos()
    if datos:
        if not upd("precios", datos).eq("id", precio_id).execute().data:
            abort(404)
        flash("Precio actualizado. Los presupuestos ya hechos no cambian.", "success")
    return redirect(url_for("precios.lista"))


@bp.route("/<int:precio_id>/estado", methods=["POST"])
@requiere_titular
def cambiar_estado(precio_id):
    upd("precios", {"activo": request.form.get("activo") == "1"}).eq("id", precio_id).execute()
    return redirect(url_for("precios.lista"))


@bp.route("/sugeridos", methods=["POST"])
@requiere_titular
def cargar_sugeridos():
    if sel("precios", "id").limit(1).execute().data:
        flash("El catálogo ya tiene precios: no se agregó nada.", "info")
    else:
        ins("precios", filas_sugeridas()).execute()
        flash("Precios sugeridos cargados. Cámbialos por los tuyos.", "success")
    return redirect(url_for("precios.lista"))
