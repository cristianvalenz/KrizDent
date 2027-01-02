"""Lectura de importes escritos en un formulario."""

from decimal import Decimal, InvalidOperation


def leer_monto(texto, permite_cero: bool = False):
    """
    El importe con dos decimales, o None si no sirve. Acepta coma decimal y
    rechaza «nan» e «infinity», que para Python también son números.
    """
    try:
        monto = Decimal(str(texto or "").strip().replace(",", ".")).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None
    if not monto.is_finite() or monto >= 10 ** 8 or monto < 0 or (monto == 0 and not permite_cero):
        return None
    return float(monto)
