"""Recibo interno de un pago, en media hoja (A5 apaisado)."""

import io

from reportlab.lib.pagesizes import A5, landscape
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfgen import canvas

from services.auth import datos_clinica, logo_clinica
from services.constantes import METODOS_PAGO
from services.documentos import ROTULO_CORTO
from services.fechas import hoy
from services.filtros import fecha as texto_fecha

TINTA, GRIS, ROJO, LINEA = "#16232E", "#5C6D79", "#B93636", "#D8E2E7"
AZUL, CLARO, FONDO = "#1B6E8C", "#DCEBF0", "#F4F7F8"
CABECERA = 86


def _ajustado(c, texto, x, y, fuente, tamano, ancho, minimo=8):
    """Una línea que se achica, y si hace falta se recorta, para no salirse."""
    while tamano > minimo and c.stringWidth(texto, fuente, tamano) > ancho:
        tamano -= .5
    while len(texto) > 1 and c.stringWidth(texto, fuente, tamano) > ancho:
        texto = texto[:-2] + "…"
    c.setFont(fuente, tamano)
    c.drawString(x, y, texto)


def generar_recibo_pdf(pago: dict, cuenta: dict) -> bytes:
    """cuenta: el resumen de services/presupuesto.py. La rebaja no se muestra."""
    salida = io.BytesIO()
    ancho, alto = landscape(A5)
    c = canvas.Canvas(salida, pagesize=(ancho, alto))
    izq, der = 36, ancho - 36
    clinica, paciente = datos_clinica(), pago.get("pacientes") or {}
    numero = f"{pago.get('numero') or pago['id']:06d}"
    soles = "S/ {:,.2f}".format
    c.setTitle(f"Recibo {numero}")

    # Cabecera. Con logo, va sobre blanco para que se lea con cualquier color.
    c.setFillColor(AZUL)
    c.rect(0, alto - CABECERA, ancho, CABECERA, stroke=0, fill=1)
    x, logo = izq, logo_clinica()
    if logo:
        c.setFillColor("#FFFFFF")
        c.roundRect(izq, alto - 70, 54, 54, 5, stroke=0, fill=1)
        c.drawImage(ImageReader(io.BytesIO(logo)), izq + 4, alto - 66, width=46, height=46,
                    preserveAspectRatio=True, mask="auto")
        x += 68
    c.setFillColor("#FFFFFF")
    _ajustado(c, clinica["nombre"], x, alto - 40, "Helvetica-Bold", 19, der - 140 - x, 11)
    c.setFillColor(CLARO)
    _ajustado(c, clinica["direccion"] or "", x, alto - 55, "Helvetica", 9, der - 140 - x)
    _ajustado(c, " / ".join(clinica["telefonos"]), x, alto - 67, "Helvetica", 9, der - 140 - x)
    c.setFont("Helvetica", 9.5)
    c.drawRightString(der, alto - 34, "Recibo interno")
    c.setFillColor("#FFFFFF")
    c.setFont("Helvetica-Bold", 17)
    c.drawRightString(der, alto - 54, f"N.º {numero}")

    # Izquierda: de quién y por qué. Derecha: cuánto y cómo va su cuenta.
    columna, panel = 262, izq + 290
    concepto = (pago.get("tratamientos") or {}).get("descripcion") or "Pago a cuenta"
    filas = [
        ("Recibimos de", paciente.get("nombre") or "", "Helvetica-Bold", 13),
        (ROTULO_CORTO.get(paciente.get("tipo_documento") or "dni", "Documento"),
         paciente.get("documento") or "No registrado", "Helvetica", 11),
        ("Por concepto de", concepto, "Helvetica", 11),
        ("Forma de pago", METODOS_PAGO.get(pago["metodo"], pago["metodo"]), "Helvetica", 11),
        ("Fecha de pago", texto_fecha(pago["fecha"]), "Helvetica", 11),
    ]
    y = alto - CABECERA - 28
    for rotulo, valor, fuente, tamano in filas:
        c.setFont("Helvetica", 8.5)
        c.setFillColor(GRIS)
        c.drawString(izq, y, rotulo)
        c.setFillColor(TINTA)
        c.setFont(fuente, tamano)
        y -= 15
        for linea in simpleSplit(str(valor), fuente, tamano, columna)[:2]:
            c.drawString(izq, y, linea)
            y -= tamano + 2
        y -= 6

    arriba = alto - CABECERA - 18
    c.setFillColor(FONDO)
    c.roundRect(panel, arriba - 74, der - panel, 74, 5, stroke=0, fill=1)
    c.setFillColor(GRIS)
    c.setFont("Helvetica", 9.5)
    c.drawString(panel + 16, arriba - 24, "Total recibido")
    c.setFillColor(AZUL)
    _ajustado(c, soles(float(pago["monto"])), panel + 16, arriba - 54, "Helvetica-Bold", 27, der - panel - 32)

    if not pago.get("anulado") and cuenta["vigentes"]:
        y = arriba - 98
        c.setFillColor(GRIS)
        c.setFont("Helvetica", 8.5)
        c.drawString(panel, y, f"Estado de la cuenta al {texto_fecha(hoy().isoformat())}")
        y -= 20
        saldo = cuenta["saldo"]
        for rotulo, monto, fuerte in (("Costo total", cuenta["total"], False), ("Pagado", cuenta["pagado"], False),
                                      ("Saldo a favor" if saldo < 0 else "Falta pagar", abs(saldo), True)):
            c.setFillColor(TINTA)
            c.setFont("Helvetica-Bold" if fuerte else "Helvetica", 11)
            c.drawString(panel, y, rotulo)
            c.drawRightString(der, y, soles(monto))
            c.setStrokeColor(LINEA)
            if not fuerte:
                c.line(panel, y - 7, der, y - 7)
            y -= 21

    c.setStrokeColor(GRIS)
    c.line(der - 170, 64, der, 64)
    c.setFont("Helvetica", 8.5)
    c.setFillColor(GRIS)
    c.drawCentredString(der - 85, 53, "Firma o sello")
    c.setFillColor(AZUL)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(izq, 40, "Gracias por confiar en nosotros.")
    c.setFillColor(GRIS)
    c.setFont("Helvetica", 8)
    c.drawString(izq, 25, "Documento interno de control. No es boleta ni factura y no tiene valor tributario.")

    if pago.get("anulado"):
        c.saveState()
        c.translate(ancho / 2, alto / 2)
        c.rotate(24)
        c.setFillColor(ROJO)
        c.setFillAlpha(.3)
        c.setFont("Helvetica-Bold", 78)
        c.drawCentredString(0, -40, "ANULADO")
        c.restoreState()
    c.save()
    return salida.getvalue()
