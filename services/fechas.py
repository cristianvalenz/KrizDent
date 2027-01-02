"""
La fecha y la hora del consultorio, sin importar dónde esté el servidor.

Un servidor suele ir en hora universal: después de las 7 p. m. de Lima ya es
«mañana» para él, y los pagos y el panel quedarían en el día equivocado.
"""

from datetime import date, datetime, timedelta, timezone

# Perú no usa horario de verano, así que la diferencia es siempre la misma.
LIMA = timezone(timedelta(hours=-5), "America/Lima")


def ahora() -> datetime:
    return datetime.now(LIMA)


def hoy() -> date:
    return ahora().date()
