"""Cálculos del presupuesto: precio, rebaja, total y avance."""

from datetime import date

from services.auth import datos_clinica
from services.constantes import METODOS_PAGO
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


def soles(n) -> str:
    return f"S/ {float(n):,.2f}".removesuffix(".00")


def mensaje_recibo(paciente: dict, pago: dict, saldo: float) -> str:
    """El aviso de un pago recibido. El recibo en PDF se adjunta a mano."""
    lineas = [
        f"Hola, {paciente['nombre'].split()[0]} 👋", f"Te saludamos de *{datos_clinica()['nombre']}* 🦷", "",
        "🧾 *Recibimos tu pago*",
        f"Recibo interno N.º {pago.get('numero') or pago['id']:06d}",
        f"✅ {(pago.get('tratamientos') or {}).get('descripcion') or 'Pago a cuenta'}", "",
        f"💰 *Monto recibido: {soles(pago['monto'])}*",
        f"💳 Forma de pago: {METODOS_PAGO.get(pago['metodo'], pago['metodo'])}",
        f"📅 Fecha: {date.fromisoformat(pago['fecha'][:10]):%d/%m/%Y}",
    ]
    if saldo > 0:
        lineas.append(f"📌 Saldo pendiente: {soles(saldo)}")
    return "\n".join(lineas + [
        "", "Si tienes alguna consulta, escríbenos y con gusto te ayudamos. ¡Gracias por tu pago y por "
        "confiar en nosotros, que tengas un lindo día! 😊"])


def mensaje_presupuesto(paciente: dict, r: dict, maximo: int = 15) -> str:
    """
    El resumen que se escribe en WhatsApp: solo lo que paga el paciente. La
    rebaja y los pagos quedan para el consultorio. El PDF se adjunta a mano.
    """
    lineas = [f"Hola, {paciente['nombre'].split()[0]} 👋", f"Te saludamos de *{datos_clinica()['nombre']}* 🦷", "",
              "📋 *Tu presupuesto*"]
    for t in r["vigentes"][:maximo]:
        pieza = f" (pieza {t['pieza']})" if t.get("pieza") else ""
        lineas.append(f"✅ {t['descripcion']}{pieza}: {soles(float(t['costo']))}")
    if len(r["vigentes"]) > maximo:
        lineas.append(f"Y {len(r['vigentes']) - maximo} tratamientos más")
    return "\n".join(lineas + [
        "", f"💰 *Total: {soles(r['total'])}*", f"📅 Fecha: {hoy():%d/%m/%Y}", "",
        "Si tienes alguna consulta, escríbenos y con gusto te ayudamos. ¡Gracias por confiar en nosotros, "
        "será un placer cuidar tu sonrisa! 😊"])
