"""A quién conviene escribirle hoy, y con qué mensaje."""

from datetime import date, datetime, timedelta

from services.auth import clinica_actual, puede, sel
from services.fechas import LIMA, hoy
from services.filtros import fecha as texto_fecha
from services.filtros import hora as texto_hora
from services.filtros import hora_12
from services.whatsapp import enlace

MESES_SIN_VENIR = 6
DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")


def _cumple(nacimiento: str, anio: int):
    nac = date.fromisoformat(nacimiento)
    try:
        return nac.replace(year=anio)
    except ValueError:                      # 29 de febrero en año no bisiesto
        return date(anio, 3, 1)


def mensaje_cita(paciente: dict, fecha_hora: str) -> str:
    """El recordatorio de una cita. No dice el motivo: es un dato de salud."""
    dia = datetime.fromisoformat(fecha_hora).astimezone(LIMA)
    return "\n".join([
        f"Hola, {paciente['nombre'].split()[0]} 👋", f"Te saludamos de *{(clinica_actual() or {}).get('nombre', '')}* 🦷", "",
        "Te recordamos tu próxima cita:", f"📅 {DIAS[dia.weekday()].capitalize()} {dia:%d/%m/%Y}", f"⏰ {hora_12(fecha_hora)}", "",
        "¿Nos confirmas tu asistencia? ¡Te esperamos con gusto! 😊"])


def mensaje(motivo: str, paciente: dict, **d) -> str:
    """Textos breves, sin datos de salud: el teléfono puede verlo otra persona."""
    hola = f"Hola {paciente['nombre'].split()[0]}, te escribimos de {(clinica_actual() or {}).get('nombre', '')}. "
    return hola + {
        "control": "Ya te toca tu control. ¿Qué día te queda bien para agendarlo?",
        "saldo": "Tienes un saldo pendiente de S/ {saldo:.2f}. Si ya lo pagaste, avísanos, por favor.",
        "cumple": "¡Te deseamos un feliz cumpleaños!",
        "regreso": "Hace un tiempo que no nos visitas. ¿Te gustaría agendar una revisión?",
    }[motivo].format(**d)


def enlace_cita(cita: dict):
    """Filtro Jinja: WhatsApp con el recordatorio de una cita, o None."""
    p = cita.get("pacientes") or {}
    if not p.get("nombre") or p.get("no_contactar"):
        return None
    return enlace(p.get("telefono"), mensaje_cita(p, cita["fecha_hora"]))


def listas() -> dict:
    """Cada lista trae filas {paciente, detalle, enlace, ultimo}."""
    hoy_ = hoy()
    pacientes = {p["id"]: p for p in
                 sel("pacientes", "id, nombre, telefono, fecha_nac, no_contactar, creado_en")
                 .eq("activo", True).execute().data or []}
    citas = sel("citas", "id, paciente_id, fecha_hora, estado, motivo").order("fecha_hora").execute().data or []

    ultimo_contacto = {}
    for c in (sel("contactos", "paciente_id, motivo, creado_en")
              .gte("creado_en", (hoy_ - timedelta(days=60)).isoformat()).order("id").execute().data or []):
        ultimo_contacto[c["paciente_id"], c["motivo"]] = c["creado_en"]

    def fila(motivo, pid, detalle, texto=None, **d):
        p = pacientes[pid]
        return {"paciente": p, "detalle": detalle, "motivo": motivo,
                "ultimo": ultimo_contacto.get((pid, motivo)),
                "enlace": None if p["no_contactar"] else enlace(p["telefono"], texto or mensaje(motivo, p, **d)), **d}

    salida = {"cita": [], "control": [], "saldo": [], "cumple": [], "regreso": []}

    # Citas de hoy, mañana y pasado mañana que siguen en pie.
    con_cita, ultima_visita = set(), {}
    for c in citas:
        pid = c["paciente_id"]
        if pid not in pacientes:
            continue
        dia = datetime.fromisoformat(c["fecha_hora"]).astimezone(LIMA).date()
        if c["estado"] == "completada":
            ultima_visita[pid] = max(dia, ultima_visita.get(pid, dia))
        elif c["estado"] not in ("cancelada", "no_asistio") and dia >= hoy_:
            con_cita.add(pid)
            if dia <= hoy_ + timedelta(days=2):
                f, h = texto_fecha(c["fecha_hora"]), texto_hora(c["fecha_hora"])
                salida["cita"].append(fila("cita", pid, f"{f}, {h} · {c['motivo'] or 'Sin motivo'}",
                                           mensaje_cita(pacientes[pid], c["fecha_hora"]), cita_id=c["id"]))

    # Controles programados que ya llegaron o llegan esta semana.
    for c in (sel("controles", "*").eq("hecho", False).lte("fecha", (hoy_ + timedelta(days=7)).isoformat())
              .order("fecha").execute().data or []):
        if c["paciente_id"] in pacientes:
            salida["control"].append({**fila("control", c["paciente_id"],
                                             f"{texto_fecha(c['fecha'])} · {c['motivo']}"),
                                      "control_id": c["id"], "vencido": c["fecha"] < hoy_.isoformat()})

    # Saldos, solo para quien puede ver las cuentas.
    saldo, ve_cuenta = {}, puede("presupuestos")
    for t in sel("tratamientos", "paciente_id, costo, estado").neq("estado", "cancelado").execute().data or [] if ve_cuenta else []:
        saldo[t["paciente_id"]] = saldo.get(t["paciente_id"], 0) + float(t["costo"])
    for p in sel("pagos", "paciente_id, monto").eq("anulado", False).execute().data or [] if ve_cuenta else []:
        saldo[p["paciente_id"]] = saldo.get(p["paciente_id"], 0) - float(p["monto"])
    for pid, debe in sorted(saldo.items(), key=lambda x: -x[1]):
        if pid in pacientes and round(debe, 2) > 0:
            salida["saldo"].append(fila("saldo", pid, f"Debe S/ {debe:.2f}", saldo=debe))

    # Cumpleaños de los próximos 7 días.
    for pid, p in pacientes.items():
        if p["fecha_nac"]:
            for anio in (hoy_.year, hoy_.year + 1):
                faltan = (_cumple(p["fecha_nac"], anio) - hoy_).days
                if 0 <= faltan < 7:
                    cuando = "Hoy" if faltan == 0 else "Mañana" if faltan == 1 else f"En {faltan} días"
                    salida["cumple"].append({**fila("cumple", pid, cuando), "faltan": faltan})
    salida["cumple"].sort(key=lambda f: f["faltan"])

    # Pacientes que dejaron de venir y no tienen cita.
    for h in sel("historial", "paciente_id, fecha").execute().data or []:
        dia = date.fromisoformat(h["fecha"])
        ultima_visita[h["paciente_id"]] = max(dia, ultima_visita.get(h["paciente_id"], dia))
    limite = hoy_ - timedelta(days=MESES_SIN_VENIR * 30)
    for pid, dia in sorted(ultima_visita.items(), key=lambda x: x[1]):
        if pid in pacientes and pid not in con_cita and dia < limite:
            salida["regreso"].append(fila("regreso", pid, f"Última visita: {texto_fecha(dia.isoformat())}"))
    return salida
