"""
Ficha médica: qué se pregunta, qué se acepta y qué hay que avisar antes de atender.

Los avisos recuerdan lo que el paciente contó; la decisión siempre es del
odontólogo. Los límites de presión son los de la ADA y la U. de Michigan para
atención dental de adultos: 140/90, 160/100 y 180/110.
"""

import re
from datetime import date, datetime, timedelta

from services.auth import sel
from services.fechas import LIMA, ahora, hoy
from services.preguntas_medicas import ALTO, CUIDADO, GRUPOS, PREGUNTAS, SOLO_ADULTOS

MESES_VIGENTE = 6           # después se pide confirmar que todo sigue igual
DIAS_PRESION = 90           # una medida más antigua ya no dice cómo está hoy
TEXTOS = {"medicinas": 1000, "otras": 500, "emergencia_nombre": 80, "emergencia_telefono": 30}

# Para revisar una receta mientras se escribe.
PENICILINAS = "penicilina amoxicilina ampicilina dicloxacilina oxacilina augmentin amoxiclav amoxil bencilpenicilina sultamicilina".split()
CEFALOSPORINAS = "cefalexina cefadroxilo cefuroxima ceftriaxona cefixima cefazolina".split()
AINES = ("aspirina ibuprofeno naproxeno ketorolaco diclofenaco ketoprofeno meloxicam piroxicam celecoxib "
         "etoricoxib nimesulida dexketoprofeno clonixinato acetilsalicilico aine aines").split()
SULFAS = "sulfa sulfas sulfametoxazol cotrimoxazol bactrim".split()
FAMILIAS = [("penicilina", PENICILINAS, PENICILINAS + CEFALOSPORINAS), ("antiinflamatorio", AINES, AINES), ("sulfa", SULFAS, SULFAS)]


def grupos_para(paciente: dict) -> list:
    """A un niño no se le pregunta si fuma ni si está embarazada."""
    nino = paciente.get("tipo_paciente") in ("nino", "mixta")
    grupos = [(titulo, [p for p in lista if not (nino and p[0] in SOLO_ADULTOS)]) for titulo, lista in GRUPOS]
    return [g for g in grupos if g[1]]


def _simple(texto) -> str:
    return (texto or "").lower().translate(str.maketrans("áéíóúü", "aeiouu"))


def leer_formulario(form, paciente: dict) -> dict:
    """Solo entra lo que se pregunta. Una pregunta sin tocar queda sin respuesta."""
    datos = {"respuestas": {}, "detalles": {}}
    for _, lista in grupos_para(paciente):
        for clave, *_ in lista:
            if form.get(clave) in ("si", "no"):
                datos["respuestas"][clave] = form[clave]
                detalle = (form.get(f"{clave}_detalle") or "").strip()[:200]
                if form[clave] == "si" and detalle:
                    datos["detalles"][clave] = detalle
    for pregunta, campo in (("toma_medicinas", "medicinas"), ("tiene_otras", "otras")):
        if form.get(pregunta) in ("si", "no"):
            datos[pregunta] = form[pregunta]
        if form.get(pregunta) != "si":
            datos[campo] = None
    for campo, largo in TEXTOS.items():
        datos.setdefault(campo, (form.get(campo) or "").strip()[:largo] or None)
    if form.get("tiene_alergias") in ("si", "no"):
        datos["alergias_preguntadas"] = True
    return datos


def sin_responder(datos: dict, paciente: dict) -> int:
    claves = [p[0] for _, lista in grupos_para(paciente) for p in lista]
    return (sum(c not in datos.get("respuestas", {}) for c in claves)
            + sum(c not in datos for c in ("toma_medicinas", "tiene_otras", "alergias_preguntadas")))


def es_menor(paciente: dict) -> bool:
    if paciente.get("fecha_nac"):
        nac, h = date.fromisoformat(paciente["fecha_nac"]), hoy()
        return h.year - nac.year - ((h.month, h.day) < (nac.month, nac.day)) < 18
    return paciente.get("tipo_paciente") in ("nino", "mixta")


def leer_presion(form):
    """(datos, error). Rechaza lo que no puede ser una presión."""
    def numero(clave):
        texto = (form.get(clave) or "").strip()
        return int(texto) if re.fullmatch(r"[0-9]{1,3}", texto) else None
    sis, dia, pulso = numero("sistolica"), numero("diastolica"), numero("pulso")
    if sis is None or dia is None or not (50 <= sis <= 280 and 30 <= dia <= 180 and dia < sis):
        return None, "Revisa la presión: primero va el número mayor, por ejemplo 120 y 80."
    if (form.get("pulso") or "").strip() and not (pulso and 30 <= pulso <= 250):
        return None, "Revisa el pulso: suele estar entre 50 y 100."
    return {"sistolica": sis, "diastolica": dia, "pulso": pulso}, None


def leer_nivel(presion: dict, paciente: dict):
    """(nivel, nombre, qué hacer). En menores no hay un límite único: solo se anota."""
    if es_menor(paciente):
        return None, "Registrada", ""
    s, d = presion["sistolica"], presion["diastolica"]
    if s >= 180 or d >= 110:
        return ALTO, "Presión muy alta", "No hacer un tratamiento que pueda esperar. Necesita atención médica."
    if s >= 160 or d >= 100:
        return ALTO, "Presión alta", "Volver a medir en unos minutos. Si sigue igual, postergar y derivar a su médico."
    if s >= 140 or d >= 90:
        return CUIDADO, "Presión algo elevada", "Volver a medir y recomendarle un control médico."
    if s < 90 or d < 60:
        return CUIDADO, "Presión baja", "Preguntar si se siente bien y levantarlo del sillón despacio."
    return None, "Normal", ""


def _armar(paciente: dict, ficha, presion) -> dict:
    datos = (ficha or {}).get("datos") or {}
    avisos = []
    if paciente.get("alergias"):
        avisos.append({"clave": "alergias", "nivel": ALTO, "titulo": f"Alergia: {paciente['alergias']}", "nota": ""})
    if presion and datetime.fromisoformat(presion["creado_en"]) >= ahora() - timedelta(days=DIAS_PRESION):
        nivel, nombre, nota = leer_nivel(presion, paciente)
        if nivel:
            cuando = datetime.fromisoformat(presion["creado_en"]).astimezone(LIMA)
            avisos.append({"clave": "presion", "nivel": nivel, "nota": nota,
                           "titulo": f"{nombre}: {presion['sistolica']}/{presion['diastolica']} el {cuando:%d/%m/%Y}"})
    for clave, respuesta in datos.get("respuestas", {}).items():
        if respuesta == "si" and clave in PREGUNTAS:
            _, _, _, titulo, nota, nivel = PREGUNTAS[clave]
            detalle = datos.get("detalles", {}).get(clave)
            avisos.append({"clave": clave, "nivel": nivel, "titulo": f"{titulo} ({detalle})" if detalle else titulo, "nota": nota})
    if datos.get("otras"):
        avisos.append({"clave": "otras", "nivel": CUIDADO, "titulo": datos["otras"], "nota": ""})
    avisos.sort(key=lambda a: a["nivel"] != ALTO)          # estable: respeta el orden de las preguntas

    if not ficha:
        estado = "falta"
    elif sin_responder(datos, paciente):
        estado = "incompleta"
    elif datetime.fromisoformat(ficha["actualizado_en"]) < ahora() - timedelta(days=MESES_VIGENTE * 30):
        estado = "antigua"
    else:
        estado = "al_dia"
    return {"avisos": avisos, "altos": sum(a["nivel"] == ALTO for a in avisos), "estado": estado,
            "datos": datos, "medicinas": datos.get("medicinas"), "presion": presion,
            "actualizado_en": (ficha or {}).get("actualizado_en"),
            "pendientes": sin_responder(datos, paciente)}


def resumenes(ids) -> dict:
    """{paciente_id: resumen} para varios pacientes en tres consultas: agenda, lista y panel."""
    ids = sorted({i for i in ids if i})
    if not ids:
        return {}
    fichas = {f["paciente_id"]: f for f in sel("fichas_medicas", "*").in_("paciente_id", ids).execute().data or []}
    presiones = {}
    for p in (sel("presiones", "*").in_("paciente_id", ids)
              .gte("creado_en", (ahora() - timedelta(days=DIAS_PRESION)).isoformat()).order("id").execute().data or []):
        presiones[p["paciente_id"]] = p
    pacientes = sel("pacientes", "id, alergias, tipo_paciente, fecha_nac").in_("id", ids).execute().data or []
    return {p["id"]: _armar(p, fichas.get(p["id"]), presiones.get(p["id"])) for p in pacientes}


def resumen(paciente_id: int) -> dict:
    return resumenes([paciente_id])[paciente_id]


def reglas_receta(paciente: dict, r: dict) -> list:
    """[{palabras, aviso}] para avisar mientras se escribe la receta."""
    reglas, alergias = [], _simple(paciente.get("alergias"))
    palabras_alergia = set(re.findall(r"[a-z]{4,}", alergias))
    for nombre, disparan, evitar in FAMILIAS:
        if nombre in alergias or palabras_alergia & set(disparan):
            reglas.append({"palabras": evitar, "aviso": f"Es alérgico(a) a {paciente['alergias']}. Revisa si puede tomar"})
    cubiertas = {p for regla in reglas for p in regla["palabras"]}
    sueltas = sorted(palabras_alergia - cubiertas - {"alergia", "alergico", "alergica", "latex", "polvo"})
    if sueltas:
        reglas.append({"palabras": sueltas, "aviso": f"Es alérgico(a) a {paciente['alergias']}. Revisa si puede tomar"})
    claves = {a["clave"] for a in r["avisos"]}
    if claves & {"anticoagulante", "coagulacion"}:
        reglas.append({"palabras": AINES, "aviso": "Toma medicinas para la sangre o sangra mucho, y este antiinflamatorio aumenta el sangrado:"})
    if "rinon" in claves:
        reglas.append({"palabras": AINES, "aviso": "Tiene una enfermedad del riñón, y este antiinflamatorio puede dañarlo más:"})
    if "embarazo" in claves:
        reglas.append({"palabras": AINES + ["doxiciclina", "tetraciclina", "minociclina"],
                       "aviso": "Está o podría estar embarazada. Revisa si puede tomar"})
    return reglas
