"""
Datos de un periodontograma: qué se acepta, qué piezas lleva y qué dicen sus medidas.

Cada pieza tiene 2 caras de 3 sitios, guardados en el orden en que se ven en la
pantalla (de izquierda a derecha). «margen» es la retracción de la encía en mm:
positiva si dejó raíz a la vista, negativa si cubre parte de la corona.
"""

from services.dientes import PIEZAS_VALIDAS, filas

CARAS = ("vestibular", "palatina")
SITIOS = (0, 1, 2)
MARCAS = ("sangrado", "supuracion", "placa")
LIMITES = {"margen": (-9, 15), "sondaje": (1, 15)}      # mm


def _entero(valor, desde: int, hasta: int):
    return valor if type(valor) is int and desde <= valor <= hasta else None


def _texto(valor, largo: int) -> str:
    return str(valor or "").strip()[:largo] if isinstance(valor, (str, int)) else ""


def _lista(origen: dict, campo: str) -> list:
    valores = origen.get(campo)
    return (valores if isinstance(valores, list) else []) + [None] * 3


def _cara(origen) -> dict:
    origen = origen if isinstance(origen, dict) else {}
    cara = {"furca": _texto(origen.get("furca"), 3), "anchura": _entero(origen.get("anchura"), 0, 20)}
    for campo in MARCAS:
        cara[campo] = [_lista(origen, campo)[i] is True for i in SITIOS]
    for campo, limite in LIMITES.items():
        cara[campo] = [_entero(_lista(origen, campo)[i], *limite) for i in SITIOS]
    return cara


def _pieza(origen) -> dict:
    origen = origen if isinstance(origen, dict) else {}
    return {"ausencia": origen.get("ausencia") is True, "implante": origen.get("implante") is True,
            "movilidad": _texto(origen.get("movilidad"), 3), "pronostico": _texto(origen.get("pronostico"), 20),
            **{cara: _cara(origen.get(cara)) for cara in CARAS}}


VACIA = _pieza({})


def limpiar(crudo, filas_: dict) -> dict:
    """Solo piezas del examen y valores posibles; las piezas sin nada no se guardan."""
    crudo = crudo if isinstance(crudo, dict) else {}
    datos = {str(fdi): _pieza(crudo.get(str(fdi))) for fdi in medibles(filas_)}
    return {"_filas": filas_, **{fdi: p for fdi, p in datos.items() if p != VACIA}}


def medibles(filas_: dict) -> list:
    return [p for p in (*filas_["superior"], *filas_["inferior"]) if p not in filas_["sin_salir"]]


def filas_de(datos: dict, paciente: dict) -> dict:
    """
    Las piezas que tenía el paciente el día del examen. Se guardan con él, porque
    un niño cambia de dientes. Los exámenes anteriores a eso se deducen.
    """
    if (datos or {}).get("_filas"):
        return datos["_filas"]
    de_hoy, guardadas = filas(paciente), {int(p) for p in datos or {} if p.isdecimal() and int(p) in PIEZAS_VALIDAS}
    if guardadas <= set(medibles(de_hoy)):
        return de_hoy
    return filas({"tipo_paciente": "nino" if min(guardadas) > 50 else "adulto"})


def resumen(datos: dict, filas_: dict) -> dict:
    """
    Los índices del examen. Placa y sangrado van sobre todos los sitios de las
    piezas presentes; el nivel de inserción es profundidad más retracción.
    static/js/periodontograma.js calcula lo mismo mientras se llena.
    """
    sitios = medidos = placa = sangrado = supuracion = medias = profundas = 0
    sondajes, niveles, con_bolsa = [], [], []
    for fdi in medibles(filas_):
        pieza = (datos or {}).get(str(fdi)) or VACIA
        if pieza.get("ausencia"):
            continue
        sitios += 6
        peor = 0
        for cara in CARAS:
            c = pieza.get(cara) or VACIA[cara]
            placa += sum(map(bool, _lista(c, "placa")))
            sangrado += sum(map(bool, _lista(c, "sangrado")))
            supuracion += sum(map(bool, _lista(c, "supuracion")))
            for i in SITIOS:
                mm = _lista(c, "sondaje")[i]
                if mm is None:
                    continue
                medidos += 1
                sondajes.append(mm)
                niveles.append(mm + (_lista(c, "margen")[i] or 0))
                medias += 4 <= mm <= 5
                profundas += mm >= 6
                peor = max(peor, mm)
        if peor >= 4:
            con_bolsa.append(fdi)
    porcentaje = lambda n: round(n / sitios * 100, 2) if sitios else 0
    promedio = lambda xs: round(sum(xs) / len(xs), 2) if xs else 0
    return {"indice_placa": porcentaje(placa), "indice_sangrado": porcentaje(sangrado),
            "sitios_supuracion": supuracion, "media_sondaje": promedio(sondajes), "media_nic": promedio(niveles),
            "sitios": sitios, "medidos": medidos, "bolsas_medias": medias, "bolsas_profundas": profundas,
            "con_bolsa": con_bolsa}


GUARDADOS = ("indice_placa", "indice_sangrado", "sitios_supuracion", "media_sondaje", "media_nic")
