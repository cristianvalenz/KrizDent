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
