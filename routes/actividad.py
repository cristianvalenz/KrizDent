"""Registro de cambios: quién hizo qué y cuándo. Lo escribe la base de datos."""

from datetime import date, timedelta

from flask import Blueprint, render_template, request

from services.auth import clinica_id, requiere_titular, sel
from services.base import sb
from services.constantes import TABLAS_ACTIVIDAD
from services.fechas import hoy
from services.respaldos import ultima_copia

bp = Blueprint("actividad", __name__, url_prefix="/actividad")

LIMITE = 200
OCULTOS = {"id", "clinica_id", "creado_en", "storage_path", "url", "firma_url", "logo_path", "paciente_id"}


def _texto(valor) -> str:
    if valor is None or valor == "":
        return "vacío"
    if isinstance(valor, bool):
        return "sí" if valor else "no"
    if isinstance(valor, (dict, list)):
        return "(detalle)"
    texto = str(valor)
    return texto if len(texto) <= 90 else texto[:87] + "…"


def _detalle(fila: dict) -> list:
    """[(campo, antes, después)] — al crear o eliminar, solo un valor."""
    antes, despues = fila["antes"] or {}, fila["despues"] or {}
    salida = []
    for campo in (despues or antes):
        if campo in OCULTOS or (fila["accion"] != "cambió" and (despues or antes)[campo] in (None, "", False)):
            continue
        nombre = "contraseña" if campo == "password_hash" else campo.replace("_", " ").removesuffix(" id")
        salida.append((nombre,
                       _texto(antes.get(campo)) if fila["accion"] == "cambió" and campo in antes else None,
                       _texto(despues[campo] if campo in despues else antes.get(campo))))
    return salida[:8]


def _dia(texto, defecto: date) -> date:
    try:
        return date.fromisoformat(texto or "")
    except ValueError:
        return defecto


@bp.route("/")
@requiere_titular
def index():
    hasta = _dia(request.args.get("hasta"), hoy())
    desde = _dia(request.args.get("desde"), hasta - timedelta(days=7))
    tabla, persona = request.args.get("tabla") or "", request.args.get("persona") or ""

    consulta = (sel("bitacora", "*").gte("creado_en", desde.isoformat())
                .lt("creado_en", (hasta + timedelta(days=1)).isoformat()))
    if tabla in TABLAS_ACTIVIDAD:
        consulta = consulta.eq("tabla", tabla)
    if persona.isdigit():
        consulta = consulta.eq("usuario_id", int(persona))
    filas = consulta.order("id", desc=True).limit(LIMITE).execute().data or []

    ids = {f["paciente_id"] for f in filas if f["paciente_id"]}
    nombres = ({p["id"]: p["nombre"] for p in
                sel("pacientes", "id, nombre").in_("id", list(ids)).execute().data or []} if ids else {})
    for f in filas:
        f["paciente"] = nombres.get(f["paciente_id"])
        f["detalle"] = _detalle(f)

    equipo = (sb.table("usuarios").select("id, nombre").eq("clinica_id", clinica_id())
              .order("nombre").execute().data or [])
    return render_template("actividad/index.html", filas=filas, tablas=TABLAS_ACTIVIDAD, equipo=equipo,
                           desde=desde.isoformat(), hasta=hasta.isoformat(), tabla=tabla, persona=persona,
                           limite=LIMITE, copia=ultima_copia())
