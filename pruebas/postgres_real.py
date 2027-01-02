"""
Recorre el sistema con un PostgreSQL de verdad. Crea y borra su propia base
(krizdent_pruebas_auto); no toca la base krizdent.

    PGPASSWORD=... python pruebas/postgres_real.py [puerto]
"""

import base64
import html
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from urllib.parse import unquote
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import psycopg                                  # noqa: E402
from PIL import Image                           # noqa: E402

import preparar_base as pb                      # noqa: E402

PUERTO = int(sys.argv.pop()) if sys.argv[-1].isdigit() else 5432
BASE = "krizdent_pruebas_auto"
ADMIN = {"host": "localhost", "port": PUERTO, "user": "postgres", "password": os.environ["PGPASSWORD"]}
CARPETA = tempfile.mkdtemp()
# Un usuario aparte: así no cambia la contraseña del que usa tu instalación.
pb.USUARIO_APP, pb.USUARIO_RESPALDO = "krizdent_auto", "krizdent_auto_copias"
pb.ACCESOS = Path(CARPETA) / "accesos.txt"
MISMO = {"Sec-Fetch-Site": "same-origin"}


def _borrar_base():
    with psycopg.connect(dbname="postgres", autocommit=True, **ADMIN) as con:
        con.execute(f"drop database if exists {BASE} with (force)")
        con.execute(f"drop database if exists {BASE}_copia with (force)")
        for rol in (pb.USUARIO_APP, pb.USUARIO_RESPALDO):
            con.execute(f"drop role if exists {rol}")


def _png(color="white"):
    b = io.BytesIO()
    Image.new("RGB", (40, 20), color).save(b, "PNG")
    return b.getvalue()


def setUpModule():
    global app, sb, claves
    _borrar_base()
    with psycopg.connect(dbname="postgres", autocommit=True, **ADMIN) as con:
        pb.crear_usuario_y_base(con, BASE, "clave-de-prueba")
        pb.crear_usuario_respaldo(con, BASE, "clave-de-copias")
    for _ in range(2):   # repetirlo no debe fallar ni duplicar
        with psycopg.connect(dbname=BASE, **ADMIN) as con:
            pb.crear_tablas(con)
            pb.cargar_precios(con)
            pb.cargar_demo(con)
            pb.cargar_recetas_demo(con)
            pb.cargar_controles_demo(con)
            pb.cargar_fichas_demo(con)
    os.environ.update(DATABASE_URL=f"postgresql://{pb.USUARIO_APP}:clave-de-prueba@localhost:{PUERTO}/{BASE}",
                      SECRET_KEY="x1" * 20, FLASK_DEBUG="1", PROXY_CONFIABLE="0", CARPETA_ARCHIVOS=CARPETA,
                      CARPETA_RESPALDOS=str(Path(CARPETA) / "respaldos"))
    import app as modulo
    from services.base import sb as base
    app, sb = modulo.app, base
    claves = dict(l.split()[:2] for l in pb.ACCESOS.read_text("utf8").splitlines()[2:5])


def tearDownModule():
    if sb._pool:
        sb._pool.close()
    _borrar_base()
    shutil.rmtree(CARPETA)


def raiz(consulta, *p):
    with psycopg.connect(dbname=BASE, **ADMIN) as con:
        cur = con.execute(consulta, p)
        return cur.fetchall() if cur.description else None


class Sistema(unittest.TestCase):
    def entrar(self, usuario):
        c = app.test_client()
        r = c.post("/entrar", data={"usuario": usuario, "clave": claves[usuario]}, headers=MISMO)
        self.assertEqual(r.status_code, 302, r.get_data(True)[:500])
        return c

    def post(self, c, url, esperado=(200, 204, 302), **k):
        r = c.post(url, headers=MISMO, **k)
        self.assertIn(r.status_code, esperado, f"{url}: {r.get_data(True)[:800]}")
        return r

    def test_1_todo_el_recorrido(self):
        c = self.entrar("krizdent")
        pid = raiz("select min(id) from pacientes")[0][0]
        doctor = raiz("select min(id) from profesionales")[0][0]

        self.post(c, "/pacientes/nuevo", data={"nombre": "Ñandú O'Brien %_*", "tipo_documento": "dni",
                                               "documento": "12345678", "tipo_paciente": "adulto"})
        self.assertIn("Ñandú", c.get("/pacientes/?q=O'Brien").get_data(True))
        self.assertIn("Ñandú", c.get("/pacientes/?q=%25_").get_data(True))      # literal «%_»
        self.assertNotIn("Ñandú", c.get("/pacientes/?q=N%25u").get_data(True))

        self.post(c, "/citas/nueva", data={"paciente_id": pid, "fecha_hora": "2030-05-06T19:30",
                                           "profesional_id": doctor, "motivo": "Hora de Lima"})
        cita, utc = raiz("select id, to_char(fecha_hora at time zone 'UTC','DD HH24:MI') "
                         "from citas where motivo='Hora de Lima'")[0]
        self.assertEqual(utc, "07 00:30")
        self.assertIn("2030-05-06T19:30", c.get(f"/citas/{cita}/editar").get_data(True))
        self.assertIn("Hora de Lima", c.get("/citas/?desde=2030-05-06&hasta=2030-05-06").get_data(True))
        self.post(c, f"/citas/{cita}/estado", data={"estado": "completada"})
        self.post(c, f"/citas/{cita}/recordatorio")

        self.post(c, f"/pacientes/{pid}/tratamientos", data={"descripcion": "TX", "precio": "100.50", "pieza": "16"})
        tx = raiz("select id from tratamientos where descripcion='TX'")[0][0]
        self.post(c, f"/tratamientos/{tx}/estado", data={"estado": "completado"})
        self.post(c, f"/pacientes/{pid}/pagos", data={"monto": "30.25", "tratamiento_id": tx, "metodo": "efectivo"})
        pago = raiz("select id from pagos where monto=30.25")[0][0]

        self.post(c, f"/historial/{pid}/nueva", data={
            "diagnostico": "DX", "tratamiento": "T", "imagenes": (io.BytesIO(_png()), "rx.png")})
        hid, url = raiz("select historial_id, url from historial_imagenes")[0]
        self.assertTrue(url.startswith("/archivos/pacientes/"))
        ficha = c.get(f"/pacientes/{pid}").get_data(True)
        self.assertIn(url, ficha)
        self.assertEqual(c.get(url).data, _png())
        self.post(c, f"/historial/{pid}/nueva", data={
            "diagnostico": "FALSA", "imagenes": (io.BytesIO(b"<script>"), "rx.png")})
        self.assertEqual(raiz("select count(*) from historial_imagenes")[0][0], 1)
        self.post(c, f"/historial/{hid}/editar", data={"paciente_id": pid, "diagnostico": "DX2"})

        firma = "data:image/png;base64," + base64.b64encode(_png("black")).decode()
        self.post(c, f"/consentimientos/pacientes/{pid}/nuevo", data={"texto": "Acepto", "firma": firma})
        self.assertEqual(raiz("select count(*) from consentimientos")[0][0], 1)

        for ruta, datos in (("", {"pieza": 11, "estado": "ausente"}), ("/perno", {"pieza": 12, "perno": True}),
                            ("/cara", {"pieza": 13, "cara": "mesial", "estado": "caries"}),
                            ("/cara", {"pieza": 13, "cara": "mesial", "estado": "obturado"}),
                            ("/endodoncia", {"pieza": 13, "endodoncia": "pendiente"}),
                            ("", {"pieza": 14, "estado": "implante"}),
                            ("/ortodoncia", {"tipo": "fijo", "estado": "bueno", "pieza_desde": 16, "pieza_hasta": 26}),
                            ("/version/inicial", {})):
            self.post(c, f"/odontograma/{pid}{ruta}", esperado=(200,), json=datos)
        self.post(c, f"/odontograma/{pid}/endodoncia", esperado=(400,), json={"pieza": 13, "endodoncia": "x"})
        diente = c.get(f"/odontograma/{pid}/pieza/13").get_json()
        self.assertEqual([h["texto"] for h in diente["hallazgos"]], ["Obturado: mesial", "Endodoncia por hacer"])
        self.assertEqual(diente["hallazgos"][1]["precio"], 420)
        self.assertEqual([h["texto"] for h in diente["historia"]],
                         ["Endodoncia por hacer", "Obturado (mesial)", "Caries (mesial)"])
        # El antes y después sale solo de lo marcado, y propone el momento con más por tratar.
        comparar = diente["comparar"]
        self.assertEqual([m["texto"] for m in comparar["momentos"]],
                         ["Sin nada marcado", "Caries: mesial", "Obturado: mesial", "Obturado: mesial. Endodoncia por hacer"])
        self.assertEqual((comparar["antes"], comparar["momentos"][0]["fecha"]), (1, None))
        self.assertEqual(comparar["momentos"][1]["vista"]["caras"], {"mesial": "caries"})
        for color in ("black", "white"):
            self.post(c, f"/historial/{pid}/foto", esperado=(200,), data={
                "pieza": "13", "imagenes": (io.BytesIO(_png(color)), "antes.png")})
        self.post(c, f"/historial/{pid}/foto", esperado=(400,), data={
            "pieza": "14", "imagenes": (io.BytesIO(b"<script>"), "x.png")})
        self.assertEqual(raiz("select count(*) from historial where left(diagnostico, 5) = 'Fotos'")[0][0], 1)
        fotos = c.get(f"/odontograma/{pid}/pieza/13").get_json()["fotos"]
        self.assertEqual([c.get(f["url"]).data for f in fotos], [_png("black"), _png()])
        self.post(c, f"/historial/imagen/{fotos[0]['id']}/pieza", esperado=(200,), data={"pieza": "12"})
        self.assertEqual(len(c.get(f"/odontograma/{pid}/pieza/12").get_json()["fotos"]), 1)
        self.post(c, "/historial/imagen/999999/pieza", esperado=(404,), data={"pieza": "12"})

        # Dentición mixta: se estima por la edad hasta que alguien marca un diente.
        raiz("update pacientes set tipo_paciente='mixta', fecha_nac=current_date - interval '8 years 1 month' "
             "where id=%s returning id" % pid)
        cambio = lambda pieza, salio, esperado=200: self.post(
            c, f"/odontograma/{pid}/recambio", esperado=(esperado,), json={"pieza": pieza, "salio": salio}).get_json()
        filas = cambio(55, True)["filas"]
        self.assertEqual(filas["superior"], [17, 16, 15, 54, 53, 12, 11, 21, 22, 63, 64, 65, 26, 27])
        self.assertEqual(filas["sin_salir"], [17, 27, 37, 47])
        self.assertEqual(cambio(15, False)["filas"]["superior"][2], 55)
        cambio(18, True, 400)
        # Un permanente empieza por el diente de leche que reemplazó.
        for pieza, estado in ((55, "caries"), (55, "obturado")):
            self.post(c, f"/odontograma/{pid}/cara", esperado=(200,),
                      json={"pieza": pieza, "cara": "distal", "estado": estado})
        comparar = lambda p: c.get(f"/odontograma/{pid}/pieza/{p}").get_json()["comparar"]
        self.assertEqual([m["texto"] for m in comparar(55)["momentos"]],
                         ["Sin nada marcado", "Caries: distal", "Obturado: distal"])
        cambio(55, True)
        recambio = comparar(15)
        self.assertEqual([(m["pieza"], m["texto"]) for m in recambio["momentos"]],
                         [(55, "Diente de leche"), (55, "Caries: distal"), (55, "Obturado: distal"),
                          (15, "Diente permanente")])
        self.assertEqual(recambio["antes"], 1)
        self.assertIsNotNone(recambio["momentos"][3]["fecha"])
        cambio(15, False)
        self.assertIn("estado", c.get(f"/pacientes/{pid}").get_data(as_text=True))
        self.assertEqual(c.get(f"/pacientes/{pid}/historial/pdf").status_code, 200)
        raiz("update pacientes set tipo_paciente='adulto' where id=%s returning id" % pid)
        cambio(55, True, 400)
        self.post(c, f"/pacientes/{pid}/mordida", esperado=(200,), json={"mordida": "clase_i"})
        self.post(c, f"/recetas/nueva/{pid}", data={"contenido": "Ibuprofeno", "odontologo_nombre": "Dra."})
        self.post(c, f"/periodontograma/pacientes/{pid}/nuevo", data={"notas": "n"})
        peri = raiz("select id from periodontogramas")[0][0]
        self.post(c, f"/periodontograma/{peri}", data={"notas": "editado"})
        self.assertEqual(raiz("select notas from periodontogramas")[0][0], "editado")
        # El examen llega en un solo campo: se guarda lo posible y se descarta lo demás.
        medida = lambda **k: json.dumps({"16": {"vestibular": {
            "sondaje": [7, 4, 99], "margen": [2, None, "x"], "sangrado": [True, False, "si"]}},
            "46": {"ausencia": True}, "99": {"ausencia": True}, "15": {}, **k})
        self.post(c, f"/periodontograma/{peri}", data={"datos": medida()})
        datos, sangrado, nic = raiz("select datos, indice_sangrado, media_nic from periodontogramas")[0]
        self.assertEqual(sorted(datos), ["16", "46", "_filas"])
        self.assertEqual(datos["16"]["vestibular"]["sondaje"], [7, 4, None])
        self.assertEqual((float(sangrado), float(nic)), (round(100 / 186, 2), 6.5))
        self.post(c, f"/periodontograma/{peri}", data={"notas": "solo notas"})      # no borra las medidas
        self.assertEqual(raiz("select datos from periodontogramas")[0][0], datos)
        self.post(c, f"/periodontograma/{peri}", esperado=(400,), data={"datos": "{mal"})
        self.assertIn("2 en el diente 16", c.get(f"/pacientes/{pid}").get_data(True))
        # Si el niño cambia de dientes, el examen conserva los de ese día. Uno nuevo usa los de hoy.
        raiz("update pacientes set tipo_paciente='mixta' where id=%s returning id" % pid)
        self.assertIn('"superior": [18, 17,', html.unescape(c.get(f"/periodontograma/{peri}").get_data(True)))
        nuevo = html.unescape(c.get(f"/periodontograma/pacientes/{pid}/nuevo").get_data(True))
        self.assertIn('"superior": [17, 16, 55,', nuevo)
        self.assertIn('"bolsas_profundas": 1', nuevo)
        self.post(c, f"/periodontograma/pacientes/{pid}/nuevo", data={"datos": medida()})
        self.assertEqual(c.get(f"/pacientes/{pid}/historial/pdf").status_code, 200)
        raiz("delete from periodontogramas where id <> %s", peri)
        raiz("update pacientes set tipo_paciente='adulto' where id=%s returning id" % pid)
        self.post(c, f"/laboratorio/pacientes/{pid}/nuevo", data={"descripcion": "Corona"})
        lab = raiz("select id from trabajos_laboratorio")[0][0]
        self.post(c, f"/laboratorio/{lab}/estado", data={"estado": "listo"})
        prod, antes = raiz("select id, stock_actual from productos_almacen order by id desc limit 1")[0]
        self.post(c, f"/almacen/{prod}/entrada", data={"cantidad": "2.5", "costo_unitario": "4"})
        self.post(c, f"/almacen/{prod}/salida", data={"cantidad": "1"})
        self.assertEqual(float(raiz("select stock_actual from productos_almacen where id=%s", prod)[0][0]),
                         float(antes) + 1.5)
        self.post(c, "/profesionales/nuevo", data={"nombre": "Dra. Tres"})
        self.post(c, f"/profesionales/{doctor}/estado", data={"activo": "1"})
        self.post(c, "/equipo/reportes", data={"asunto": "A", "mensaje": "Falla de prueba", "tipo": "problema"})

        # Todas las páginas GET abren, con sus PDF.
        ids = {"paciente_id": pid, "pieza": 13, "cita_id": cita, "producto_id": prod, "periodontograma_id": peri,
               "pago_id": pago, "receta_id": raiz("select id from recetas")[0][0], "tipo": "inicial"}
        vistas = 0
        for regla in app.url_map.iter_rules():
            if "GET" not in regla.methods or regla.endpoint.split(".")[0] in ("static", "admin", "archivos") \
                    or regla.endpoint in ("auth.salir", "auth.entrar", "publico.inicio"):
                continue
            with app.test_request_context():
                destino = app.url_for(regla.endpoint, **{a: ids[a] for a in regla.arguments})
            r = c.get(destino)
            self.assertEqual(r.status_code, 200, f"{destino}: {r.data[:600]}")
            if destino.endswith(("/pdf", "/recibo")):
                self.assertTrue(r.data.startswith(b"%PDF"))
            vistas += 1
        print("páginas abiertas:", vistas)

        for ruta in (f"/tratamientos/{tx}/eliminar", f"/laboratorio/{lab}/eliminar",
                     f"/citas/{cita}/eliminar", f"/periodontograma/{peri}/eliminar",
                     f"/odontograma/{pid}/reiniciar", f"/almacen/{prod}/baja"):
            self.post(c, ruta, data={"paciente_id": pid})
        self.assertEqual(raiz("select count(*) from citas where id=%s", cita)[0][0], 0)

        # Permisos sobre el archivo: sin sesión, administrador, y otra clínica.
        self.assertEqual(app.test_client().get(url).status_code, 302)
        admin = self.entrar("Admin")
        self.assertEqual(admin.get(url).status_code, 404)
        self.assertEqual(c.get("/archivos/../app.py").status_code, 404)
        for p in ("/admin/clinicas", "/admin/reportes", "/admin/clinicas/1"):
            self.assertEqual(admin.get(p).status_code, 200, p)
        self.otra_clinica(admin, url, pid)
        asistente = self.entrar("asistente")
        self.assertEqual(asistente.get("/pacientes/").status_code, 200)
        self.assertNotEqual(asistente.get("/almacen/").status_code, 200)

        # Al borrar la entrada desaparece el archivo.
        self.post(c, f"/historial/{hid}/eliminar", data={"paciente_id": pid})
        self.assertEqual(c.get(url).status_code, 404)

    def otra_clinica(self, admin, url, pid):
        self.post(admin, "/admin/clinicas/nueva", data={
            "nombre": "Otra", "modulos": ["pacientes", "agenda"]})
        raiz("insert into usuarios (clinica_id, usuario, nombre, rol, modulos, password_hash) "
             "select c.id, 'ajeno', 'Ajeno', 'dueno', u.modulos, u.password_hash from clinicas c, usuarios u "
             "where c.slug <> 'krizdent' and u.usuario = 'krizdent' limit 1")
        raiz("update clinicas set modulos = (select modulos from clinicas where slug='krizdent')")
        claves["ajeno"] = claves["krizdent"]
        ajeno = self.entrar("ajeno")
        self.assertEqual(ajeno.get(url).status_code, 404)
        self.assertEqual(ajeno.get(f"/pacientes/{pid}").status_code, 404)
        self.assertNotIn("Ñandú", ajeno.get("/pacientes/").get_data(True))

    def test_c_reinicio_y_marcas_sin_registro(self):
        c = self.entrar("krizdent")
        pid = raiz("insert into pacientes (clinica_id, nombre) select min(id), 'Reinicio' from clinicas returning id")[0][0]
        momentos = lambda p: c.get(f"/odontograma/{pid}/pieza/{p}").get_json()["comparar"]
        self.assertEqual(len(momentos(36)["momentos"]), 1)
        for cara in ("mesial", "distal"):
            self.post(c, f"/odontograma/{pid}/cara", json={"pieza": 36, "cara": cara, "estado": "caries"})
        self.post(c, f"/odontograma/{pid}/reiniciar")
        m = momentos(36)
        self.assertEqual([x["texto"] for x in m["momentos"]],
                         ["Sin nada marcado", "Caries: mesial", "Caries: mesial, distal", "Sin nada marcado"])
        self.assertEqual(m["antes"], 2)
        # Lo que se marcó cuando aún no había registro cuenta como el punto de partida.
        self.post(c, f"/odontograma/{pid}", json={"pieza": 46, "estado": "corona_mala"})
        raiz("delete from bitacora where paciente_id=%s and tabla='odontograma'", pid)
        self.post(c, f"/odontograma/{pid}", json={"pieza": 46, "estado": "corona_buena"})
        self.assertEqual([x["vista"]["estado"] for x in momentos(46)["momentos"]], ["corona_mala", "corona_buena"])

    def test_d_ficha_medica(self):
        c = self.entrar("krizdent")
        pid = raiz("insert into pacientes (clinica_id, nombre, fecha_nac) select min(id), 'Ficha Nueva', '1980-01-01' "
                   "from clinicas returning id")[0][0]
        ver = lambda ruta="": html.unescape(c.get(f"/pacientes/{pid}{ruta}").get_data(True))
        fm = f"/pacientes/{pid}/ficha-medica"
        self.assertIn("Falta llenar la ficha médica", ver())
        self.post(c, fm + "/sigue-igual", (404,))
        # «Sí» a las alergias sin decir a qué no se guarda.
        self.post(c, fm, data={"tiene_alergias": "si", "alergias": " "})
        self.assertEqual(raiz("select count(*) from fichas_medicas where paciente_id=%s", pid)[0][0], 0)
        self.post(c, fm, data={"tiene_alergias": "si", "alergias": "Penicilina <b>", "anticoagulante": "si",
                               "anticoagulante_detalle": "warfarina", "diabetes": "no", "diabetes_detalle": "no va",
                               "rinon": "quizás", "toma_medicinas": "si", "medicinas": "Warfarina 5 mg\r\nOtra",
                               "inventada": "si"})
        datos = raiz("select datos from fichas_medicas where paciente_id=%s", pid)[0][0]
        self.assertEqual(datos["respuestas"], {"anticoagulante": "si", "diabetes": "no"})
        self.assertEqual(datos["detalles"], {"anticoagulante": "warfarina"})
        ficha = c.get(f"/pacientes/{pid}").get_data(True)
        self.assertIn("Alergia: Penicilina &lt;b&gt;", ficha)
        self.assertIn("Toma medicinas para la sangre (warfarina)", ficha)
        self.assertIn("Warfarina 5 mg, Otra", ficha)
        # La receta conoce la alergia y el riesgo de sangrado.
        receta = html.unescape(c.get(f"/recetas/nueva/{pid}").get_data(True))
        self.assertIn("amoxicilina", receta)
        self.assertIn("ketorolaco", receta)
        # Presión: se rechaza lo imposible y se avisa lo alto.
        for s, d in (("80", "120"), ("abc", "80"), ("999", "80"), ("٣٠٠", "80")):
            self.post(c, fm + "/presion", data={"sistolica": s, "diastolica": d})
        self.assertEqual(raiz("select count(*) from presiones where paciente_id=%s", pid)[0][0], 0)
        self.post(c, fm + "/presion", data={"sistolica": "185", "diastolica": "95"})
        self.assertIn("Presión muy alta: 185/95", ver())
        raiz("update presiones set creado_en = now() - interval '200 days' where paciente_id=%s returning id", pid)
        self.assertNotIn("Presión muy alta", ver())
        # La agenda avisa solo a quien puede ver fichas.
        raiz("insert into citas (clinica_id, paciente_id, fecha_hora) select min(id), %s, '2031-02-03 10:00-05' from clinicas returning id", pid)
        for url in ("/citas/agenda?fecha=2031-02-03", "/citas/?desde=2031-02-03&hasta=2031-02-03"):
            self.assertIn("Alergia: Penicilina", c.get(url).get_data(True))
        modulos = raiz("select modulos from usuarios where usuario='asistente'")[0][0]
        raiz("update usuarios set modulos = %s where usuario='asistente' returning id", json.dumps(["panel", "agenda"]))
        try:
            asistente = self.entrar("asistente")
            self.assertNotIn("Alergia", asistente.get("/citas/agenda?fecha=2031-02-03").get_data(True))
            self.assertNotEqual(asistente.get(fm).status_code, 200)
        finally:
            raiz("update usuarios set modulos = %s where usuario='asistente' returning id", json.dumps(modulos))
        # Una ficha de hace un año pide confirmar; completa y confirmada, queda al día.
        from services.preguntas_medicas import PREGUNTAS
        self.post(c, fm, data={**dict.fromkeys(PREGUNTAS, "no"), "tiene_alergias": "no", "toma_medicinas": "no", "tiene_otras": "no"})
        self.assertIn("Sin avisos médicos", ver())
        self.assertIsNone(raiz("select alergias from pacientes where id=%s", pid)[0][0])
        raiz("update fichas_medicas set actualizado_en = now() - interval '1 year' where paciente_id=%s returning id", pid)
        self.assertIn("Todo sigue igual", ver())
        self.post(c, fm + "/sigue-igual")
        self.assertNotIn("Todo sigue igual", ver())
        # A un niño no se le pregunta por embarazo, y su presión no se compara con la de un adulto.
        raiz("update pacientes set tipo_paciente='nino', fecha_nac=current_date - 2500 where id=%s returning id", pid)
        self.assertNotIn("embarazada", ver("/ficha-medica"))
        self.post(c, fm + "/presion", data={"sistolica": "85", "diastolica": "55"})
        self.assertNotIn("Presión baja", ver())

    def test_e_campana_de_citas(self):
        c = self.entrar("krizdent")
        raiz("update citas set estado='completada' where estado in ('pendiente','confirmada') returning id")
        pid = raiz("insert into pacientes (clinica_id, nombre, telefono) select min(id), 'Campana Uno', '987654321' "
                   "from clinicas returning id")[0][0]
        crear = lambda dias, hora="16:00": raiz(
            "insert into citas (clinica_id, paciente_id, fecha_hora, motivo) select min(id), %s, "
            "((now() at time zone 'America/Lima')::date + %s + %s::time) at time zone 'America/Lima', 'Secreto' "
            "from clinicas returning id", pid, dias, hora)[0][0]
        en_dos, manana, lejos, ayer = crear(2), crear(1, "09:05"), crear(3), crear(-1)
        def campana():
            p = c.get("/pacientes/").get_data(True)
            return p, int(re.search(r'id="kd-campana-n"[^>]*>(\d+)<', p)[1])
        pagina, n = campana()
        self.assertEqual(n, 2)
        for cita, sale in ((en_dos, 1), (manana, 1), (lejos, 0), (ayer, 0)):
            self.assertEqual(f'data-aviso="/citas/{cita}/recordatorio"' in pagina, bool(sale))
        texto = unquote(html.unescape(pagina))
        self.assertIn("phone=51987654321&text=Hola, Campana 👋", texto)
        self.assertIn("⏰ 4:00 p. m.", texto)
        self.assertIn("⏰ 9:05 a. m.", texto)
        self.assertNotIn("Secreto", texto)
        # El aviso de 2 días no oculta el de 1 día, y cambiar la hora los borra.
        self.post(c, f"/citas/{en_dos}/recordatorio")
        self.assertEqual(campana()[1], 1)
        raiz("update citas set fecha_hora = fecha_hora - interval '1 day' where id=%s returning id", en_dos)
        self.assertEqual(campana()[1], 2)
        self.post(c, f"/seguimiento/contacto/{pid}/cita?cita={en_dos}")
        self.assertEqual(campana()[1], 1)
        dia = raiz("select to_char(fecha_hora at time zone 'America/Lima', 'YYYY-MM-DD') from citas where id=%s", en_dos)[0][0]
        self.post(c, f"/citas/{en_dos}/editar", data={"paciente_id": pid, "fecha_hora": f"{dia}T18:30", "duracion_min": 30,
                                                      "estado": "pendiente"})
        self.assertEqual(raiz("select aviso_2d, aviso_1d from citas where id=%s", en_dos)[0], (None, None))
        # Sin celular lo pide; con uno malo no anota nada; quien no quiere mensajes no cuenta.
        raiz("update pacientes set telefono=null where id=%s returning id", pid)
        self.post(c, f"/citas/{manana}/avisar", (400,), data={"telefono": "12"})
        self.assertIsNone(raiz("select aviso_1d from citas where id=%s", manana)[0][0])
        self.assertIn("phone=51912345678", self.post(c, f"/citas/{manana}/avisar", data={"telefono": "912 345 678"}).get_json()["enlace"])
        self.assertIsNotNone(raiz("select aviso_1d from citas where id=%s", manana)[0][0])
        self.assertEqual(campana()[1], 1)
        raiz("update pacientes set no_contactar=true where id=%s returning id", pid)
        self.assertEqual(campana()[1], 0)
        self.post(c, "/citas/999999/recordatorio", (404,))

    def test_4_caja_y_pagos(self):
        from services.fechas import hoy
        c, dia = self.entrar("krizdent"), hoy().isoformat()
        pid = raiz("select min(id) from pacientes")[0][0]
        efectivo = lambda: raiz("select coalesce(sum(monto),0) from pagos where fecha=%s and metodo='efectivo' "
                                "and not anulado", dia)[0][0]
        for malo in ("nan", "inf", "-5", "0", "abc", "1e99"):
            self.post(c, f"/pacientes/{pid}/pagos", data={"monto": malo})
        self.assertEqual(raiz("select count(*) from pagos where monto='NaN'")[0][0], 0)
        self.post(c, f"/pacientes/{pid}/pagos", data={"monto": "40,50", "metodo": "efectivo"})
        uno = raiz("select max(id) from pagos")[0][0]
        self.post(c, f"/pagos/{uno}/anular", data={"motivo": ""})
        self.assertFalse(raiz("select anulado from pagos where id=%s", uno)[0][0])
        self.post(c, f"/pagos/{uno}/anular", data={"motivo": "Se cobró dos veces"})
        self.assertTrue(raiz("select anulado from pagos where id=%s", uno)[0][0])
        self.assertTrue(c.get(f"/pagos/{uno}/recibo").data.startswith(b"%PDF"))
        numeros = [n for (n,) in raiz("select numero from pagos where clinica_id=1 order by id")]
        self.assertEqual(numeros, list(range(1, len(numeros) + 1)))

        self.post(c, "/caja/abrir", data={"monto_inicial": "100"})
        self.post(c, "/caja/gastos", data={"concepto": "Guantes", "monto": "15", "metodo": "efectivo"})
        esperado = 100 + efectivo() - 15
        self.assertIn(f"{esperado:.2f}", c.get("/caja/").get_data(True))
        self.post(c, "/caja/cerrar", data={"contado": str(esperado - 2)})
        self.assertEqual(raiz("select cerrada, esperado, contado from cajas")[0], (True, esperado, esperado - 2))
        antes = raiz("select count(*) from pagos")[0][0]
        self.post(c, f"/pacientes/{pid}/pagos", data={"monto": "10"})
        self.assertEqual(raiz("select count(*) from pagos")[0][0], antes)
        self.assertEqual(self.entrar("asistente").post("/caja/reabrir", headers=MISMO).status_code, 403)
        self.post(c, "/caja/reabrir")
        with self.assertRaises(psycopg.errors.InsufficientPrivilege):
            sb.para_clinica(1).table("pagos").delete().eq("id", uno).execute()

    def test_5_seguimiento(self):
        c = self.entrar("krizdent")
        pid = raiz("select id from pacientes where documento='00000002'")[0][0]
        pagina = c.get("/seguimiento/").get_data(True)
        self.assertIn("Revisión de profilaxis", pagina)
        self.assertIn("https://web.whatsapp.com/send?phone=51900000001&amp;text=Hola%20Mateo", pagina)
        self.post(c, f"/seguimiento/contacto/{pid}/control")
        self.assertIn("Se le escribió", c.get("/seguimiento/").get_data(True))
        self.post(c, f"/pacientes/{pid}/editar", data={
            "nombre": "Mateo Ejemplo Salas", "tipo_documento": "dni", "documento": "00000002",
            "telefono": "900000001", "no_contactar": "1"})
        self.assertNotIn("phone=51900000001", c.get("/seguimiento/").get_data(True))
        self.post(c, f"/seguimiento/controles/{pid}", data={"fecha": "2001-01-01", "motivo": "Pasado"})
        self.post(c, f"/seguimiento/controles/{pid}", data={"fecha": "2040-01-01", "motivo": "Lejano"})
        self.assertEqual(raiz("select motivo from controles where paciente_id=%s and not hecho and fecha > "
                              "'2030-01-01'", pid), [("Lejano",)])
        control = raiz("select id from controles where motivo='Lejano'")[0][0]
        self.post(c, f"/seguimiento/controles/{control}/hecho")

    def test_8_agenda(self):
        c = self.entrar("krizdent")
        uno, otro = [f[0] for f in raiz("select id from pacientes order by id limit 2")]
        ana, luis = [raiz("insert into profesionales (nombre, clinica_id) select %s, clinica_id from pacientes "
                          "where id=%s returning id", n, uno)[0][0] for n in ("Ana", "Luis")]
        cita = lambda p, hora, **k: {"paciente_id": p, "fecha_hora": f"2031-03-04T{hora}", "duracion_min": "60",
                                     "profesional_id": ana, "motivo": "AG", **k}
        total = lambda: raiz("select count(*) from citas where motivo='AG'")[0][0]
        nueva = "/citas/nueva"
        self.post(c, nueva, data=cita(uno, "10:00"))
        self.assertIn("se cruza", self.post(c, nueva, (409,), data=cita(otro, "10:30")).get_data(True))
        self.post(c, nueva, (409,), data=cita(otro, "09:30", profesional_id=""))
        self.post(c, nueva, (409,), data=cita(uno, "10:30", profesional_id=luis))    # el mismo paciente
        self.assertEqual(total(), 1)
        self.post(c, nueva, (302,), data=cita(otro, "11:00"))                       # pegada, no cruza
        self.post(c, nueva, (302,), data=cita(otro, "10:00", profesional_id=luis, duracion_min="30"))
        self.post(c, nueva, (302,), data=cita(otro, "10:30", aunque_cruce="1"))
        self.assertEqual(total(), 4)
        for malo in ({"duracion_min": "99999"}, {"estado": "x"}, {"fecha_hora": "ayer"}, {"paciente_id": "abc"}):
            self.post(c, nueva, (400,), data={**cita(otro, "15:00"), **malo})
        primera = raiz("select min(id) from citas where motivo='AG'")[0][0]
        for estado in ("confirmada", "en_atencion", "no_asistio"):
            self.post(c, f"/citas/{primera}/estado", data={"estado": estado})
            self.assertEqual(raiz("select estado from citas where id=%s", primera)[0][0], estado)
        self.post(c, f"/citas/{primera}/editar", (302,), data=cita(uno, "10:00", estado="no_asistio"))
        for url in ("/citas/agenda?fecha=2031-03-04", "/citas/agenda?vista=dia&fecha=2031-03-04",
                    "/citas/calendario?mes=2031-03", "/citas/?desde=2031-03-04&hasta=2031-03-04"):
            self.assertIn("No asistió" if "calendario" not in url else "10:00", c.get(url).get_data(True))
        for url in ("/citas/agenda?fecha=zz&profesional_id=x", "/citas/?desde=x&profesional_id=x",
                    "/citas/calendario?mes=2031-99", "/citas/calendario?mes=0-1"):
            self.assertEqual(c.get(url).status_code, 200, url)
        r = c.post(f"/citas/{primera}/estado", data={"estado": "pendiente"},
                   headers={"Referer": "https://malo.example/x"})
        self.assertNotIn("malo", r.headers.get("Location", ""))

    def test_9_precios_y_presupuesto(self):
        c = self.entrar("krizdent")
        pid, telefono = raiz("select id, telefono from pacientes where documento='00000006'")[0]
        raiz_linea = lambda d: raiz("select id, precio_lista, costo from tratamientos where descripcion=%s", d)
        self.assertEqual(raiz("select count(*) from precios where sugerido")[0][0], 25)
        self.assertIn("Curación con resina", c.get(f"/pacientes/{pid}").get_data(True))

        # Cambiar el catálogo no cambia lo ya presupuestado, y solo lo hace el titular.
        linea = f"/pacientes/{pid}/tratamientos"
        self.post(c, linea, data={"descripcion": "Resina <b>&", "precio": "180", "rebaja": "10", "rebaja_tipo": "porcentaje"})
        tid, precio, costo = raiz_linea("Resina <b>&")[0]
        self.assertEqual((float(precio), float(costo)), (180, 162))
        resina = raiz("select id from precios where nombre='Curación con resina'")[0][0]
        nuevo = {"nombre": "Curación con resina", "precio": "200", "categoria": "restauracion"}
        self.post(self.entrar("asistente"), f"/precios/{resina}/editar", (403,), data=nuevo)
        raiz("update precios set actualizado_en='2020-01-01 03:00+00' returning id")
        pagina = c.get("/precios/").get_data(True)
        self.assertIn("Actualizado el 31 dic 2019", pagina)          # hora de Lima
        self.assertNotIn("Tacna", pagina)
        self.post(c, f"/precios/{resina}/estado", data={"activo": "1"})
        self.assertEqual(raiz("select count(*) from precios where actualizado_en > '2021-01-01'")[0][0], 0)
        self.post(c, f"/precios/{resina}/editar", data=nuevo)
        self.assertEqual(raiz("select id from precios where actualizado_en > '2021-01-01'"), [(resina,)])
        self.assertEqual(raiz("select precio, sugerido from precios where id=%s", resina), [(200, False)])
        self.assertEqual(raiz_linea("Resina <b>&")[0][2], 162)
        self.post(c, f"/precios/{resina}/editar", data={**nuevo, "precio": "nan"})
        self.post(c, "/precios/sugeridos")
        self.assertEqual(raiz("select count(*) from precios")[0][0], 25)

        # Rebaja en soles, rebajas imposibles y datos que no sirven.
        self.post(c, f"/tratamientos/{tid}/editar", data={"descripcion": "Resina <b>&", "precio": "180", "rebaja": "30"})
        self.assertEqual(raiz_linea("Resina <b>&")[0][2], 150)
        for malo in ({"rebaja": "181"}, {"rebaja": "101", "rebaja_tipo": "porcentaje"}, {"rebaja": "-5"},
                     {"rebaja": "nan"}, {"precio": "inf"}, {"pieza": "999"}):
            self.post(c, linea, data={"descripcion": "MALO", "precio": "180", **malo})
        self.assertEqual(raiz_linea("MALO"), [])

        pdf = c.get(f"/pacientes/{pid}/presupuesto.pdf?descargar=1")
        self.assertTrue(pdf.data.startswith(b"%PDF") and "attachment" in pdf.headers["Content-Disposition"])

        # WhatsApp: usa el celular de la ficha; si falta, lo pide y lo guarda.
        wa = f"/pacientes/{pid}/presupuesto/whatsapp"
        direccion = self.post(c, wa).get_json()["enlace"]
        self.assertIn("%F0%9F%A6%B7", direccion)                      # el diente, en UTF-8
        texto = unquote(direccion)
        self.assertNotIn("Tacna", texto)
        self.assertTrue(texto.startswith(f"https://web.whatsapp.com/send?phone=51{telefono}&text=Hola, Diego 👋"), texto)
        self.assertIn("✅ Resina <b>&: S/ 150\n", texto)
        self.assertRegex(texto, r"Fecha: \d\d/\d\d/\d{4}\n")
        for interno in ("180", "ebaja", "ugerido", "Pagado"):
            self.assertNotIn(interno, texto)
        raiz("update pacientes set telefono=null where id=%s returning id", pid)
        self.post(c, wa, (400,))
        self.post(c, wa, (400,), data={"telefono": "123"})
        self.assertIn("phone=51987654321", self.post(c, wa, data={"telefono": "987 654 321"}).get_json()["enlace"])
        self.assertEqual(raiz("select telefono from pacientes where id=%s", pid)[0][0], "987 654 321")
        raiz("update pacientes set no_contactar=true where id=%s returning id", pid)
        self.post(c, wa, (409,))

    def test_a_recibo_por_whatsapp(self):
        c = self.entrar("krizdent")
        pid = raiz("select id from pacientes where documento='00000005'")[0][0]
        tid = raiz("select id from tratamientos where paciente_id=%s order by id limit 1", pid)[0][0]
        raiz("update tratamientos set precio_lista=1000 where id=%s returning id", tid)      # costo 900
        raiz("insert into pagos (paciente_id, tratamiento_id, monto, metodo, fecha, clinica_id) select id, %s, 250.5, "
             "'yape_plin', '2026-12-30', clinica_id from pacientes where id=%s returning id", tid, pid)
        pago, numero = raiz("select id, numero from pagos where monto=250.5")[0]
        saldo = raiz("select (select sum(costo) from tratamientos where paciente_id=%s and estado<>'cancelado') - "
                     "(select sum(monto) from pagos where paciente_id=%s and not anulado)", pid, pid)[0][0]
        texto = unquote(self.post(c, f"/pagos/{pago}/whatsapp").get_json()["enlace"])
        for parte in ("Hola, Carmen 👋", f"N.º {numero:06d}", "✅ Prótesis parcial", "S/ 250.50", "Yape / Plin",
                      "30/12/2026", f"Saldo pendiente: S/ {saldo:,.2f}".removesuffix(".00")):
            self.assertIn(parte, texto)
        self.assertNotIn("1,000", texto)
        self.assertNotIn("ebaja", texto)
        self.assertIn("Recibimos tu pago", c.get(f"/pacientes/{pid}").get_data(True))
        self.assertTrue(c.get(f"/pagos/{pago}/recibo").data.startswith(b"%PDF"))
        self.post(c, f"/pagos/{pago}/anular", data={"motivo": "prueba"})
        self.post(c, f"/pagos/{pago}/whatsapp", (409,))
        self.assertTrue(c.get(f"/pagos/{pago}/recibo").data.startswith(b"%PDF"))
        self.post(c, "/pagos/999999/whatsapp", (404,))

    def test_b_intentos_de_ataque(self):
        c, asistente = self.entrar("krizdent"), self.entrar("asistente")
        pid = raiz("select id from pacientes where documento='00000002'")[0][0]

        # Lo escrito en la ficha no se interpreta al hacer el PDF.
        malo = '<img src="file:///etc/passwd"/> dolor < 3 días & <b>fiebre'
        self.post(c, f"/historial/{pid}/nueva", data={"fecha": "2026-01-02", "diagnostico": malo,
                                                     "tratamiento": malo, "notas": malo})
        hid = raiz("select max(id) from historial where paciente_id=%s", pid)[0][0]
        self.assertEqual(raiz("select notas from historial where id=%s", hid)[0][0], malo)
        raiz("update pacientes set alergias=%s, direccion=%s where id=%s", malo, malo, pid)
        r = c.get(f"/pacientes/{pid}/historial/pdf")
        self.assertTrue(r.status_code == 200 and r.data.startswith(b"%PDF"))
        self.assertNotIn(malo, c.get(f"/pacientes/{pid}").get_data(True))     # la página también lo escapa

        # Las fotos pierden el lugar donde se tomaron, y conservan el giro.
        exif = Image.Exif()
        exif[0x0112], exif[0x010F] = 6, "CelularDePrueba"
        exif.get_ifd(0x8825)[2] = (12.0, 3.0, 30.0)
        foto = io.BytesIO()
        Image.new("RGB", (40, 20), "red").save(foto, "JPEG", exif=exif)
        self.assertIn(b"CelularDePrueba", foto.getvalue())
        foto.seek(0)
        self.post(asistente, f"/historial/{pid}/foto", data={"pieza": "13", "imagenes": (foto, "boca.jpg")},
                  content_type="multipart/form-data")
        imagen, url = raiz("select id, url from historial_imagenes order by id desc limit 1")[0]
        guardada = c.get(url if url.startswith("/") else f"/archivos/{url}").data
        self.assertNotIn(b"CelularDePrueba", guardada)
        limpio = Image.open(io.BytesIO(guardada)).getexif()
        self.assertEqual((limpio.get(0x0112), dict(limpio.get_ifd(0x8825))), (6, {}))

        # Una imagen diminuta en peso y gigantesca al abrirse se rechaza.
        bomba = io.BytesIO()
        Image.new("1", (9000, 9000)).save(bomba, "PNG")
        bomba.seek(0)
        r = asistente.post(f"/historial/{pid}/foto", data={"pieza": "13", "imagenes": (bomba, "b.png")},
                           content_type="multipart/form-data", headers=MISMO)
        self.assertEqual(r.status_code, 400)

        # Solo el titular borra historia clínica.
        for ruta in (f"/historial/{hid}/eliminar", f"/historial/imagen/{imagen}/eliminar",
                     f"/odontograma/{pid}/reiniciar", "/periodontograma/1/eliminar", "/consentimientos/1/eliminar"):
            self.assertEqual(asistente.post(ruta, data={"paciente_id": pid}, headers=MISMO).status_code, 403, ruta)
        self.assertEqual(raiz("select count(*) from historial where id=%s", hid)[0][0], 1)

        # Sin Presupuestos ni Recetas no se ve dinero ni recetas en ninguna parte.
        raiz("insert into tratamientos (clinica_id, paciente_id, descripcion, costo, pieza) "
             "select clinica_id, id, 'TratamientoSecreto', 987.65, 13 from pacientes where id=%s", pid)
        raiz("update usuarios set modulos='[\"panel\",\"pacientes\",\"seguimiento\"]' where usuario='asistente'")
        rutas = (f"/pacientes/{pid}", f"/odontograma/{pid}/pieza/13", "/seguimiento/", "/panel")
        self.assertIn("987.65", c.get(rutas[0]).get_data(True) + c.get(rutas[1]).get_data(True))
        for ruta in rutas:
            r = asistente.get(ruta)
            self.assertEqual(r.status_code, 200, ruta)
            for palabra in ("TratamientoSecreto", "987.65", "tab-presupuesto", "tab-recetas", "Saldo pendiente",
                            "Debe S/", "stock bajo"):
                self.assertNotIn(palabra, r.get_data(True), ruta)
        for ruta in (f"/pacientes/{pid}/presupuesto/pdf", "/precios/", "/recetas/", "/caja/", "/equipo/"):
            self.assertNotEqual(asistente.get(ruta).status_code, 200, ruta)
        raiz("update usuarios set modulos='[\"pacientes\",\"agenda\",\"presupuestos\"]' where usuario='asistente'")

    def test_6_registro_de_cambios(self):
        c = self.entrar("krizdent")
        pid = raiz("select id from pacientes where documento='00000003'")[0][0]
        self.post(c, f"/pacientes/{pid}/editar", data={
            "nombre": "Valeria Cambiada", "tipo_documento": "dni", "documento": "00000003", "telefono": "900000002"})
        quien, accion, antes, despues = raiz(
            "select usuario_nombre, accion, antes, despues from bitacora where tabla='pacientes' order by id desc limit 1")[0]
        self.assertEqual((quien, accion), ("Titular de prueba", "cambió"))
        self.assertEqual((antes["nombre"], despues["nombre"]), ("Valeria Ficticia Torres", "Valeria Cambiada"))
        self.assertNotIn("documento", despues)
        self.assertEqual(raiz("select count(*) from bitacora where antes::text || despues::text ~ 'scrypt|pbkdf2'")[0][0], 0)
        self.assertTrue(raiz("select 1 from bitacora where accion='ingresó' and usuario_nombre='Titular de prueba'"))
        self.assertIn("Valeria Cambiada", c.get("/actividad/").get_data(True))
        self.assertEqual(self.entrar("asistente").get("/actividad/").status_code, 403)
        for cambio in (lambda t: t.delete().neq("id", 0), lambda t: t.update({"usuario_nombre": "X"}).neq("id", 0),
                       lambda t: t.insert({"clinica_id": 1, "accion": "creó", "tabla": "x"})):
            with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                cambio(sb.para_clinica(1).table("bitacora")).execute()

    def test_7_copia_y_restauracion(self):
        import respaldar
        from services.respaldos import hacer_copia, ultima_copia
        datos = {"host": "localhost", "port": PUERTO, "user": pb.USUARIO_RESPALDO,
                 "password": "clave-de-copias", "dbname": BASE}
        copia = hacer_copia(datos, Path(CARPETA) / "pacientes")
        self.assertIsNotNone(ultima_copia())
        respaldar.RESTAURADA = f"{BASE}_copia"
        respaldar.probar(copia, datos)
        with psycopg.connect(dbname=f"{BASE}_copia", **ADMIN) as con:
            for t in ("pacientes", "pagos", "recetas", "bitacora", "usuarios"):
                self.assertEqual(con.execute(f"select count(*) from {t}").fetchone()[0],
                                 raiz(f"select count(*) from {t}")[0][0], t)
        with psycopg.connect(dbname=BASE, host="localhost", port=PUERTO, user=pb.USUARIO_RESPALDO,
                             password="clave-de-copias") as con:
            with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                con.execute("delete from pacientes")

    def test_2_la_base_separa_clinicas(self):
        cid = raiz("select id from clinicas where slug='krizdent'")[0][0]
        propia, ajena = sb.para_clinica(cid), sb.para_clinica(cid + 1000)
        self.assertTrue(propia.table("pacientes").select("id").execute().data)
        tablas = [t for (t,) in raiz("select tablename from pg_tables where schemaname='public'")]
        self.assertEqual(raiz("select count(*) from pg_class c join pg_namespace n on n.oid=relnamespace "
                              "where nspname='public' and relkind='r' and not relrowsecurity")[0][0], 0)
        for t in tablas:
            self.assertEqual(ajena.table(t).select("*").execute().data, [], t)
            if t not in ("clinicas", "usuarios", "reportes_plataforma"):
                self.assertEqual(sb.table(t).select("*").execute().data, [], t)
        self.assertEqual(ajena.table("pacientes").update({"nombre": "X"}).neq("id", 0).execute().data, [])
        self.assertEqual(ajena.table("pacientes").delete().neq("id", 0).execute().data, [])
        with self.assertRaises(psycopg.errors.InsufficientPrivilege):
            ajena.table("pacientes").insert({"nombre": "X", "clinica_id": cid}).execute()
        with self.assertRaises(ValueError):
            propia.table("pacientes").delete().execute()
        # La clínica no queda pegada a la conexión que se reutiliza.
        with sb._pool.connection() as con:
            self.assertEqual(con.execute("select count(*) from pacientes").fetchone()[0], 0)

    def test_3_rechaza_usuario_con_todos_los_permisos(self):
        from services.postgres import BasePostgres
        p = ADMIN["password"]
        with self.assertRaises(RuntimeError):
            BasePostgres(f"postgresql://postgres:{p}@localhost:{PUERTO}/{BASE}").table("clinicas").select().execute()


if __name__ == "__main__":
    unittest.main()
