"""
KrizDent — Sistema de gestión para centro odontológico.

Punto de entrada de la aplicación Flask.
Ejecutar con:  python app.py
"""

import os
from datetime import timedelta

from flask import Flask, render_template
from werkzeug.middleware.proxy_fix import ProxyFix

from services.entorno import cargar as cargar_entorno

# Carga las variables de .env.local y .env ANTES de importar cualquier módulo
# que las necesite (services/base.py elige la base de datos al importarse).
cargar_entorno()

from routes.actividad import bp as actividad_bp            # noqa: E402
from routes.admin import bp as admin_bp                    # noqa: E402
from routes.almacen import bp as almacen_bp                # noqa: E402
from routes.archivos import bp as archivos_bp              # noqa: E402
from routes.auth import bp as auth_bp                      # noqa: E402
from routes.caja import bp as caja_bp                      # noqa: E402
from routes.citas import bp as citas_bp                    # noqa: E402
from routes.consentimientos import bp as consentimientos_bp  # noqa: E402
from routes.dashboard import bp as dashboard_bp            # noqa: E402
from routes.equipo import bp as equipo_bp                  # noqa: E402
from routes.ficha_medica import bp as ficha_medica_bp      # noqa: E402
from routes.finanzas import bp as finanzas_bp              # noqa: E402
from routes.historial import bp as historial_bp            # noqa: E402
from routes.laboratorio import bp as laboratorio_bp        # noqa: E402
from routes.odontograma import bp as odont_bp              # noqa: E402
from routes.pacientes import bp as pacientes_bp            # noqa: E402
from routes.precios import bp as precios_bp                # noqa: E402
from routes.periodontograma import bp as periodontograma_bp  # noqa: E402
from routes.profesionales import bp as profesionales_bp    # noqa: E402
from routes.publico import bp as publico_bp                # noqa: E402
from routes.recetas import bp as recetas_bp                # noqa: E402
from routes.reportes import bp as reportes_bp              # noqa: E402
from routes.seguimiento import bp as seguimiento_bp        # noqa: E402
from services.avisos import citas_por_avisar               # noqa: E402
from services.auth import registrar_guardia                # noqa: E402
from services.filtros import registrar_filtros             # noqa: E402
from services.seguimiento import enlace_cita                # noqa: E402
from services.seguridad import leer_secret_key, registrar_seguridad  # noqa: E402


def crear_app() -> Flask:
    """Construye y configura la instancia de Flask (patrón application factory)."""
    app = Flask(__name__)

    # Sin una clave propia la aplicación no arranca (ver services/seguridad.py).
    app.config["SECRET_KEY"] = leer_secret_key()
    # Aun en modo desarrollo, un fallo muestra la página de error y deja el
    # detalle en la consola, nunca en el navegador.
    app.config["PROPAGATE_EXCEPTIONS"] = False

    # Detrás de un proxy (Render, nginx) la IP real llega en una cabecera. Solo
    # se le cree si se activa a propósito: sin proxy, cualquiera la falsifica.
    if os.getenv("PROXY_CONFIABLE", "0") == "1":
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

    # Límite de subida: 8 MB por archivo. Una radiografía panorámica JPG pesa ~1-3 MB.
    app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024

    # La sesión se cierra tras 12 horas sin uso: alcanza para la jornada y no deja
    # abierta hasta el día siguiente una PC con historias clínicas. Además vence a
    # los 7 días aunque se use (ver usuario_actual).
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=12)
    # Un formulario sin archivos no necesita más que esto (la firma es lo mayor).
    app.config["MAX_FORM_MEMORY_SIZE"] = 2 * 1024 * 1024
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    # En producción (Render sirve por HTTPS) la cookie no debe viajar en claro.
    app.config["SESSION_COOKIE_SECURE"] = os.getenv("FLASK_DEBUG", "0") != "1"

    # Filtros Jinja propios: |fecha, |hora, |edad, etc.
    registrar_filtros(app)
    app.jinja_env.filters["whatsapp_cita"] = enlace_cita
    app.jinja_env.globals["citas_por_avisar"] = citas_por_avisar
    # Rechazo de envíos ajenos y cabeceras. Va primero: se comprueba antes
    # que la sesión.
    registrar_seguridad(app)
    # Sesión, permisos y aislamiento por clínica. Va antes de los blueprints
    # para que el before_request cubra todas las rutas que se registren luego.
    registrar_guardia(app)

    # Cada módulo del sistema vive en su propio blueprint.
    app.register_blueprint(publico_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(archivos_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(pacientes_bp)
    app.register_blueprint(ficha_medica_bp)
    app.register_blueprint(citas_bp)
    app.register_blueprint(historial_bp)
    app.register_blueprint(odont_bp)
    app.register_blueprint(recetas_bp)
    app.register_blueprint(almacen_bp)
    app.register_blueprint(finanzas_bp)
    app.register_blueprint(precios_bp)
    app.register_blueprint(laboratorio_bp)
    app.register_blueprint(consentimientos_bp)
    app.register_blueprint(reportes_bp)
    app.register_blueprint(periodontograma_bp)
    app.register_blueprint(profesionales_bp)
    app.register_blueprint(equipo_bp)
    app.register_blueprint(caja_bp)
    app.register_blueprint(seguimiento_bp)
    app.register_blueprint(actividad_bp)

    # ---- Manejo de errores ------------------------------------------------
    # Cada archivo de diseño lleva su fecha en la dirección: así el navegador toma
    # el nuevo apenas cambia, sin tener que pulsar Ctrl + F5.
    @app.url_defaults
    def version_de_estaticos(endpoint, valores):
        if endpoint == "static" and "v" not in valores:
            ruta = os.path.join(app.static_folder, valores.get("filename", ""))
            if os.path.isfile(ruta):
                valores["v"] = int(os.path.getmtime(ruta))

    @app.errorhandler(404)
    def no_encontrado(_e):
        return render_template(
            "error.html",
            codigo=404,
            titulo="Esa página no existe",
            detalle="Revisa el enlace o vuelve al panel principal.",
        ), 404

    @app.errorhandler(413)
    def archivo_muy_grande(_e):
        return render_template(
            "error.html",
            codigo=413,
            titulo="El archivo pesa demasiado",
            detalle="El límite por imagen es 8 MB. Reduce la resolución e inténtalo otra vez.",
        ), 413

    @app.errorhandler(500)
    def error_interno(_e):
        return render_template(
            "error.html",
            codigo=500,
            titulo="Algo falló en el servidor",
            detalle="Revisa la consola donde corre Flask para ver el detalle técnico.",
        ), 500

    return app


app = crear_app()


if __name__ == "__main__":
    # host="0.0.0.0" permite que la segunda persona del consultorio entre
    # desde otra PC de la misma red usando http://IP-DE-ESTA-PC:5000
    app.run(
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", 5000)),
        debug=os.getenv("FLASK_DEBUG", "0") == "1",
        # El depurador web permite ejecutar código desde el navegador, y la app
        # escucha en toda la red del consultorio. La recarga automática sigue.
        use_debugger=False,
    )
