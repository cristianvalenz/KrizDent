"""Cálculos de la agenda: lectura de fechas, cruces y posición de cada cita."""

from datetime import date, datetime, time, timedelta

from services.auth import sel
from services.constantes import CITAS_LIBERADAS

HORA_ABRE, HORA_CIERRA = 8, 20      # se amplía sola si hay citas fuera de ese horario


def leer_fecha(texto):
    """La fecha de '2026-03-14', o None si no es una fecha razonable."""
    try:
        dia = date.fromisoformat(texto or "")
    except ValueError:
        return None
    return dia if 1900 < dia.year < 2200 else None


def leer_inicio(texto):
    """La hora de '2026-03-14T09:30' tal como se escribió, o None si no sirve."""
    try:
        cuando = datetime.fromisoformat((texto or "")[:16])
    except ValueError:
        return None
    return cuando if 1900 < cuando.year < 2200 else None


def _tramo(cita: dict):
    inicio = leer_inicio(cita["fecha_hora"])
    return inicio, inicio + timedelta(minutes=cita["duracion_min"] or 30)


def buscar_choques(inicio, duracion, paciente_id, profesional_id, cita_id=None) -> list:
    """
    Citas que ocupan esa misma hora: del mismo profesional o del mismo
    paciente. Una cita sin profesional asignado se cruza con cualquiera.
    """
    fin = inicio + timedelta(minutes=duracion)
    vecinas = (
        sel("citas", "*, pacientes(id, nombre), profesionales(id, nombre)")
        .gte("fecha_hora", (inicio - timedelta(hours=10)).isoformat())
        .lt("fecha_hora", fin.isoformat())
        .order("fecha_hora").execute().data or []
    )
    choques = []
    for c in vecinas:
        desde, hasta = _tramo(c)
        if c["id"] == cita_id or c["estado"] in CITAS_LIBERADAS or not (desde < fin and hasta > inicio):
            continue
        if (c["paciente_id"] == paciente_id or not profesional_id or not c["profesional_id"]
                or c["profesional_id"] == profesional_id):
            choques.append(c)
    return choques


def armar_agenda(citas: list, dias: list) -> dict:
    """
    Coloca cada cita en su día. Las medidas van en medias horas desde la
    primera fila; las que coinciden se reparten el ancho de la columna.
    """
    abre, cierra = HORA_ABRE, HORA_CIERRA
    por_dia = {d: [] for d in dias}
    for c in citas:
        inicio, fin = _tramo(c)
        if inicio.date() not in por_dia:
            continue
        medianoche = datetime.combine(inicio.date() + timedelta(days=1), time())
        fin = min(fin, medianoche)
        abre = min(abre, inicio.hour)
        cierra = max(cierra, 24 if fin == medianoche else fin.hour + (fin.minute > 0))
        por_dia[inicio.date()].append({"cita": c, "inicio": inicio, "fin": fin})

    for dia, bloques in por_dia.items():
        base = datetime.combine(dia, time(abre))
        grupo, termina = [], None
        for b in sorted(bloques, key=lambda b: (b["inicio"], b["cita"]["id"])):
            b["arriba"] = (b["inicio"] - base).total_seconds() / 1800
            b["alto"] = max((b["fin"] - b["inicio"]).total_seconds() / 1800, .7)
            visible = base + timedelta(minutes=30 * (b["arriba"] + b["alto"]))
            if termina is None or b["inicio"] >= termina:
                _repartir(grupo)
                grupo, termina = [], visible
            usados = {g["carril"] for g in grupo if g["visible"] > b["inicio"]}
            b["carril"] = next(n for n in range(len(grupo) + 1) if n not in usados)
            b["visible"] = visible
            termina = max(termina, visible)
            grupo.append(b)
        _repartir(grupo)
    return {"bloques": por_dia, "abre": abre, "cierra": cierra}


def _repartir(grupo: list) -> None:
    for b in grupo:
        b["carriles"] = max(g["carril"] for g in grupo) + 1
