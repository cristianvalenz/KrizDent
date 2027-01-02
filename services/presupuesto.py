"""Cálculos del presupuesto: precio, rebaja, total y avance."""

from services.auth import datos_clinica
from services.fechas import hoy


def precio_y_rebaja(t: dict) -> tuple:
    """El precio antes de la rebaja, y la rebaja. Lo antiguo no tenía rebaja."""
    final = float(t["costo"])
    precio = float(t["precio_lista"]) if t.get("precio_lista") is not None else final
    return precio, round(precio - final, 2)


def resumen(tratamientos: list, pagos: list) -> dict:
    """Totales sin contar lo cancelado ni los pagos anulados."""
    vigentes = [t for t in tratamientos if t["estado"] != "cancelado"]
    total = round(sum(float(t["costo"]) for t in vigentes), 2)
    rebaja = round(sum(precio_y_rebaja(t)[1] for t in vigentes), 2)
    pagado = round(sum(float(p["monto"]) for p in pagos if not p["anulado"]), 2)
    hechos = sum(t["estado"] == "completado" for t in vigentes)
    return {
        "vigentes": vigentes, "precio": round(total + rebaja, 2), "rebaja": rebaja, "total": total,
        "pagado": pagado, "saldo": round(total - pagado, 2),
        "hechos": hechos, "avance": round(100 * hechos / len(vigentes)) if vigentes else 0,
    }


def mensaje_presupuesto(paciente: dict, r: dict, maximo: int = 15) -> str:
    """
    El resumen que se escribe en WhatsApp: solo lo que paga el paciente. La
    rebaja y los pagos quedan para el consultorio. El PDF se adjunta a mano.
    """
    soles = "S/ {:,.2f}".format
    lineas = [f"Hola {paciente['nombre'].split()[0]}, te enviamos tu presupuesto de {datos_clinica()['nombre']}.",
              f"Fecha: {hoy():%d/%m/%Y}", ""]
    for t in r["vigentes"][:maximo]:
        pieza = f" (pieza {t['pieza']})" if t.get("pieza") else ""
        lineas.append(f"• {t['descripcion']}{pieza}: {soles(float(t['costo']))}")
    if len(r["vigentes"]) > maximo:
        lineas.append(f"• y {len(r['vigentes']) - maximo} más")
    return "\n".join(lineas + ["", f"*Total: {soles(r['total'])}*", "",
                               "Si tienes alguna consulta, escríbenos por aquí."])
