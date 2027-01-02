"""
Sesión, permisos y aislamiento por clínica.

El sistema es multi-inquilino: cada clínica que alquila KrizDent ve solo sus
propios datos. Ese aislamiento NO se deja al criterio de cada consulta —
se centraliza en los ayudantes sel/ins/upd/dele de este módulo, que inyectan
solos el clinica_id de la sesión. Una consulta que use sb.table() directamente
se salta el aislamiento y podría mostrar pacientes de otra clínica; por eso
los módulos operativos deben usar siempre estos ayudantes.

El superadministrador (dueño de la plataforma) no pertenece a ninguna clínica:
su clinica_id es nulo, y el guardia de abajo solo lo deja entrar al panel de
administración. Así, quien alquila el sistema nunca ve historias clínicas.
"""

import time
from datetime import date, datetime, timezone
from functools import wraps
from hmac import compare_digest

from flask import (abort, flash, g, has_request_context, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from services.constantes import MODULO_DE_BLUEPRINT, MODULOS
from services.fechas import hoy
from services.seguridad import huella_de_clave
from services.base import sb

# PostgreSQL anota en el registro de cambios quién hizo cada uno.
if hasattr(sb, "quien"):
    sb.quien = lambda: session.get("usuario_id") if has_request_context() else None

# Aunque se use a diario, cada semana hay que volver a escribir la contraseña.
DURACION_MAXIMA = 7 * 24 * 3600

# Endpoints que se pueden ver sin haber iniciado sesión.
LIBRES = {"auth.entrar", "publico.inicio", "static"}
# Blueprints que un usuario de clínica puede usar siempre, sin importar su plan.
SIEMPRE = {"auth"}


# ---------------------------------------------------------------------
# Contraseñas
# ---------------------------------------------------------------------

def hashear(clave: str) -> str:
    return generate_password_hash(clave)


def clave_correcta(usuario: dict, clave: str) -> bool:
    return check_password_hash(usuario.get("password_hash") or "", clave)


# ---------------------------------------------------------------------
# Búsqueda de cuentas
# ---------------------------------------------------------------------

def buscar_cuentas(campo: str, valor: str, columnas: str = "*") -> list:
    """
    Cuentas cuyo usuario o correo es EXACTAMENTE el valor, sin distinguir
    mayúsculas. ilike trata % _ y * como comodines: se escapan los dos
    primeros y se vuelve a comparar aquí, para que nadie entre con "%".
    """
    if not valor:
        return []
    patron = valor.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    filas = sb.table("usuarios").select(columnas).ilike(campo, patron).execute().data or []
    return [f for f in filas if (f.get(campo) or "").lower() == valor.lower()]


# ---------------------------------------------------------------------
# Sesión
# ---------------------------------------------------------------------

def _olvidar_cache() -> None:
    """
    usuario_actual() y clinica_actual() cachean su resultado en g para no
    consultar dos veces por petición. Al entrar o salir ese caché queda
    desactualizado dentro de la MISMA petición, así que hay que soltarlo:
    si no, justo después del login se seguiría viendo "sin sesión".
    """
    g.pop("usuario", None)
    g.pop("clinica", None)


def iniciar_sesion(usuario: dict) -> None:
    session.clear()
    session["usuario_id"] = usuario["id"]
    session["huella"] = huella_de_clave(usuario)
    session["desde"] = int(time.time())
    session.permanent = True
    _olvidar_cache()
    sb.table("usuarios").update(
        {"ultimo_acceso": datetime.now(timezone.utc).isoformat()}
    ).eq("id", usuario["id"]).execute()


def cerrar_sesion() -> None:
    session.clear()
    _olvidar_cache()


def usuario_actual():
    """El usuario de la sesión, leído una sola vez por petición."""
    if "usuario" in g:
        return g.usuario
    g.usuario = None
    uid = session.get("usuario_id")
    if uid and time.time() - session.get("desde", 0) < DURACION_MAXIMA:
        filas = sb.table("usuarios").select("*").eq("id", uid).limit(1).execute().data
        # La huella deja de coincidir cuando cambia la contraseña.
        if (filas and filas[0]["activo"]
                and compare_digest(session.get("huella") or "", huella_de_clave(filas[0]))):
            g.usuario = filas[0]
    return g.usuario


def clinica_actual():
    """La clínica del usuario en sesión (None si es superadministrador)."""
    if "clinica" in g:
        return g.clinica
    g.clinica = None
    usuario = usuario_actual()
    if usuario and usuario.get("clinica_id"):
        filas = sb.table("clinicas").select("*").eq("id", usuario["clinica_id"]).limit(1).execute().data
        g.clinica = filas[0] if filas else None
    return g.clinica


def clinica_id() -> int:
    """Id de la clínica en sesión. Falla fuerte si no hay: nunca consultar sin ella."""
    clinica = clinica_actual()
    if not clinica:
        raise RuntimeError(
            "Consulta a datos de clínica sin clínica en sesión. "
            "El superadministrador no debe entrar a los módulos operativos."
        )
    return clinica["id"]


def datos_clinica() -> dict:
    """
    Membrete para los PDF (recetas, historia clínica). Sale de la clínica en
    sesión, no de la constante CLINICA: si no, una clínica que alquila el
    sistema imprimiría sus recetas con el nombre y la dirección de KrizDent.
    """
    from services.constantes import CLINICA          # import local: evita el ciclo

    actual = clinica_actual()
    if not actual:
        base = dict(CLINICA)
        base["telefonos"] = [base["celular"]] if base.get("celular") else []
        return base

    # Hasta 3 números; los vacíos no ocupan lugar en el encabezado.
    telefonos = [
        (actual.get(campo) or "").strip()
        for campo in ("telefono", "telefono2", "telefono3")
    ]
    telefonos = [t for t in telefonos if t]

    return {
        "nombre": actual["nombre"],
        "telefonos": telefonos,
        "celular": telefonos[0] if telefonos else "",   # el principal, para encabezados de una línea
        "direccion": actual.get("direccion") or "",
        "eslogan": CLINICA["eslogan"],
    }


def logo_clinica():
    """
    Bytes del logo de la clínica en sesión, para incrustarlo en un PDF; None
    si no tiene o no se pudo traer.

    Se descartan los SVG porque reportlab no los dibuja, y cualquier fallo de
    red devuelve None a propósito: una receta no debe quedarse sin imprimir
    porque el logo tardó. Se cachea por petición porque el encabezado se
    vuelve a pintar en cada página del PDF.
    """
    from services.storage import leer, ruta_de_url     # import local: solo lo usa el PDF

    if "logo_bytes" in g:
        return g.logo_bytes

    g.logo_bytes = None
    ruta = ruta_de_url((clinica_actual() or {}).get("logo_url"))
    if ruta and not ruta.endswith(".svg"):
        encontrado = leer(ruta)
        g.logo_bytes = encontrado[0] if encontrado else None
    return g.logo_bytes


def es_superadmin() -> bool:
    usuario = usuario_actual()
    return bool(usuario and usuario["rol"] == "superadmin")


# ---------------------------------------------------------------------
# Permisos
# ---------------------------------------------------------------------

def modulos_visibles() -> list:
    """
    Lo que el usuario ve = lo que su clínica contrató ∩ lo que su titular le
    asignó. El titular de la clínica ve todo el plan sin necesidad de reparto.
    """
    clinica = clinica_actual()
    usuario = usuario_actual()
    if not clinica or not usuario:
        return []
    del_plan = [m for m in (clinica.get("modulos") or []) if m in MODULOS]
    if usuario["rol"] == "dueno":
        return del_plan
    propios = set(usuario.get("modulos") or [])
    return [m for m in del_plan if m in propios]


def puede(modulo: str) -> bool:
    return modulo in modulos_visibles()


def suscripcion_vigente(clinica: dict) -> bool:
    if not clinica or not clinica.get("activa"):
        return False
    vence = clinica.get("vence_el")
    if not vence:
        return True                      # sin fecha = sin vencimiento
    if isinstance(vence, str):
        vence = date.fromisoformat(vence)
    return vence >= hoy()


# ---------------------------------------------------------------------
# Guardia global
# ---------------------------------------------------------------------

def registrar_guardia(app):
    """
    Un único punto de control antes de cada petición. Se hace así, y no con un
    decorador por vista, porque un decorador se puede olvidar al agregar una
    ruta nueva — y aquí el olvido significaría filtrar historias clínicas.
    """

    @app.before_request
    def _guardia():
        endpoint = request.endpoint
        if endpoint is None or endpoint in LIBRES:
            return None

        usuario = usuario_actual()
        if not usuario:
            if request.method == "POST" or request.headers.get("Accept", "").startswith("application/json"):
                return {"ok": False, "error": "Sesión expirada"}, 401
            return redirect(url_for("auth.entrar", siguiente=request.full_path))

        blueprint = request.blueprint or ""
        if blueprint in SIEMPRE:
            return None

        # Entró con una contraseña débil (las antiguas de 5 caracteres): no
        # avanza hasta cambiarla.
        if session.get("cambiar_clave"):
            if request.is_json:
                return {"ok": False, "error": "Primero cambia tu contraseña."}, 403
            return redirect(url_for("auth.perfil"))

        # El superadministrador solo administra la plataforma.
        if usuario["rol"] == "superadmin":
            if blueprint in ("admin", "archivos"):     # archivos: solo los logos
                return None
            return redirect(url_for("admin.clinicas"))

        # A partir de aquí es un usuario de clínica: el panel de administración
        # de la plataforma le queda fuera del alcance.
        if blueprint == "admin":
            return render_template("error.html", codigo=403,
                                   titulo="Sin acceso",
                                   detalle="Esta zona es solo del administrador de la plataforma."), 403

        clinica = clinica_actual()
        if not suscripcion_vigente(clinica):
            return render_template("auth/suscripcion.html", clinica=clinica), 402

        modulo = MODULO_DE_BLUEPRINT.get(blueprint)
        if modulo and not puede(modulo):
            return render_template("error.html", codigo=403,
                                   titulo="Módulo no disponible",
                                   detalle=f"Tu cuenta no tiene acceso a «{MODULOS.get(modulo, modulo)}». "
                                           "Pídeselo al titular de la clínica."), 403
        return None

    @app.context_processor
    def _contexto():
        """Lo que la plantilla base necesita para pintar el menú y el usuario."""
        return {
            "usuario_sesion": usuario_actual(),
            "clinica_sesion": clinica_actual(),
            "modulos_visibles": modulos_visibles(),
            "es_superadmin": es_superadmin(),
            "es_titular": es_titular(),
        }


def es_titular() -> bool:
    usuario = usuario_actual()
    return bool(usuario and usuario["rol"] == "dueno")


def requiere_titular(vista):
    """
    Solo el titular administra a su gente. No se controla por módulo porque
    no es algo que se contrate: viene con ser el titular de la clínica.
    """
    @wraps(vista)
    def envoltura(*args, **kwargs):
        if not es_titular():
            return render_template(
                "error.html", codigo=403,
                titulo="Solo el titular",
                detalle="Esta zona es del titular de la clínica.",
            ), 403
        return vista(*args, **kwargs)
    return envoltura


def requiere_superadmin(vista):
    """Refuerzo por vista para el blueprint de administración."""
    @wraps(vista)
    def envoltura(*args, **kwargs):
        if not es_superadmin():
            flash("Solo el administrador de la plataforma puede hacer eso.", "danger")
            return redirect(url_for("auth.entrar"))
        return vista(*args, **kwargs)
    return envoltura


# ---------------------------------------------------------------------
# Consultas con aislamiento automático
# ---------------------------------------------------------------------

def _tabla(tabla: str):
    """
    La tabla, ya declarada para la clínica de la sesión. Con PostgreSQL la base
    aplica además sus propias políticas (RLS) con ese dato; con Supabase, que
    entra con la llave de servicio, el filtro es el de estos ayudantes.
    """
    por_clinica = getattr(sb, "para_clinica", None)
    return (por_clinica(clinica_id()) if por_clinica else sb).table(tabla)


def contiene(consulta, columnas, texto: str):
    """Filtra las filas que contienen el texto en alguna de las columnas."""
    limpio = texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    patron = f"%{limpio}%"
    if hasattr(consulta, "alguna_ilike"):
        return consulta.alguna_ilike(columnas, patron)
    # En Supabase el valor va entre comillas: sin ellas, buscar «Pérez, Ana» se
    # leería como dos condiciones y fallaría.
    citado = patron.replace("\\", "\\\\").replace('"', '\\"')
    return consulta.or_(",".join(f'{c}.ilike."{citado}"' for c in columnas))


def sel(tabla: str, columnas: str = "*", **kw):
    """SELECT ya filtrado por la clínica de la sesión."""
    return _tabla(tabla).select(columnas, **kw).eq("clinica_id", clinica_id())


# Columnas que apuntan a otra tabla de la clínica.
REFERENCIAS = {
    "paciente_id":    "pacientes",
    "profesional_id": "profesionales",
    "tratamiento_id": "tratamientos",
    "historial_id":   "historial",
    "producto_id":    "productos_almacen",
}


def _comprobar_referencias(datos) -> None:
    """
    Impide colgar un dato de un paciente (o tratamiento, producto...) de otra
    clínica cambiando el número en la dirección o en el formulario. Vive en los
    ayudantes, y no en cada ruta, para que una ruta nueva no lo pueda olvidar.
    """
    ya_vistas = g.setdefault("referencias_ok", set())
    for fila in datos if isinstance(datos, list) else [datos]:
        for columna, tabla in REFERENCIAS.items():
            valor = fila.get(columna)
            if valor is None or (tabla, valor) in ya_vistas:
                continue
            if not sel(tabla, "id").eq("id", valor).limit(1).execute().data:
                abort(404)
            ya_vistas.add((tabla, valor))


def ins(tabla: str, datos):
    """INSERT con el clinica_id de la sesión puesto automáticamente."""
    _comprobar_referencias(datos)
    cid = clinica_id()
    if isinstance(datos, list):
        datos = [{**fila, "clinica_id": cid} for fila in datos]
    else:
        datos = {**datos, "clinica_id": cid}
    return _tabla(tabla).insert(datos)


def ups(tabla: str, datos, **kw):
    """
    UPSERT con el clinica_id puesto. No lleva filtro .eq() porque el conflicto
    lo resuelve la clave única de la tabla. Esas claves cuelgan siempre de
    paciente_id, y por eso antes se comprueba que el paciente sea de la clínica:
    sin eso se podría pisar el odontograma de un paciente ajeno.
    """
    _comprobar_referencias(datos)
    cid = clinica_id()
    if isinstance(datos, list):
        datos = [{**fila, "clinica_id": cid} for fila in datos]
    else:
        datos = {**datos, "clinica_id": cid}
    return _tabla(tabla).upsert(datos, **kw)


def upd(tabla: str, datos: dict):
    """UPDATE que solo puede tocar filas de la clínica de la sesión."""
    _comprobar_referencias(datos)
    return _tabla(tabla).update(datos).eq("clinica_id", clinica_id())


def dele(tabla: str):
    """DELETE que solo puede borrar filas de la clínica de la sesión."""
    return _tabla(tabla).delete().eq("clinica_id", clinica_id())
