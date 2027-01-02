"""
Entrar, salir y gestionar la propia cuenta.

Este blueprint es el único accesible sin sesión, y por eso el guardia de
services/auth.py lo deja pasar entero: si lo bloqueara, nadie podría llegar
nunca a la pantalla de inicio de sesión.
"""

from flask import (Blueprint, flash, redirect, render_template, request,
                   session, url_for)

from services.auth import (buscar_cuentas, clave_correcta, cerrar_sesion,
                           hashear, iniciar_sesion, modulos_visibles,
                           usuario_actual)
from services.constantes import MODULOS
from services.seguridad import (LARGO_MINIMO_CLAVE, huella_de_clave, intentos,
                                problema_de_clave, ruta_interna, topes_de_ingreso)
from services.base import sb


bp = Blueprint("auth", __name__)

# Se compara contra este hash cuando la cuenta no existe, para que la respuesta
# tarde lo mismo y no delate qué usuarios son reales.
_HASH_DE_RELLENO = hashear("cuenta-inexistente")

# Dónde cae cada módulo al entrar, si el usuario no tiene "panel".
INICIO_DE_MODULO = {
    "panel":         "dashboard.index",
    "pacientes":     "pacientes.lista",
    "agenda":        "citas.lista",
    "seguimiento":   "seguimiento.index",
    "presupuestos":  "finanzas.lista",
    "caja":          "caja.index",
    "recetas":       "recetas.lista",
    "almacen":       "almacen.lista",
    "reportes":      "reportes.index",
    "profesionales": "profesionales.lista",
}


def _destino_tras_entrar(usuario) -> str:
    if usuario["rol"] == "superadmin":
        return url_for("admin.clinicas")
    for modulo in modulos_visibles():
        destino = INICIO_DE_MODULO.get(modulo)
        if destino:
            return url_for(destino)
    # Sin ningún módulo asignado: al menos que vea su cuenta y el aviso.
    return url_for("auth.perfil")


@bp.route("/entrar", methods=["GET", "POST"])
def entrar():
    if usuario_actual():
        return redirect(_destino_tras_entrar(usuario_actual()))

    siguiente = ruta_interna(request.args.get("siguiente", ""))

    if request.method == "POST":
        nombre_usuario = (request.form.get("usuario") or "").strip()
        clave = request.form.get("clave") or ""

        topes = topes_de_ingreso(nombre_usuario)
        espera = intentos.minutos_de_espera(topes)
        if espera:
            flash(f"Demasiados intentos fallidos. Vuelve a probar en {espera} min.", "danger")
            return render_template("auth/entrar.html", usuario=nombre_usuario, siguiente=siguiente), 429

        # No distingue mayúsculas: "Admin" y "admin" entran igual.
        filas = buscar_cuentas("usuario", nombre_usuario)
        usuario = filas[0] if filas else None
        clave_ok = clave_correcta(usuario or {"password_hash": _HASH_DE_RELLENO}, clave)

        # Mismo mensaje para usuario inexistente y clave mala: decir cuál de
        # los dos falló le confirmaría a un atacante qué cuentas existen.
        if not usuario or not usuario["activo"] or not clave_ok:
            intentos.anotar_fallo(topes)
            flash("Usuario o contraseña incorrectos.", "danger")
            return render_template("auth/entrar.html", usuario=nombre_usuario, siguiente=siguiente), 401

        # Se olvidan los fallos de esta cuenta, no los del equipo: si no, quien
        # ya tiene una cuenta podría probar las demás sin límite.
        intentos.olvidar(llave for llave in topes if llave[0] != "equipo")
        iniciar_sesion(usuario)
        if problema_de_clave(clave, usuario["usuario"]):
            session["cambiar_clave"] = True
            return redirect(url_for("auth.perfil"))
        destino = ruta_interna(request.form.get("siguiente", ""))
        return redirect(destino or _destino_tras_entrar(usuario))

    return render_template("auth/entrar.html", usuario="", siguiente=siguiente)


@bp.route("/salir", methods=["POST", "GET"])
def salir():
    cerrar_sesion()
    flash("Sesión cerrada.", "info")
    return redirect(url_for("auth.entrar"))


@bp.route("/perfil", methods=["GET", "POST"])
def perfil():
    """Cada quien puede cambiar su nombre y su propia contraseña."""
    usuario = usuario_actual()
    if not usuario:
        return redirect(url_for("auth.entrar"))

    if request.method == "POST":
        accion = request.form.get("accion")

        if accion == "datos":
            nombre = (request.form.get("nombre") or "").strip()
            email = (request.form.get("email") or "").strip().lower() or None

            # El correo no sirve para entrar, pero sí para recuperar la clave
            # y recibir avisos: por eso debe seguir siendo único.
            ocupado = any(c["id"] != usuario["id"]
                          for c in buscar_cuentas("email", email, "id, email"))

            if not nombre:
                flash("El nombre no puede quedar vacío.", "danger")
            elif ocupado:
                flash(f"Otra cuenta ya usa el correo {email}.", "danger")
            else:
                sb.table("usuarios").update(
                    {"nombre": nombre, "email": email}
                ).eq("id", usuario["id"]).execute()
                flash("Datos actualizados.", "success")

        elif accion == "clave":
            actual = request.form.get("clave_actual") or ""
            nueva = request.form.get("clave_nueva") or ""
            repetir = request.form.get("clave_repetir") or ""

            tope = {("perfil", usuario["id"]): 5}
            espera = intentos.minutos_de_espera(tope)
            problema = problema_de_clave(nueva, usuario["usuario"])
            if espera:
                flash(f"Demasiados intentos fallidos. Vuelve a probar en {espera} min.", "danger")
            elif not clave_correcta(usuario, actual):
                intentos.anotar_fallo(tope)
                flash("La contraseña actual no es correcta.", "danger")
            elif problema:
                flash(problema, "danger")
            elif nueva == actual:
                flash("La contraseña nueva debe ser distinta de la actual.", "danger")
            elif nueva != repetir:
                flash("La contraseña nueva y su repetición no coinciden.", "danger")
            else:
                nuevo_hash = hashear(nueva)
                sb.table("usuarios").update(
                    {"password_hash": nuevo_hash}
                ).eq("id", usuario["id"]).execute()
                # Esta sesión sigue; las de otros equipos se cierran solas.
                session["huella"] = huella_de_clave({**usuario, "password_hash": nuevo_hash})
                session.pop("cambiar_clave", None)
                intentos.olvidar(tope)
                flash("Contraseña actualizada. Se cerró la sesión en los demás equipos.", "success")

        return redirect(url_for("auth.perfil"))

    return render_template("auth/perfil.html", usuario=usuario, modulos=MODULOS,
                           largo_clave=LARGO_MINIMO_CLAVE,
                           debe_cambiar=bool(session.get("cambiar_clave")))
