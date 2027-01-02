"""
Crea la base de datos de KrizDent en un PostgreSQL y deja lista la configuración.

    python preparar_base.py --demo      con pacientes inventados, para pruebas
    python preparar_base.py             base vacía

Pide la contraseña del usuario «postgres» y no la guarda. Crea un usuario propio
para el sistema, con permisos limitados, y escribe la conexión en .env.local; el
archivo .env no se lee ni se toca. Se puede ejecutar otra vez sin perder datos.
"""

import argparse
import os
import secrets
import sys
from datetime import datetime, timedelta
from getpass import getpass
from urllib.parse import quote, unquote, urlsplit

import psycopg
from dotenv import dotenv_values
from psycopg import sql
from psycopg.types.json import Jsonb

from services.constantes import MODULOS
from services.entorno import RAIZ
from services.fechas import hoy
from services.preguntas_medicas import GRUPOS
from services.precios_sugeridos import PRECIOS_SUGERIDOS
from services.seguridad import clave_temporal

USUARIO_APP = "krizdent_app"
USUARIO_RESPALDO = "krizdent_respaldo"
NOMBRES_DEMO = ["Lucía Demostración Ríos", "Mateo Ejemplo Salas", "Valeria Ficticia Torres",
                "Bruno Simulado Paz", "Carmen Inventada Luna", "Diego Muestra Vega"]
LOCAL = RAIZ / ".env.local"
ACCESOS = RAIZ / "ACCESOS-PRUEBA.txt"


def _clave_de(variable: str) -> str:
    """La que ya está en .env.local, o una nueva: así repetir no corta la conexión."""
    url = (dotenv_values(LOCAL).get(variable) if LOCAL.exists() else "") or ""
    return unquote(urlsplit(url).password or "") or secrets.token_urlsafe(32)


def crear_usuario_y_base(con, base: str, clave: str) -> None:
    existe = con.execute("select 1 from pg_roles where rolname = %s", (USUARIO_APP,)).fetchone()
    con.execute(sql.SQL("{} role {} login nosuperuser nocreatedb nocreaterole nobypassrls password {}").format(
        sql.SQL("alter" if existe else "create"), sql.Identifier(USUARIO_APP), sql.Literal(clave)))
    if not con.execute("select 1 from pg_database where datname = %s", (base,)).fetchone():
        con.execute(sql.SQL("create database {} encoding 'UTF8' template template0").format(
            sql.Identifier(base)))
    con.execute(sql.SQL("revoke all on database {} from public").format(sql.Identifier(base)))
    con.execute(sql.SQL("grant connect on database {} to {}").format(
        sql.Identifier(base), sql.Identifier(USUARIO_APP)))


def crear_usuario_respaldo(con, base: str, clave: str) -> None:
    """Solo lee, pero de todas las clínicas: una copia tiene que estar completa."""
    rol = sql.Identifier(USUARIO_RESPALDO)
    existe = con.execute("select 1 from pg_roles where rolname = %s", (USUARIO_RESPALDO,)).fetchone()
    con.execute(sql.SQL("{} role {} login nosuperuser nocreatedb nocreaterole bypassrls password {}").format(
        sql.SQL("alter" if existe else "create"), rol, sql.Literal(clave)))
    con.execute(sql.SQL("grant pg_read_all_data to {}").format(rol))
    con.execute(sql.SQL("grant connect on database {} to {}").format(sql.Identifier(base), rol))


def crear_tablas(con) -> None:
    con.execute("set local client_min_messages = warning")
    con.execute((RAIZ / "schema.sql").read_text(encoding="utf-8"))
    app = sql.Identifier(USUARIO_APP)
    for orden in (
        "grant usage on schema public to {}",
        "grant select, insert, update, delete on all tables in schema public to {}",
        "grant usage, select on all sequences in schema public to {}",
        "alter default privileges in schema public grant select, insert, update, delete on tables to {}",
        "alter default privileges in schema public grant usage, select on sequences to {}",
    ):
        con.execute(sql.SQL(orden).format(app))
    # El registro de cambios solo se lee, y el dinero se anula pero no se borra.
    con.execute(sql.SQL("revoke insert, update, delete on bitacora from {}").format(app))
    con.execute(sql.SQL("revoke delete on pagos, gastos, cajas from {}").format(app))


def cargar_demo(con) -> None:
    """Personas inventadas. No hace nada si ya hay pacientes o cuentas."""
    if con.execute("select (select count(*) from pacientes) + (select count(*) from usuarios)").fetchone()[0]:
        print("La base ya tenía datos: no se agregaron los de prueba.")
        return

    from werkzeug.security import generate_password_hash
    from psycopg.types.json import Jsonb

    con.execute("set local timezone = 'America/Lima'")
    cid = con.execute("select id from clinicas where slug = 'krizdent'").fetchone()[0]
    con.execute("update clinicas set modulos = %s where id = %s", (Jsonb(list(MODULOS)), cid))

    def poner(tabla, **datos):
        if tabla != "usuarios":
            datos["clinica_id"] = cid
        return con.execute(sql.SQL("insert into {} ({}) values ({}) returning id").format(
            sql.Identifier(tabla), sql.SQL(", ").join(map(sql.Identifier, datos)),
            sql.SQL(", ").join([sql.Placeholder()] * len(datos))), list(datos.values())).fetchone()[0]

    lineas = ["ACCESOS DE PRUEBA DE KRIZDENT (solo para esta PC)", ""]
    for usuario, nombre, rol, clinica, modulos in (
        ("Admin", "Administrador", "superadmin", None, []),
        ("krizdent", "Titular de prueba", "dueno", cid, list(MODULOS)),
        ("asistente", "Asistente de prueba", "usuario", cid, ["pacientes", "agenda", "presupuestos"]),
    ):
        clave = clave_temporal()
        poner("usuarios", clinica_id=clinica, usuario=usuario, nombre=nombre, rol=rol,
              modulos=Jsonb(modulos), password_hash=generate_password_hash(clave))
        lineas.append(f"{usuario:<12}{clave}    {nombre}")
    lineas += ["", "Entra con «krizdent» para usar el sistema y con «Admin» para administrar clínicas.",
               "Cuando ya los sepas, borra este archivo."]

    doctores = [poner("profesionales", nombre=n) for n in ("Dra. Prueba Uno", "Dr. Prueba Dos")]
    dia = hoy()
    personas = [
        ("Lucía Demostración Ríos", "00000001", "1991-04-17", "adulto", "Penicilina"),
        ("Mateo Ejemplo Salas", "00000002", "1978-11-02", "adulto", None),
        ("Valeria Ficticia Torres", "00000003", "2005-08-25", "adulto", "Látex"),
        ("Bruno Simulado Paz", "00000004", f"{dia.year - 7}-03-12", "nino", None),
        ("Carmen Inventada Luna", "00000005", "1960-01-30", "adulto", None),
        ("Diego Muestra Vega", "00000006", "1988-06-09", "adulto", None),
    ]
    trabajos = [("Restauración con resina", 120), ("Profilaxis", 80), ("Corona de porcelana", 650),
                ("Sellantes", 90), ("Prótesis parcial", 900), ("Endodoncia", 450)]
    for n, (nombre, documento, nacimiento, tipo, alergias) in enumerate(personas):
        pid = poner("pacientes", nombre=nombre, documento=documento, fecha_nac=nacimiento,
                    tipo_paciente=tipo, alergias=alergias, telefono=f"90000000{n}")
        doctor = doctores[n % 2]
        inicio = datetime.combine(dia + timedelta(days=n // 3), datetime.min.time())
        poner("citas", paciente_id=pid, fecha_hora=inicio + timedelta(hours=9 + n),
              motivo=trabajos[n][0], profesional_id=doctor)
        poner("historial", paciente_id=pid, fecha=dia - timedelta(days=20 + n),
              diagnostico="Evaluación de prueba", tratamiento=trabajos[n][0])
        tid = poner("tratamientos", paciente_id=pid, descripcion=trabajos[n][0], costo=trabajos[n][1],
                    fecha=dia - timedelta(days=10), profesional_id=doctor, estado="en_proceso")
        if n % 2 == 0:
            poner("pagos", paciente_id=pid, tratamiento_id=tid, monto=50, fecha=dia - timedelta(days=n),
                  metodo=("efectivo", "yape_plin", "tarjeta")[n // 2])
        poner("odontograma_caras", paciente_id=pid, pieza=55 if tipo == "nino" else 16,
              cara="oclusal", estado="caries")
    for nombre, categoria, stock, minimo in (("Guantes de nitrilo (prueba)", "proteccion_personal", 3, 5),
                                             ("Resina A2 (prueba)", "insumos_dentales", 8, 2)):
        pid = poner("productos_almacen", nombre=nombre, categoria=categoria, stock_actual=stock,
                    stock_minimo=minimo)
        poner("movimientos_almacen", producto_id=pid, tipo="entrada", cantidad=stock,
              saldo_resultante=stock, motivo="Stock inicial")

    ACCESOS.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    print(f"Pacientes inventados listos. Usuarios y contraseñas en {ACCESOS.name}")


RECETAS_DEMO = [
    ("00000001", 12, "Ibuprofeno 400 mg, tabletas\nTomar 1 tableta cada 8 horas por 3 días, después de los alimentos."),
    ("00000002", 9, "Clorhexidina 0.12 %, enjuague bucal\nEnjuagar 15 ml por 30 segundos, 2 veces al día por 7 días."),
    ("00000003", 7, "Paracetamol 500 mg, tabletas\nTomar 1 tableta cada 8 horas por 2 días si hay dolor."),
    ("00000004", 5, "Pasta dental con flúor 1450 ppm\nCepillado 2 veces al día con ayuda de un adulto."),
    ("00000005", 3, "Clorhexidina 0.12 %, enjuague bucal\nEnjuagar 15 ml por 30 segundos, 2 veces al día por 7 días.\n\n"
                    "Retirar la prótesis para dormir."),
    ("00000006", 1, "Naproxeno 275 mg, tabletas\nTomar 1 tableta cada 12 horas por 3 días, después de los alimentos."),
]


def cargar_recetas_demo(con) -> None:
    """Recetas de prueba, solo para los pacientes inventados y una sola vez."""
    nuevas = 0
    for documento, dias, texto in RECETAS_DEMO:
        nuevas += con.execute(
            "insert into recetas (clinica_id, paciente_id, fecha, contenido, odontologo_nombre) "
            "select p.clinica_id, p.id, %s, %s, 'Dra. Prueba Uno' from pacientes p "
            "where p.documento = %s and p.nombre = any(%s) "
            "and not exists (select 1 from recetas r where r.paciente_id = p.id)",
            (hoy() - timedelta(days=dias), f"PRUEBA: {texto}\n\nRECETA DE PRUEBA, SIN VALIDEZ MÉDICA",
             documento, NOMBRES_DEMO)).rowcount
    if nuevas:
        print(f"Recetas de prueba agregadas: {nuevas}")


def cargar_controles_demo(con) -> None:
    """Dos controles de prueba, solo si todavía no hay ninguno."""
    for documento, dias, motivo in (("00000002", -3, "Revisión de profilaxis (prueba)"),
                                    ("00000005", 2, "Ajuste de prótesis (prueba)")):
        con.execute("insert into controles (clinica_id, paciente_id, fecha, motivo) "
                    "select clinica_id, id, %s, %s from pacientes p where documento = %s and nombre = any(%s) "
                    "and not exists (select 1 from controles c where c.paciente_id = p.id)",
                    (hoy() + timedelta(days=dias), motivo, documento, NOMBRES_DEMO))


def cargar_fichas_demo(con) -> None:
    """Fichas médicas de prueba. No toca a quien ya tenga una."""
    def ficha(medicinas=None, **si):
        todas = {p[0]: "no" for _, lista in GRUPOS for p in lista}
        return {"respuestas": {**todas, **dict.fromkeys(si, "si")}, "detalles": {k: v for k, v in si.items() if v},
                "toma_medicinas": "si" if medicinas else "no", "medicinas": medicinas, "tiene_otras": "no",
                "alergias_preguntadas": True}
    fichas = {
        "00000001": ficha(),
        "00000003": ficha(embarazo="5 meses"),
        "00000005": ficha("Warfarina 5 mg\nLosartán 50 mg\nMetformina 850 mg", anticoagulante="warfarina",
                          presion_alta="", diabetes="tipo 2"),
    }
    for documento, datos in fichas.items():
        con.execute("insert into fichas_medicas (clinica_id, paciente_id, datos) select clinica_id, id, %s from pacientes "
                    "where documento = %s and nombre = any(%s) on conflict (paciente_id) do nothing",
                    (Jsonb(datos), documento, NOMBRES_DEMO))
    con.execute("insert into presiones (clinica_id, paciente_id, sistolica, diastolica, pulso) "
                "select clinica_id, id, 148, 92, 78 from pacientes p where documento = '00000005' and nombre = any(%s) "
                "and not exists (select 1 from presiones x where x.paciente_id = p.id)", (NOMBRES_DEMO,))


def cargar_precios(con) -> None:
    """Precios sugeridos para empezar. No hace nada si el catálogo ya tiene algo."""
    if con.execute("select 1 from precios limit 1").fetchone():
        return
    con.cursor().executemany(
        "insert into precios (categoria, nombre, precio, referencia, sugerido, clinica_id) "
        "select %s, %s, %s, %s, true, id from clinicas where slug = 'krizdent'", PRECIOS_SUGERIDOS)
    print(f"Precios sugeridos agregados: {len(PRECIOS_SUGERIDOS)}")


def escribir_configuracion(url: str, url_respaldo: str) -> None:
    valores = dict(dotenv_values(LOCAL)) if LOCAL.exists() else {}
    valores["DATABASE_URL"] = url
    valores["RESPALDO_URL"] = url_respaldo
    valores.setdefault("SECRET_KEY", secrets.token_hex(32))
    valores.setdefault("FLASK_DEBUG", "1")
    # Solo esta PC. Para entrar desde otra de la red, cambia a 0.0.0.0.
    valores.setdefault("HOST", "127.0.0.1")
    LOCAL.write_text("# Pruebas en esta PC. Lo escribe preparar_base.py. No subir a GitHub.\n"
                     + "".join(f"{k}='{v}'\n" for k, v in valores.items()), encoding="utf-8")
    if os.name != "nt":
        LOCAL.chmod(0o600)


def main() -> int:
    p = argparse.ArgumentParser(description="Crea la base de KrizDent en PostgreSQL.")
    p.add_argument("--demo", action="store_true", help="agrega pacientes inventados y cuentas de prueba")
    p.add_argument("--host", default="localhost")
    p.add_argument("--port", type=int, default=5432)
    p.add_argument("--base", default="krizdent")
    a = p.parse_args()

    # PGPASSWORD permite ejecutarlo sin teclear; si no está, se pide.
    clave = os.getenv("PGPASSWORD") or getpass("Contraseña del usuario postgres: ")
    datos = {"host": a.host, "port": a.port, "user": "postgres", "password": clave, "connect_timeout": 10}
    clave_app, clave_respaldo = _clave_de("DATABASE_URL"), _clave_de("RESPALDO_URL")
    try:
        with psycopg.connect(dbname="postgres", autocommit=True, **datos) as con:
            crear_usuario_y_base(con, a.base, clave_app)
            crear_usuario_respaldo(con, a.base, clave_respaldo)
        with psycopg.connect(dbname=a.base, **datos) as con:
            crear_tablas(con)
            cargar_precios(con)
            if a.demo:
                cargar_demo(con)
                cargar_recetas_demo(con)
                cargar_controles_demo(con)
                cargar_fichas_demo(con)
    except psycopg.OperationalError as e:
        print(f"No se pudo conectar a PostgreSQL: {e}")
        return 1

    destino = f"@{a.host}:{a.port}/{quote(a.base, safe='')}"
    escribir_configuracion(f"postgresql://{USUARIO_APP}:{quote(clave_app, safe='')}{destino}",
                           f"postgresql://{USUARIO_RESPALDO}:{quote(clave_respaldo, safe='')}{destino}")
    print("Base lista. Ahora abre el sistema con iniciar.bat (o: python app.py)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
