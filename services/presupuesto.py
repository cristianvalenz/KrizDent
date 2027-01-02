"""Cálculos del presupuesto: precio, rebaja, total y avance."""

from services.auth import datos_clinica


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
    """El resumen que se escribe en WhatsApp. El PDF se adjunta a mano."""
    soles = "S/ {:,.2f}".format
    lineas = [f"Hola {paciente['nombre'].split()[0]}, te enviamos tu presupuesto de {datos_clinica()['nombre']}:", ""]
    for t in r["vigentes"][:maximo]:
        precio, rebaja = precio_y_rebaja(t)
        pieza = f" (pieza {t['pieza']})" if t.get("pieza") else ""
        detalle = f" (precio {soles(precio)}, rebaja {soles(rebaja)})" if rebaja else ""
        lineas.append(f"• {t['descripcion']}{pieza}: {soles(float(t['costo']))}{detalle}")
    if len(r["vigentes"]) > maximo:
        lineas.append(f"• y {len(r['vigentes']) - maximo} más")
    lineas.append("")
    if r["rebaja"]:
        lineas += [f"Precio: {soles(r['precio'])}", f"Rebaja: {soles(r['rebaja'])}"]
    lineas.append(f"*Total: {soles(r['total'])}*")
    if r["pagado"]:
        lineas.append(f"Pagado: {soles(r['pagado'])}")
        lineas.append(f"{'Saldo a favor' if r['saldo'] < 0 else 'Falta pagar'}: {soles(abs(r['saldo']))}")
    return "\n".join(lineas + ["", "Si tienes alguna consulta, escríbenos por aquí."])
