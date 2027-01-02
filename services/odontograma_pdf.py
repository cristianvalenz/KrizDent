"""
Dibuja el odontograma como una imagen vectorial (reportlab.graphics) para
incrustarla en el PDF del historial clínico. Es una versión simplificada del
diagrama interactivo de static/js/odontograma.js: mismas 5 caras por pieza y
los mismos colores, sin la silueta anatómica decorativa (no aporta en papel).
"""

from reportlab.graphics.shapes import Drawing, Group, Line, Polygon, Rect, String
from reportlab.lib import colors

from services.constantes import ESTADOS_CARA, ESTADOS_PIEZA

RADIO = 8            # mitad del lado del cuadro de cada pieza
SEPARACION = 3
MARGEN_IZQ = 6
SEPARACION_ARCADAS = 7
Y_SUPERIOR = 40
Y_INFERIOR = 14
NUM_OFFSET = 11       # distancia del número al cuadro, hacia la línea media


def _color(hexadecimal: str) -> colors.Color:
    return colors.HexColor(hexadecimal)


def _centro_x(i: int, por_hemiarco: int) -> float:
    paso = 2 * RADIO + SEPARACION
    return MARGEN_IZQ + RADIO + i * paso + (SEPARACION_ARCADAS if i >= por_hemiarco else 0)


def _poligonos_caras(cx, cy, lado, fdi):
    """Vestibular hacia afuera de la boca y mesial hacia la línea media."""
    mitad = lado / 2
    li = lado * 0.21
    TL, TR = (cx - mitad, cy + mitad), (cx + mitad, cy + mitad)
    BL, BR = (cx - mitad, cy - mitad), (cx + mitad, cy - mitad)
    iTL, iTR = (cx - li, cy + li), (cx + li, cy + li)
    iBL, iBR = (cx - li, cy - li), (cx + li, cy - li)
    caras = {
        "vestibular": [TL, TR, iTR, iTL],
        "lingual": [BL, BR, iBR, iBL],
        "mesial": [TL, BL, iBL, iTL],
        "distal": [TR, BR, iBR, iTR],
        "oclusal": [iTL, iTR, iBR, iBL],
    }
    if fdi // 10 in (3, 4, 7, 8):        # arcada inferior
        caras["vestibular"], caras["lingual"] = caras["lingual"], caras["vestibular"]
    if fdi // 10 in (1, 4, 5, 8):        # lado derecho del paciente
        caras["mesial"], caras["distal"] = caras["distal"], caras["mesial"]
    return caras


def _agregar_sin_salir(grupo, fdi, cx, cy, es_superior):
    grupo.add(Rect(cx - RADIO, cy - RADIO, 2 * RADIO, 2 * RADIO, fillColor=None,
                   strokeColor=_color("#A9BAC4"), strokeWidth=0.7, strokeDashArray=[2, 2]))
    grupo.add(String(cx, cy + (NUM_OFFSET if es_superior else -NUM_OFFSET) - 2.2, str(fdi), fontName="Helvetica",
                     fontSize=5.4, fillColor=_color("#A9BAC4"), textAnchor="middle"))


def _agregar_pieza(grupo, fdi, cx, cy, es_superior, estado_pieza, caras_pieza, con_perno, endodoncia=""):
    lado = 2 * RADIO

    info_pieza = ESTADOS_PIEZA.get(estado_pieza, ESTADOS_PIEZA["sano"])
    es_estado_pieza_completo = estado_pieza != "sano"

    for nombre, puntos in _poligonos_caras(cx, cy, lado, fdi).items():
        if es_estado_pieza_completo:
            color = _color(info_pieza["color"])
        else:
            estado_cara = caras_pieza.get(nombre, "sano")
            color = _color(ESTADOS_CARA.get(estado_cara, ESTADOS_CARA["sano"])["color"])
        poligono = Polygon(
            points=[coord for punto in puntos for coord in punto],
            fillColor=color, strokeColor=_color("#C6D0D6"), strokeWidth=0.4,
        )
        grupo.add(poligono)

    grupo.add(Rect(cx - RADIO, cy - RADIO, lado, lado,
                   fillColor=None, strokeColor=_color("#A9BAC4"), strokeWidth=0.7))

    if estado_pieza == "ausente":
        d = RADIO * 0.75
        grupo.add(Line(cx - d, cy - d, cx + d, cy + d, strokeColor=_color("#5A6B76"), strokeWidth=1))
        grupo.add(Line(cx - d, cy + d, cx + d, cy - d, strokeColor=_color("#5A6B76"), strokeWidth=1))

    if con_perno:
        signo = 1 if es_superior else -1     # hacia la raíz
        grupo.add(Line(cx, cy + signo * RADIO, cx, cy + signo * (RADIO + 4),
                       strokeColor=_color("#16232E"), strokeWidth=1.4))

    # Endodoncia: el conducto, de la corona hacia la raíz. Rojo si falta hacerla.
    if endodoncia and estado_pieza not in ("ausente", "implante"):
        signo = 1 if es_superior else -1
        for ancho, tono in ((2.6, "#FFFFFF"), (1.3, "#1F6FC4" if endodoncia == "hecha" else "#D23B3B")):
            grupo.add(Line(cx + RADIO * .5, cy, cx + RADIO * .5, cy + signo * (RADIO + 1.5),
                           strokeColor=_color(tono), strokeWidth=ancho))

    y_numero = cy + (NUM_OFFSET if es_superior else -NUM_OFFSET)
    grupo.add(String(cx, y_numero - 2.2, str(fdi), fontName="Helvetica", fontSize=5.4,
                     fillColor=_color("#5C6D79"), textAnchor="middle"))


def dibujar_odontograma(estados: dict, caras: dict, filas: dict) -> Drawing:
    """
    estados: {"11": {"estado": "caries", "perno": False}, ...} — igual formato
             que se le pasa al JS en la ficha del paciente.
    caras:   {"11": {"oclusal": "caries", ...}, ...}
    filas:   las piezas a dibujar (services/dientes.py)
    """
    fila_sup, fila_inf = filas["superior"], filas["inferior"]
    por_hemiarco = len(fila_sup) // 2

    ancho = _centro_x(len(fila_sup) - 1, por_hemiarco) + MARGEN_IZQ + RADIO
    alto = Y_SUPERIOR + RADIO + NUM_OFFSET + 6

    drawing = Drawing(ancho, alto)
    grupo = Group()

    x_medio = (_centro_x(por_hemiarco - 1, por_hemiarco) + _centro_x(por_hemiarco, por_hemiarco)) / 2
    grupo.add(Line(x_medio, 2, x_medio, alto - 2, strokeColor=_color("#D8E2E7"), strokeWidth=0.6))
    grupo.add(Line(MARGEN_IZQ - 6, (Y_SUPERIOR + Y_INFERIOR) / 2, ancho - MARGEN_IZQ + 6,
                   (Y_SUPERIOR + Y_INFERIOR) / 2, strokeColor=_color("#D8E2E7"), strokeWidth=0.6))

    for i, fdi in enumerate(fila_sup):
        cx = _centro_x(i, por_hemiarco)
        if fdi in filas["sin_salir"]:
            _agregar_sin_salir(grupo, fdi, cx, Y_SUPERIOR, True)
            continue
        info = estados.get(str(fdi), {})
        _agregar_pieza(grupo, fdi, cx, Y_SUPERIOR, True,
                       info.get("estado", "sano"), caras.get(str(fdi), {}), info.get("perno", False),
                       info.get("endodoncia", ""))

    for i, fdi in enumerate(fila_inf):
        cx = _centro_x(i, por_hemiarco)
        if fdi in filas["sin_salir"]:
            _agregar_sin_salir(grupo, fdi, cx, Y_INFERIOR, False)
            continue
        info = estados.get(str(fdi), {})
        _agregar_pieza(grupo, fdi, cx, Y_INFERIOR, False,
                       info.get("estado", "sano"), caras.get(str(fdi), {}), info.get("perno", False),
                       info.get("endodoncia", ""))

    drawing.add(grupo)
    return drawing


def leyenda_odontograma():
    """Lista [(color, etiqueta), ...] para pintar debajo del diagrama."""
    orden = ["sano", "caries", "obturado", "obturado_mal", "ausente",
             "corona_buena", "corona_mala", "remanente_radicular", "implante"]
    fuente = {**ESTADOS_PIEZA, **ESTADOS_CARA}
    return [*((fuente[c]["color"], fuente[c]["etiqueta"]) for c in orden),
            ("#1F6FC4", "Línea: endodoncia hecha"), ("#D23B3B", "Línea: endodoncia por hacer")]
