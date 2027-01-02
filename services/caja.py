"""Cuentas de la caja diaria."""

from services.auth import sel

CERRADA = "La caja de ese día ya está cerrada. El titular puede reabrirla desde Caja."


def caja_del(fecha: str):
    filas = sel("cajas", "*").eq("fecha", fecha).limit(1).execute().data
    return filas[0] if filas else None


def esta_cerrada(fecha: str) -> bool:
    return bool((caja_del(fecha) or {}).get("cerrada"))


def resumen(fecha: str) -> dict:
    """Movimientos del día y cuánto efectivo debería haber en el cajón."""
    caja = caja_del(fecha)
    pagos = (sel("pagos", "*, pacientes(id, nombre), tratamientos(descripcion)")
             .eq("fecha", fecha).order("id").execute().data or [])
    gastos = sel("gastos", "*").eq("fecha", fecha).order("id").execute().data or []

    def por_metodo(filas):
        total = {}
        for f in filas:
            if not f["anulado"]:
                total[f["metodo"]] = round(total.get(f["metodo"], 0) + float(f["monto"]), 2)
        return total

    entradas, salidas = por_metodo(pagos), por_metodo(gastos)
    inicial = float((caja or {}).get("monto_inicial") or 0)
    return {
        "caja": caja, "pagos": pagos, "gastos": gastos,
        "entradas": entradas, "salidas": salidas, "inicial": inicial,
        "total_entradas": round(sum(entradas.values()), 2),
        "total_salidas": round(sum(salidas.values()), 2),
        "efectivo": round(inicial + entradas.get("efectivo", 0) - salidas.get("efectivo", 0), 2),
    }
