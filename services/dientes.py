"""Lo que se sabe de cada diente: su estado, lo que falta tratar y su historia."""

from datetime import date, datetime

from services.auth import sel
from services.constantes import CARAS_PIEZA, ENDODONCIA, ESTADOS_CARA, ESTADOS_PIEZA
from services.fechas import LIMA, hoy
from services.storage import url_privada

# Numeración FDI: 32 permanentes y 20 de leche.
PIEZAS_VALIDAS = {
    *range(11, 19), *range(21, 29), *range(31, 39), *range(41, 49),
    *range(51, 56), *range(61, 66), *range(71, 76), *range(81, 86),
}

# Hallazgos que piden un tratamiento, y cuál del catálogo se sugiere. Lo demás
# (obturado, corona en buen estado, implante) ya está hecho.
SUGERENCIA = {
    "caries": "Curación con resina",
    "obturado_mal": "Curación con resina",
    "corona_mala": "Corona de porcelana",
    "remanente_radicular": "Extracción simple",
    "ausente": "Implante dental",
}


# Edad a la que suele salir cada permanente (por último dígito FDI). Es solo el
# punto de partida de la dentición mixta: lo corrige quien atiende.
SALE_A_LOS = {"superior": {1: 7, 2: 8, 3: 11, 4: 10, 5: 11, 6: 6, 7: 12},
              "inferior": {1: 6, 2: 7, 3: 10, 4: 10, 5: 11, 6: 6, 7: 12}}
EDAD_SUPUESTA = 8       # sin fecha de nacimiento


def _edad(paciente: dict) -> int:
    try:
        nacio = date.fromisoformat(str(paciente.get("fecha_nac"))[:10])
    except ValueError:
        return EDAD_SUPUESTA
    return hoy().year - nacio.year - ((hoy().month, hoy().day) < (nacio.month, nacio.day))


def permanentes(paciente: dict) -> list:
    """Las permanentes que ya salieron en una dentición mixta."""
    if paciente.get("permanentes") is not None:
        return paciente["permanentes"]
    edad = _edad(paciente)
    return [c * 10 + n for c in (1, 2, 3, 4)
            for n, sale in SALE_A_LOS["superior" if c < 3 else "inferior"].items() if edad >= sale]


def filas(paciente: dict) -> dict:
    """
    Qué piezas se dibujan, de izquierda a derecha de la pantalla:
    {"superior": [...], "inferior": [...], "sin_salir": [...]}
    """
    tipo = paciente.get("tipo_paciente") or "adulto"
    salidas = set(permanentes(paciente)) if tipo == "mixta" else set()

    def cuadrante(c: int) -> list:          # de la línea media hacia atrás
        if tipo == "nino":
            return [(c + 4) * 10 + n for n in range(1, 6)]
        if tipo == "adulto":
            return [c * 10 + n for n in range(1, 9)]
        return [p if n > 5 or p in salidas else p + 40
                for n, p in ((n, c * 10 + n) for n in range(1, 8))]

    return {"superior": cuadrante(1)[::-1] + cuadrante(2),
            "inferior": cuadrante(4)[::-1] + cuadrante(3),
            "sin_salir": [c * 10 + n for c in (1, 2, 3, 4) for n in (6, 7)
                          if tipo == "mixta" and c * 10 + n not in salidas]}


def visibles(paciente: dict, datos: dict) -> dict:
    """Solo las piezas que el paciente tiene hoy: lo de un diente de leche que ya
    cambió se conserva, pero no cuenta como pendiente."""
    f = filas(paciente)
    hoy_tiene = {str(p) for p in (*f["superior"], *f["inferior"]) if p not in f["sin_salir"]}
    return {p: d for p, d in datos.items() if p in hoy_tiene}


def leer(paciente_id) -> tuple:
    """({"11": {estado, perno, endodoncia}}, {"11": {cara: estado}}), como los usa el diagrama."""
    filas = (sel("odontograma", "pieza, estado, con_perno, endodoncia")
             .eq("paciente_id", paciente_id).execute().data or [])
    piezas = {str(f["pieza"]): {"estado": f["estado"], "perno": f["con_perno"],
                                "endodoncia": f.get("endodoncia") or ""} for f in filas}
    caras: dict = {}
    for f in (sel("odontograma_caras", "pieza, cara, estado")
              .eq("paciente_id", paciente_id).execute().data or []):
        caras.setdefault(str(f["pieza"]), {})[f["cara"]] = f["estado"]
    return piezas, caras


def _endodoncia_sugerida(pieza: int) -> str:
    n = pieza % 10
    if n <= 3:
        return "Endodoncia de incisivo"
    return "Endodoncia de premolar" if pieza < 51 and n <= 5 else "Endodoncia de molar"


def descripcion(pieza: int, info: dict, caras: dict) -> list:
    """[(texto, tratamiento sugerido o None)] de una pieza, de lo más grave a lo demás."""
    estado, salida = info.get("estado", "sano"), []
    if estado != "sano":
        sugerido = SUGERENCIA.get(estado)
        if estado == "ausente" and (pieza >= 51 or pieza % 10 == 8):
            sugerido = None      # un diente de leche o una muela del juicio no se reponen
        salida.append((ESTADOS_PIEZA[estado]["etiqueta"], sugerido))
    else:       # una corona o una pieza ausente tapan lo que se marcó por cara
        for clave in ("caries", "obturado_mal", "obturado"):
            lugares = [CARAS_PIEZA[c].lower() for c, e in caras.items() if e == clave]
            if lugares:
                salida.append((f"{ESTADOS_CARA[clave]['etiqueta']}: {', '.join(lugares)}", SUGERENCIA.get(clave)))
    if info.get("endodoncia") and estado not in ("ausente", "implante"):
        pendiente = info["endodoncia"] == "pendiente"
        salida.append((ENDODONCIA[info["endodoncia"]], _endodoncia_sugerida(pieza) if pendiente else None))
    if info.get("perno") and estado not in ("ausente", "implante"):
        salida.append(("Con perno", None))
    return salida


def hallazgos(piezas: dict, caras: dict, precios: list, solo_pendientes: bool = True) -> list:
    """Lo marcado en el odontograma, con el precio del catálogo si ese tratamiento sigue en él."""
    precio = {p["nombre"]: float(p["precio"]) for p in precios}
    salida = []
    for pieza in sorted({*piezas, *caras}, key=int):
        for texto, sugerido in descripcion(int(pieza), piezas.get(pieza, {}), caras.get(pieza, {})):
            if sugerido or not solo_pendientes:
                salida.append({"pieza": int(pieza), "texto": texto, "sugerido": sugerido,
                               "precio": precio.get(sugerido)})
    return salida


def fotos(paciente_id, pieza: int) -> list:
    """Fotos y radiografías de un diente, de la más antigua a la más reciente."""
    entradas = (sel("historial", "id, fecha, historial_imagenes(*)")
                .eq("paciente_id", paciente_id).execute().data or [])
    lista = [{"id": i["id"], "url": url_privada(i["url"]), "fecha": str(e["fecha"])[:10]}
             for e in entradas for i in e["historial_imagenes"] or [] if i.get("pieza") == pieza]
    return sorted(lista, key=lambda i: (i["fecha"], i["id"]))


def historia(paciente_id, pieza: int) -> list:
    """Cambios de una pieza, del más reciente al más antiguo, sacados del registro de actividad."""
    filas = (sel("bitacora", "*").eq("paciente_id", paciente_id)
             .in_("tabla", ["odontograma", "odontograma_caras"])
             .order("id", desc=True).limit(2000).execute().data or [])
    # Al cambiar una fila solo se anota lo que cambió: la pieza se sabe por su creación.
    origen = {}
    for f in filas:
        datos = {**(f["antes"] or {}), **(f["despues"] or {})}
        if "pieza" in datos:
            origen[(f["tabla"], f["fila_id"])] = (datos["pieza"], datos.get("cara"))

    salida = []
    for f in filas:
        numero, cara = origen.get((f["tabla"], f["fila_id"]), (None, None))
        if numero != pieza:
            continue
        dia = datetime.fromisoformat(str(f["creado_en"])).astimezone(LIMA).date().isoformat()
        nuevo, textos = f["despues"] or {}, []
        if f["accion"] == "eliminó":
            textos.append("Se reinició el odontograma")
        else:
            creada = f["accion"] == "creó"
            estado = nuevo.get("estado")
            if estado and not (creada and estado == "sano"):
                nombre = {**ESTADOS_PIEZA, **ESTADOS_CARA}[estado]["etiqueta"]
                textos.append(f"{nombre} ({CARAS_PIEZA[cara].lower()})" if cara else nombre)
            if nuevo.get("endodoncia") or (not creada and "endodoncia" in nuevo):
                textos.append(ENDODONCIA.get(nuevo["endodoncia"], "Sin endodoncia"))
            if nuevo.get("con_perno") or (not creada and "con_perno" in nuevo):
                textos.append("Con perno" if nuevo["con_perno"] else "Sin perno")
        salida += [{"fecha": dia, "texto": t, "quien": f["usuario_nombre"] or ""} for t in textos]
    return salida[:20]


def _piezas_con_cambios(paciente_id) -> tuple:
    """(registro del paciente, del más reciente al más antiguo; filas de hoy por (tabla, id))"""
    registro = (sel("bitacora", "*").eq("paciente_id", paciente_id)
                .in_("tabla", ["odontograma", "odontograma_caras", "pacientes"])
                .order("id", desc=True).limit(2000).execute().data or [])
    hoy_ = {(t, f["id"]): f for t in ("odontograma", "odontograma_caras")
            for f in sel(t, "*").eq("paciente_id", paciente_id).execute().data or []}
    return registro, hoy_


def _momentos(pieza: int, registro: list, filas_hoy: dict) -> list:
    """
    Cómo estuvo un diente en cada momento, del más antiguo al más reciente. Parte
    de lo que hay hoy y deshace los cambios anotados, uno por uno: así también
    sirve para lo que se marcó antes de que existiera el registro.
    """
    filas = {clave: dict(f) for clave, f in filas_hoy.items()}

    def retrato(cuando) -> dict:
        info, caras = {"estado": "sano", "perno": False, "endodoncia": ""}, {}
        for (tabla, _), f in filas.items():
            if f.get("pieza") != pieza:
                continue
            if tabla == "odontograma_caras":
                if f["estado"] != "sano":
                    caras[f["cara"]] = f["estado"]
            else:
                info = {"estado": f["estado"], "perno": bool(f.get("con_perno")),
                        "endodoncia": f.get("endodoncia") or ""}
        if info["estado"] in ESTADOS_CARA and info["estado"] != "sano":
            info, caras = {**info, "estado": "sano"}, {"oclusal": info["estado"]}   # marcas de antes, sin cara
        vista = {**info, "caras": {c: caras[c] for c in CARAS_PIEZA if c in caras} if info["estado"] == "sano" else {}}
        return {"pieza": pieza, "cuando": cuando, "vista": vista}

    salida, reinicio = [], None
    for f in registro:
        if f["tabla"] not in ("odontograma", "odontograma_caras"):
            continue
        clave, cuando = (f["tabla"], f["fila_id"]), datetime.fromisoformat(str(f["creado_en"]))
        # Un reinicio borra muchas filas: es un solo momento, no uno por fila.
        junto = f["accion"] == "eliminó" and reinicio and (reinicio - cuando).total_seconds() < 5
        reinicio = cuando if f["accion"] == "eliminó" else None
        nuevo = retrato(cuando)
        if not junto and (not salida or salida[-1]["vista"] != nuevo["vista"]):
            salida.append(nuevo)
        elif not junto:
            salida[-1]["cuando"] = cuando       # ese estado ya venía de antes
        if f["accion"] == "creó":
            filas.pop(clave, None)
        else:
            filas[clave] = {**filas.get(clave, {}), **(f["antes"] or {})}
    primero = retrato(None)
    if salida and salida[-1]["vista"] == primero["vista"]:
        salida.pop()
    return (salida + [primero])[::-1]


def _salio_el(paciente: dict, pieza: int, registro: list):
    """Cuándo se marcó que el permanente reemplazó al de leche, o None."""
    for f in registro:
        nuevo = (f["despues"] or {}).get("permanentes") if f["tabla"] == "pacientes" else None
        if nuevo is not None and pieza in nuevo:
            antes = permanentes({**paciente, "permanentes": (f["antes"] or {}).get("permanentes")})
            if pieza not in antes:
                return datetime.fromisoformat(str(f["creado_en"]))
    return None


def antes_y_despues(paciente: dict, pieza: int) -> dict:
    """
    {"momentos": [{pieza, fecha, hora, texto, vista}], "antes": n}, para comparar
    los dibujos. En la dentición mixta, un permanente empieza por el diente de
    leche que reemplazó. «antes» es el momento que se propone a la izquierda.
    """
    registro, filas_hoy = _piezas_con_cambios(paciente["id"])
    lista = _momentos(pieza, registro, filas_hoy)
    if paciente.get("tipo_paciente") == "mixta" and pieza < 51 and pieza % 10 <= 5:
        salio, leche = _salio_el(paciente, pieza, registro), _momentos(pieza + 40, registro, filas_hoy)
        if salio or len(leche) > 1:
            lista[0]["cuando"] = lista[0]["cuando"] or salio
            lista = leche + lista

    salida, por_tratar = [], []
    for m in lista:
        v, cuando = m["vista"], m["cuando"] and m["cuando"].astimezone(LIMA)
        textos = [t for t, _ in descripcion(m["pieza"], v, v["caras"])]
        vacio = "Sin nada marcado"
        if lista[0]["pieza"] != pieza:
            vacio = "Diente de leche" if m["pieza"] >= 51 else "Diente permanente"
        salida.append({"pieza": m["pieza"], "vista": v, "texto": ". ".join(textos) or vacio, "sano": not textos,
                       "fecha": cuando and cuando.date().isoformat(), "hora": cuando and cuando.strftime("%H:%M")})
        por_tratar.append(sum(e in SUGERENCIA for e in (*v["caras"].values(), v["estado"]))
                          + (v["endodoncia"] == "pendiente"))

    # Se propone el momento con más por tratar desde la última vez que estuvo sin marcas.
    ultimo = len(salida) - 1
    limpio = max((i for i in range(ultimo) if salida[i]["sano"]), default=0)
    opciones = range(limpio + 1, ultimo) if limpio + 1 < ultimo else range(limpio, max(ultimo, 1))
    return {"momentos": salida, "antes": max(opciones, key=lambda i: por_tratar[i])}
