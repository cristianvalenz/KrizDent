"""
Protecciones generales del sistema, reunidas en un solo lugar.

  - La clave que firma las sesiones (SECRET_KEY) es obligatoria.
  - Reglas de contraseña, iguales en la web y en la terminal.
  - Límite de intentos al iniciar sesión.
  - Rechazo de formularios enviados desde otra página web (CSRF).
  - Cabeceras de seguridad para el navegador.

Este módulo no consulta la base de datos.
"""

import hashlib
import hmac
import os
import secrets
import threading
import time
from urllib.parse import urlsplit

from flask import current_app, render_template, request, session

# ---------------------------------------------------------------------
# SECRET_KEY
# ---------------------------------------------------------------------

LARGO_MINIMO_SECRETO = 32

# Valores que están publicados en el repositorio: cualquiera los conoce.
_SECRETOS_PUBLICOS = {"dev-inseguro-cambiar", "cambia-esto-por-algo-aleatorio",
                      "una-cadena-larga-y-aleatoria",
                      "pega-aqui-el-resultado-del-comando-de-abajo"}


def leer_secret_key() -> str:
    """
    Devuelve la SECRET_KEY o detiene el arranque. Con una clave conocida,
    cualquiera podría fabricar una sesión de administrador, así que es mejor
    no arrancar que arrancar abierto.
    """
    clave = os.getenv("SECRET_KEY", "").strip()
    if clave in _SECRETOS_PUBLICOS or len(clave) < LARGO_MINIMO_SECRETO:
        raise RuntimeError(
            f"Falta SECRET_KEY en el archivo .env, o es insegura (mínimo "
            f"{LARGO_MINIMO_SECRETO} caracteres). Genera una con:  "
            'python -c "import secrets; print(secrets.token_hex(32))"'
        )
    return clave


# ---------------------------------------------------------------------
# Contraseñas
# ---------------------------------------------------------------------

LARGO_MINIMO_CLAVE = 10

_CLAVES_COMUNES = {
    "1234567890", "12345678910", "0123456789", "0987654321", "123456789a",
    "contraseña", "contrasena", "contraseña1", "contrasena1", "contraseña123",
    "contrasena123", "password12", "password123", "password1234", "qwertyuiop",
    "qwerty12345", "administrador", "admin12345", "admin123456", "krizdent123",
    "krisdent123", "krizdent2026", "krisdent2026", "krizdent2027", "krisdent2027",
}


def problema_de_clave(clave: str, usuario: str = ""):
    """Devuelve por qué la contraseña no sirve, o None si está bien."""
    plana = clave.lower()
    if len(clave) < LARGO_MINIMO_CLAVE:
        return f"La contraseña debe tener al menos {LARGO_MINIMO_CLAVE} caracteres."
    if plana in _CLAVES_COMUNES or len(set(plana)) < 4:
        return "Esa contraseña es muy fácil de adivinar. Prueba con una frase corta."
    if len(usuario) >= 4 and usuario.lower() in plana:
        return "La contraseña no debe contener el nombre de usuario."
    return None


def clave_temporal() -> str:
    """Contraseña aleatoria, sin letras que se confundan al dictarla."""
    letras = "abcdefghjkmnpqrstuvwxyz23456789"
    return "-".join("".join(secrets.choice(letras) for _ in range(4)) for _ in range(4))


def huella_de_clave(usuario: dict) -> str:
    """
    Marca que viaja en la sesión y cambia cuando cambia la contraseña: así,
    al cambiarla, las sesiones abiertas en otros equipos dejan de valer.
    """
    texto = f"{usuario['id']}:{usuario.get('password_hash') or ''}".encode()
    secreto = current_app.config["SECRET_KEY"].encode()
    return hmac.new(secreto, texto, hashlib.sha256).hexdigest()


# ---------------------------------------------------------------------
# Límite de intentos
# ---------------------------------------------------------------------

class LimiteIntentos:
    """
    Cuenta los fallos recientes en memoria. Alcanza para un consultorio con un
    solo proceso; con varios procesos de gunicorn, cada uno lleva su cuenta.
    Se vacía al reiniciar la aplicación.
    """

    def __init__(self, ventana_seg: int = 15 * 60):
        self.ventana = ventana_seg
        self._fallos: dict = {}
        self._candado = threading.Lock()

    def _vigentes(self, llave, ahora: float) -> list:
        return [t for t in self._fallos.get(llave, []) if ahora - t < self.ventana]

    def minutos_de_espera(self, topes: dict) -> int:
        """topes = {llave: máximo de fallos}. Devuelve 0 si se puede intentar."""
        ahora = time.monotonic()
        espera = 0.0
        with self._candado:
            for llave, tope in topes.items():
                fallos = self._vigentes(llave, ahora)
                if len(fallos) >= tope:
                    espera = max(espera, self.ventana - (ahora - fallos[-tope]))
        return int(espera // 60) + 1 if espera > 0 else 0

    def anotar_fallo(self, llaves) -> None:
        ahora = time.monotonic()
        with self._candado:
            if len(self._fallos) > 5000:      # no crecer sin fin durante un ataque
                self._fallos = {k: v for k in list(self._fallos)
                                if (v := self._vigentes(k, ahora))}
            for llave in llaves:
                self._fallos[llave] = self._vigentes(llave, ahora) + [ahora]

    def olvidar(self, llaves) -> None:
        with self._candado:
            for llave in llaves:
                self._fallos.pop(llave, None)


intentos = LimiteIntentos()


def topes_de_ingreso(usuario: str) -> dict:
    """
    Tres cuentas: la cuenta desde este equipo, este equipo contra cualquier
    cuenta, y la cuenta desde cualquier equipo. La última es más alta para que
    nadie pueda dejar fuera al titular con unos pocos intentos.
    """
    ip = request.remote_addr or "?"
    nombre = usuario.lower()[:100]
    return {("cuenta-equipo", nombre, ip): 5, ("equipo", ip): 20, ("cuenta", nombre): 30}


# ---------------------------------------------------------------------
# Direcciones internas
# ---------------------------------------------------------------------

def ruta_interna(valor: str) -> str:
    """
    Devuelve la ruta si es de este mismo sitio; si no, cadena vacía. La barra
    invertida y los caracteres de control se rechazan porque el navegador lee
    "/\\otro.com" igual que "//otro.com".
    """
    valor = valor or ""
    if (not valor.startswith("/") or valor.startswith("//") or "\\" in valor
            or any(ord(c) < 32 or ord(c) == 127 for c in valor)):
        return ""
    return valor


# ---------------------------------------------------------------------
# Peticiones desde otras páginas y cabeceras
# ---------------------------------------------------------------------

_SOLO_LECTURA = {"GET", "HEAD", "OPTIONS"}


def _viene_de_aqui() -> bool:
    """
    El navegador declara desde qué página sale cada envío y una página ajena no
    puede falsificarlo. Se comprueba aquí, y no con un campo oculto en cada
    formulario, para que un formulario nuevo no se pueda quedar sin protección.
    """
    sitio = request.headers.get("Sec-Fetch-Site")
    if sitio:
        return sitio in ("same-origin", "none")
    # En la red local por http el navegador no manda Sec-Fetch-Site.
    origen = request.headers.get("Origin") or request.headers.get("Referer")
    return bool(origen) and urlsplit(origen).netloc.lower() == request.host.lower()


def registrar_seguridad(app) -> None:
    @app.before_request
    def _rechazar_envios_ajenos():
        if request.method in _SOLO_LECTURA or _viene_de_aqui():
            return None
        if request.is_json:
            return {"ok": False, "error": "Envío rechazado por seguridad. Recarga la página."}, 403
        return render_template(
            "error.html", codigo=403, titulo="Envío rechazado",
            detalle="Este formulario no salió de esta página. Recárgala e inténtalo otra vez.",
        ), 403

    @app.after_request
    def _cabeceras(respuesta):
        cab = respuesta.headers
        cab.setdefault("X-Content-Type-Options", "nosniff")
        cab.setdefault("X-Frame-Options", "SAMEORIGIN")
        cab.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        cab.setdefault("Content-Security-Policy",
                       "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                       "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
                       "frame-ancestors 'self'; object-src 'none'; base-uri 'self'; form-action 'self'")
        if request.is_secure:
            cab.setdefault("Strict-Transport-Security", "max-age=31536000")
        # Con sesión abierta, el navegador no debe guardar copias de las fichas:
        # en una PC compartida se verían con «Atrás» después de salir.
        if session.get("usuario_id") and request.endpoint != "static":
            cab["Cache-Control"] = "no-store"
        return respuesta
