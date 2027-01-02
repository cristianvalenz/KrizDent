"""
Acceso a PostgreSQL con la misma forma de escribir consultas que Supabase:

    sb.table("pacientes").select("id, nombre").eq("activo", True).execute().data

Así las rutas funcionan igual con cualquiera de las dos bases. Solo cubre lo que
KrizDent usa. Los valores viajan siempre como parámetros y los nombres de tablas
y columnas se citan, de modo que nada escrito por un usuario llega como SQL.

Cada consulta va en su propia transacción y declara para qué clínica es. Las
políticas RLS de schema.sql usan ese dato: si una consulta olvida su filtro, la
base igual devuelve solo lo de esa clínica.
"""

import threading
from types import SimpleNamespace

from psycopg import sql
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

# Tablas que se pueden traer dentro de otra. «Una» = la columna de esta tabla que
# apunta a la otra; «varias» = la columna de la otra que apunta a esta.
UNA = {
    "pacientes": "paciente_id", "profesionales": "profesional_id",
    "tratamientos": "tratamiento_id", "clinicas": "clinica_id",
    "usuarios": "usuario_id",
}
VARIAS = {("historial", "historial_imagenes"): "historial_id"}

ZONA = "America/Lima"


def _partir(columnas: str) -> list:
    """Separa por comas sin romper lo que va entre paréntesis."""
    partes, nivel, actual = [], 0, ""
    for letra in columnas:
        nivel += (letra == "(") - (letra == ")")
        if letra == "," and nivel == 0:
            partes.append(actual.strip())
            actual = ""
        else:
            actual += letra
    return [p for p in partes + [actual.strip()] if p]


def _columnas(tabla: str, columnas: str):
    """'*, pacientes(id, nombre)' → la lista de columnas en SQL."""
    salida = []
    for parte in _partir(columnas):
        if parte == "*":
            salida.append(sql.SQL("{}.*").format(sql.Identifier(tabla)))
        elif "(" not in parte:
            salida.append(sql.Identifier(tabla, parte))
        else:
            otra, internas = parte[:-1].split("(", 1)
            otra = otra.strip()
            datos = {"cols": _columnas(otra, internas), "otra": sql.Identifier(otra)}
            if (tabla, otra) in VARIAS:
                salida.append(sql.SQL(
                    "(select coalesce(json_agg(x), '[]') from "
                    "(select {cols} from {otra} where {suya} = {mia}) x) as {otra}"
                ).format(suya=sql.Identifier(otra, VARIAS[tabla, otra]),
                         mia=sql.Identifier(tabla, "id"), **datos))
            else:
                salida.append(sql.SQL(
                    "(select row_to_json(x) from "
                    "(select {cols} from {otra} where {suya} = {mia}) x) as {otra}"
                ).format(suya=sql.Identifier(otra, "id"),
                         mia=sql.Identifier(tabla, UNA[otra]), **datos))
    return sql.SQL(", ").join(salida)


def _valor(v):
    return Jsonb(v) if isinstance(v, (dict, list)) else v


class Consulta:
    def __init__(self, base, tabla: str, clinica_id):
        self._base, self._tabla, self._clinica = base, tabla, clinica_id
        self._accion, self._cols, self._contar = "select", "*", False
        self._datos = self._conflicto = self._limite = None
        self._donde, self._orden, self._params = [], [], []

    # --- Qué hacer ---
    def select(self, columnas: str = "*", count=None):
        self._cols, self._contar = columnas, count == "exact"
        return self

    def insert(self, datos):
        self._accion, self._datos = "insert", datos
        return self

    def upsert(self, datos, on_conflict: str):
        self._conflicto = [c.strip() for c in on_conflict.split(",")]
        return self.insert(datos)

    def update(self, datos: dict):
        self._accion, self._datos = "update", datos
        return self

    def delete(self):
        self._accion = "delete"
        return self

    # --- Filtros ---
    def _comparar(self, columna: str, operador: str, valor):
        self._donde.append(sql.SQL("{} {} %s").format(
            sql.Identifier(self._tabla, columna), sql.SQL(operador)))
        self._params.append(valor)
        return self

    def eq(self, columna, valor): return self._comparar(columna, "=", valor)
    def neq(self, columna, valor): return self._comparar(columna, "<>", valor)
    def gte(self, columna, valor): return self._comparar(columna, ">=", valor)
    def lte(self, columna, valor): return self._comparar(columna, "<=", valor)
    def lt(self, columna, valor): return self._comparar(columna, "<", valor)
    def ilike(self, columna, patron): return self._comparar(columna, "ilike", patron)

    def in_(self, columna, valores):
        self._donde.append(sql.SQL("{} = any(%s)").format(
            sql.Identifier(self._tabla, columna)))
        self._params.append(list(valores))
        return self

    def alguna_ilike(self, columnas, patron: str):
        """Verdadero si el patrón calza en cualquiera de las columnas."""
        self._donde.append(sql.SQL("({})").format(sql.SQL(" or ").join(
            sql.SQL("{} ilike %s").format(sql.Identifier(self._tabla, c)) for c in columnas)))
        self._params += [patron] * len(columnas)
        return self

    def order(self, columna: str, desc: bool = False):
        self._orden.append(sql.SQL("{} {}").format(
            sql.Identifier(self._tabla, columna), sql.SQL("desc" if desc else "asc")))
        return self

    def limit(self, cantidad: int):
        self._limite = int(cantidad)
        return self

    # --- Armado ---
    def _filtro(self):
        if not self._donde:
            return sql.SQL("")
        return sql.SQL(" where {}").format(sql.SQL(" and ").join(self._donde))

    def _sql_select(self):
        texto = sql.SQL("select {} from {}{}").format(
            _columnas(self._tabla, self._cols), sql.Identifier(self._tabla), self._filtro())
        if self._orden:
            texto += sql.SQL(" order by {}").format(sql.SQL(", ").join(self._orden))
        if self._limite is not None:
            texto += sql.SQL(" limit {}").format(sql.Literal(self._limite))
        return texto, self._params

    def _sql_insert(self):
        filas = self._datos if isinstance(self._datos, list) else [self._datos]
        columnas = list(filas[0])
        if any(set(f) != set(columnas) for f in filas):
            raise ValueError("Todas las filas deben traer las mismas columnas.")
        fila = sql.SQL("({})").format(sql.SQL(", ").join([sql.Placeholder()] * len(columnas)))
        texto = sql.SQL("insert into {} ({}) values {}").format(
            sql.Identifier(self._tabla),
            sql.SQL(", ").join(map(sql.Identifier, columnas)),
            sql.SQL(", ").join([fila] * len(filas)))
        if self._conflicto:
            texto += sql.SQL(" on conflict ({}) do update set {}").format(
                sql.SQL(", ").join(map(sql.Identifier, self._conflicto)),
                sql.SQL(", ").join(sql.SQL("{0} = excluded.{0}").format(sql.Identifier(c))
                                   for c in columnas))
        return texto, [_valor(f[c]) for f in filas for c in columnas]

    def _sql_update(self):
        self._exigir_filtro()
        texto = sql.SQL("update {} set {}{}").format(
            sql.Identifier(self._tabla),
            sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(c)) for c in self._datos),
            self._filtro())
        return texto, [_valor(v) for v in self._datos.values()] + self._params

    def _sql_delete(self):
        self._exigir_filtro()
        return (sql.SQL("delete from {}{}").format(sql.Identifier(self._tabla), self._filtro()),
                self._params)

    def _exigir_filtro(self):
        if not self._donde:
            raise ValueError(f"Cambio sin filtro en «{self._tabla}»: afectaría a toda la tabla.")

    def execute(self):
        texto, params = getattr(self, f"_sql_{self._accion}")()
        if self._accion != "select":
            texto += sql.SQL(" returning *")
        # La base arma el JSON: fechas y números salen igual que en Supabase.
        final = sql.SQL("with x as ({}) select coalesce(json_agg(x), '[]') from x").format(texto)

        with self._base.transaccion(self._clinica) as conexion:
            datos = conexion.execute(final, params).fetchone()[0]
            total = None
            if self._contar:
                total = conexion.execute(
                    sql.SQL("select count(*) from {}{}").format(
                        sql.Identifier(self._tabla), self._filtro()), self._params
                ).fetchone()[0]
        return SimpleNamespace(data=datos, count=total)


class BasePostgres:
    """
    table() es para las tablas de la plataforma (clínicas, usuarios, reportes).
    Los datos de pacientes solo se alcanzan con para_clinica().
    """

    def __init__(self, url: str):
        self._url = url
        self._pool = None
        self._candado = threading.Lock()
        # Quién está usando el sistema, para el registro de cambios.
        self.quien = lambda: None

    def table(self, nombre: str) -> Consulta:
        return Consulta(self, nombre, None)

    def para_clinica(self, clinica_id: int):
        return SimpleNamespace(table=lambda nombre: Consulta(self, nombre, clinica_id))

    def _abrir(self) -> ConnectionPool:
        # Se abre con la primera consulta y no al importar: con gunicorn, cada
        # proceso necesita sus propias conexiones.
        with self._candado:
            if self._pool is None:
                pool = ConnectionPool(
                    self._url, min_size=1, max_size=5, timeout=10, open=True,
                    check=ConnectionPool.check_connection,
                    kwargs={"connect_timeout": 10})
                try:
                    with pool.connection() as conexion:
                        exento = conexion.execute(
                            "select rolsuper or rolbypassrls from pg_roles "
                            "where rolname = current_user").fetchone()[0]
                    if exento:
                        raise RuntimeError(
                            "DATABASE_URL usa un usuario que se salta los permisos por clínica "
                            "(como «postgres»). Usa el que crea preparar_base.py.")
                except BaseException:
                    pool.close()
                    raise
                self._pool = pool
            return self._pool

    def transaccion(self, clinica_id):
        return _Transaccion(self._pool or self._abrir(), clinica_id, self.quien())


class _Transaccion:
    """Presta una conexión y declara la clínica solo mientras dura la consulta."""

    def __init__(self, pool, clinica_id, usuario_id):
        self._prestamo, self._clinica, self._usuario = pool.connection(), clinica_id, usuario_id

    def __enter__(self):
        conexion = self._prestamo.__enter__()
        try:
            conexion.execute(
                "select set_config('app.clinica_id', %s, true), "
                "set_config('app.plataforma', %s, true), set_config('app.usuario_id', %s, true), "
                "set_config('TimeZone', %s, true)",
                ("" if self._clinica is None else str(self._clinica),
                 "si" if self._clinica is None else "no",
                 "" if self._usuario is None else str(self._usuario), ZONA))
        except BaseException as e:
            self._prestamo.__exit__(type(e), e, e.__traceback__)
            raise
        return conexion

    def __exit__(self, *error):
        return self._prestamo.__exit__(*error)
