"""Pruebas del ingreso y del aislamiento entre clínicas, con base simulada."""

import io
import os
import re
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Valores ficticios fijados antes de importar la app: load_dotenv() no pisa lo
# que ya existe, así que nunca se usan las credenciales reales.
os.environ.update(
    DATABASE_URL="",
    SUPABASE_URL="https://ejemplo.supabase.co",
    SUPABASE_KEY="eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoieCJ9.abc",
    SECRET_KEY="x1" * 20, FLASK_DEBUG="1", PROXY_CONFIABLE="0",
)

import app as modulo_app                       # noqa: E402
import services.auth as auth                   # noqa: E402
import services.seguridad as seg               # noqa: E402

BUENA = "molar feliz 27"
MISMO = {"Sec-Fetch-Site": "same-origin"}


class Consulta:
    """Lo justo de la interfaz de supabase-py para estas pruebas."""

    def __init__(self, base, tabla):
        self.base, self.tabla = base, tabla
        self.filtros, self.accion, self.datos, self.conflicto = [], "select", None, None

    def select(self, *_a, **_k): return self
    def order(self, *_a, **_k): return self
    def limit(self, *_a): return self
    def gte(self, *_a): return self
    def lte(self, *_a): return self
    def lt(self, *_a): return self
    def or_(self, *_a): return self

    def in_(self, c, v): self.filtros.append(lambda f: f.get(c) in v); return self
    def eq(self, c, v):
        self.filtros.append(lambda f: f.get(c) == v); return self

    def neq(self, c, v):
        self.filtros.append(lambda f: f.get(c) != v); return self

    def ilike(self, c, patron):
        # Comodines de PostgREST: % _ * (con \ se escapan los dos primeros).
        exp = ""
        i = 0
        while i < len(patron):
            ch = patron[i]
            if ch == "\\" and i + 1 < len(patron):
                i += 1; exp += re.escape(patron[i])
            elif ch in "%*": exp += ".*"
            elif ch == "_": exp += "."
            else: exp += re.escape(ch)
            i += 1
        self.filtros.append(lambda f: re.fullmatch(exp, f.get(c) or "", re.I)); return self

    def _cambio(self, accion, datos=None, on_conflict=None):
        self.accion, self.datos, self.conflicto = accion, datos, on_conflict
        return self

    def insert(self, d): return self._cambio("insert", d)
    def update(self, d): return self._cambio("update", d)
    def delete(self): return self._cambio("delete")
    def upsert(self, d, on_conflict=None): return self._cambio("upsert", d, on_conflict)

    def execute(self):
        self.base.consultas += 1
        filas = self.base.tablas.setdefault(self.tabla, [])
        if self.accion == "upsert":
            claves = self.conflicto.split(",")
            for f in filas:
                if all(f[k] == self.datos[k] for k in claves):
                    f.update(self.datos)
                    return SimpleNamespace(data=[f], count=1)
        if self.accion in ("insert", "upsert"):
            nueva = {"id": len(filas) + 1, **self.datos}
            filas.append(nueva)
            return SimpleNamespace(data=[nueva], count=1)
        elegidas = [f for f in filas if all(p(f) for p in self.filtros)]
        if self.accion == "update":
            for f in elegidas: f.update(self.datos)
        if self.accion == "delete":
            self.base.tablas[self.tabla] = [f for f in filas if f not in elegidas]
        return SimpleNamespace(data=[dict(f) for f in elegidas], count=len(elegidas))


class Base:
    def __init__(self):
        self.consultas = 0
        todos = list(auth.MODULOS)
        def u(i, clinica, nombre, clave, rol="dueno"):
            return {"id": i, "clinica_id": clinica, "usuario": nombre, "nombre": nombre, "email": None,
                    "password_hash": auth.hashear(clave), "rol": rol, "modulos": todos, "activo": True}
        self.tablas = {
            "clinicas": [{"id": n, "nombre": f"C{n}", "activa": True, "vence_el": None, "modulos": todos}
                         for n in (1, 2)],
            "usuarios": [u(1, 1, "Ana_1", BUENA), u(2, 2, "beto", BUENA), u(3, 1, "vieja", "12345"),
                         u(4, None, "jefe", BUENA, "superadmin")],
            "pacientes": [{"id": 10, "clinica_id": 1, "nombre": "P1", "activo": True},
                          {"id": 20, "clinica_id": 2, "nombre": "P2", "activo": True}],
            "odontograma": [{"id": 1, "clinica_id": 2, "paciente_id": 20, "pieza": 11,
                             "estado": "sano", "con_perno": False, "endodoncia": ""}],
            "historial": [{"id": 1, "clinica_id": 2, "paciente_id": 20}],
        }

    def table(self, nombre): return Consulta(self, nombre)


class Pruebas(unittest.TestCase):
    def setUp(self):
        self.base = Base()
        seg.intentos._fallos.clear()
        for nombre, mod in list(sys.modules.items()):
            if nombre.startswith(("routes.", "services.")) and hasattr(mod, "sb"):
                p = mock.patch.object(mod, "sb", self.base); p.start(); self.addCleanup(p.stop)

    def entrar(self, usuario="ana_1", clave=BUENA, cliente=None, **campos):
        c = cliente or modulo_app.app.test_client()
        r = c.post("/entrar", data={"usuario": usuario, "clave": clave, **campos}, headers=MISMO)
        return c, r

    # --- Ingreso ---
    def test_entra_sin_distinguir_mayusculas(self):
        c, r = self.entrar("ANA_1")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(c.get("/almacen/").status_code, 200)

    def test_los_comodines_no_sirven_como_usuario(self):
        for u in ("%", "*", "be%", "bet_", "b*"):
            self.assertEqual(self.entrar(u)[1].status_code, 401, u)

    def test_bloquea_al_sexto_intento_y_no_a_otra_cuenta(self):
        for _ in range(5):
            self.assertEqual(self.entrar(clave="mala")[1].status_code, 401)
        self.assertEqual(self.entrar()[1].status_code, 429)
        self.assertEqual(self.entrar("beto")[1].status_code, 302)

    def test_una_cuenta_propia_no_reinicia_el_limite_del_equipo(self):
        for n in range(20):
            self.entrar(f"x{n}", "mala")
            if n == 10:
                self.assertEqual(self.entrar("beto")[1].status_code, 302)
        self.assertEqual(self.entrar("beto")[1].status_code, 429)

    def test_el_bloqueo_vence(self):
        limite = seg.LimiteIntentos(900)
        with mock.patch.object(seg.time, "monotonic", return_value=100.0):
            for _ in range(5): limite.anotar_fallo(["k"])
            self.assertEqual(limite.minutos_de_espera({"k": 5}), 16)
        with mock.patch.object(seg.time, "monotonic", return_value=1001.0):
            self.assertEqual(limite.minutos_de_espera({"k": 5}), 0)

    def test_no_redirige_fuera(self):
        for malo in ("//otro.com", "/\\otro.com", "/\t/otro.com", "https://otro.com"):
            self.assertEqual(seg.ruta_interna(malo), "")
            self.assertNotIn("otro.com", self.entrar(siguiente=malo)[1].headers["Location"])
        self.assertEqual(self.entrar(siguiente="/citas/?x=1")[1].headers["Location"], "/citas/?x=1")

    # --- Contraseñas y sesiones ---
    def test_clave_debil_obliga_a_cambiarla(self):
        c, r = self.entrar("vieja", "12345")
        self.assertEqual(r.headers["Location"], "/perfil")
        self.assertEqual(c.get("/almacen/").headers["Location"], "/perfil")
        self.assertIn("demasiado fácil", c.get("/perfil").get_data(as_text=True))
        c.post("/perfil", headers=MISMO, data={"accion": "clave", "clave_actual": "12345",
               "clave_nueva": BUENA, "clave_repetir": BUENA})
        self.assertEqual(c.get("/almacen/").status_code, 200)

    def test_cambiar_la_clave_cierra_las_otras_sesiones(self):
        a, _ = self.entrar(); b, _ = self.entrar()
        a.post("/perfil", headers=MISMO, data={"accion": "clave", "clave_actual": BUENA,
               "clave_nueva": "otra frase larga", "clave_repetir": "otra frase larga"})
        self.assertEqual(a.get("/almacen/").status_code, 200)
        self.assertIn("/entrar", b.get("/almacen/").headers["Location"])

    def test_la_sesion_vence(self):
        c, _ = self.entrar()
        self.assertEqual(c.get("/almacen/").status_code, 200)
        self.assertEqual(modulo_app.app.permanent_session_lifetime.total_seconds(), 12 * 3600)
        with c.session_transaction() as s:
            s["desde"] -= 7 * 24 * 3600 + 1
        self.assertIn("/entrar", c.get("/almacen/").headers["Location"])

    def test_un_enlace_no_cierra_la_sesion(self):
        c, _ = self.entrar()
        self.assertEqual(c.get("/salir").status_code, 405)
        self.assertEqual(c.get("/almacen/").status_code, 200)
        c.post("/salir", headers=MISMO)
        self.assertIn("/entrar", c.get("/almacen/").headers["Location"])

    def test_sin_sesion_no_se_abre_nada(self):
        """Recorre todas las direcciones del sistema sin haber entrado."""
        c, libres, abiertas = modulo_app.app.test_client(), {"static", "auth.entrar", "auth.salir", "publico.inicio"}, []
        for regla in modulo_app.app.url_map.iter_rules():
            if regla.endpoint in libres:
                continue
            valores = {a: 1 if "int" in str(regla._converters.get(a).__class__).lower() else "x"
                       for a in regla.arguments}
            with modulo_app.app.test_request_context():
                destino = modulo_app.app.url_for(regla.endpoint, **valores)
            for metodo in regla.methods & {"GET", "POST"}:
                r = c.open(destino, method=metodo, headers=MISMO)
                if r.status_code not in (302, 401) or (r.status_code == 302 and "/entrar" not in r.headers["Location"]):
                    abiertas.append((metodo, destino, r.status_code))
        self.assertEqual(abiertas, [])

    def test_reglas_de_clave(self):
        for mala in ("12345", "1234567890", "aaaaaaaaaaaa", "ana_1-segura"):
            self.assertTrue(seg.problema_de_clave(mala, "Ana_1"), mala)
        self.assertIsNone(seg.problema_de_clave(BUENA, "Ana_1"))
        self.assertIsNone(seg.problema_de_clave(seg.clave_temporal(), "Ana_1"))

    def test_el_titular_no_ve_la_clave_escrita(self):
        c, _ = self.entrar()
        c.post("/equipo/3/clave", data={"clave": "secreto largo 9"}, headers=MISMO)
        pagina = c.get("/equipo/").get_data(as_text=True)
        self.assertIn("cambiada", pagina); self.assertNotIn("secreto largo 9", pagina)
        self.assertEqual(self.entrar("vieja", "secreto largo 9")[1].status_code, 302)

    def test_el_administrador_genera_una_clave_que_funciona(self):
        c, _ = self.entrar("jefe")
        c.post("/admin/usuarios/2/clave", data={"clave": ""}, headers=MISMO)
        pagina = c.get("/admin/clinicas/2").get_data(as_text=True)
        nueva = re.search(r"temporal: ([a-z0-9-]{19})", pagina).group(1)
        self.assertEqual(self.entrar("beto", nueva)[1].status_code, 302)
        c.post("/admin/clinicas/2/usuarios/nuevo", headers=MISMO,
               data={"nombre": "N", "usuario": "BETO", "clave": BUENA})
        self.assertEqual(len(self.base.tablas["usuarios"]), 4)

    def test_sin_secret_key_no_arranca(self):
        for v in ("", "dev-inseguro-cambiar", "corta", "pega-aqui-el-resultado-del-comando-de-abajo"):
            with mock.patch.dict(os.environ, SECRET_KEY=v), self.assertRaises(RuntimeError):
                seg.leer_secret_key()

    # --- Envíos ajenos y cabeceras ---
    def test_rechaza_envios_de_otra_pagina(self):
        c, _ = self.entrar()
        datos = {"accion": "datos", "nombre": "Cambiado"}
        for cab in ({"Sec-Fetch-Site": "cross-site"}, {"Origin": "https://otro.com"},
                    {"Origin": "null"}, {}):
            self.assertEqual(c.post("/perfil", data=datos, headers=cab).status_code, 403, cab)
        self.assertEqual(self.base.tablas["usuarios"][0]["nombre"], "Ana_1")
        self.assertEqual(c.post("/perfil", data=datos, headers={"Origin": "http://localhost"}).status_code, 302)
        self.assertEqual(self.base.tablas["usuarios"][0]["nombre"], "Cambiado")

    def test_cabeceras(self):
        c, _ = self.entrar()
        r = c.get("/perfil")
        self.assertEqual(r.headers["Cache-Control"], "no-store")
        self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff")
        self.assertIn("frame-ancestors", r.headers["Content-Security-Policy"])

    # --- Aislamiento entre clínicas ---
    def test_no_se_escribe_en_pacientes_de_otra_clinica(self):
        c, _ = self.entrar()
        antes = repr({k: v for k, v in self.base.tablas.items() if k != "usuarios"})
        envios = [
            ("/odontograma/20", {"json": {"pieza": 11, "estado": "ausente"}}),
            ("/odontograma/20/endodoncia", {"json": {"pieza": 11, "endodoncia": "hecha"}}),
            ("/odontograma/20/recambio", {"json": {"pieza": 55, "salio": True}}),
            ("/odontograma/20/cara", {"json": {"pieza": 11, "cara": "oclusal", "estado": "caries"}}),
            ("/historial/20/foto", {"data": {"pieza": "11", "imagenes": (io.BytesIO(b"x"), "a.png")}}),
            ("/historial/20/nueva", {"data": {"diagnostico": "x"}}),
            ("/historial/1/editar", {"data": {"paciente_id": "20", "diagnostico": "x"}}),
            ("/pacientes/20/pagos", {"data": {"monto": "5"}}),
            ("/pacientes/20/tratamientos", {"data": {"descripcion": "x", "precio": "5"}}),
            ("/laboratorio/pacientes/20/nuevo", {"data": {"descripcion": "x"}}),
            ("/citas/nueva", {"data": {"paciente_id": "20", "fecha_hora": "2027-01-02T10:00"}}),
        ]
        for ruta, cuerpo in envios:
            self.assertEqual(c.post(ruta, headers=MISMO, **cuerpo).status_code, 404, ruta)
        despues = {k: v for k, v in self.base.tablas.items() if k != "usuarios" and v}
        self.assertEqual(repr(despues), antes)

    def test_si_se_escribe_en_los_propios(self):
        c, _ = self.entrar()
        r = c.post("/odontograma/10", json={"pieza": 11, "estado": "ausente"}, headers=MISMO)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(c.post("/pacientes/10/pagos", data={"monto": "5"}, headers=MISMO).status_code, 302)
        self.assertEqual(self.base.tablas["pagos"][0]["clinica_id"], 1)


if __name__ == "__main__":
    unittest.main()
