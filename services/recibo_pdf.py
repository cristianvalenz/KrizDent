"""Recibo interno de un pago, en media hoja (A5 apaisado)."""

import io

from reportlab.lib.pagesizes import A5, landscape
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfgen import canvas

from services.auth import datos_clinica, logo_clinica
from services.constantes import METODOS_PAGO
from services.documentos import ROTULO_CORTO
from services.filtros import fecha as texto_fecha

TINTA, GRIS, ROJO, LINEA = "#16232E", "#5C6D79", "#B93636", "#C6D0D6"


def generar_recibo_pdf(pago: dict) -> bytes:
    salida = io.BytesIO()
    ancho, alto = landscape(A5)
    c = canvas.Canvas(salida, pagesize=(ancho, alto))
    izq, der = 40, ancho - 40
    clinica, paciente = datos_clinica(), pago.get("pacientes") or {}
    numero = f"{pago.get('numero') or pago['id']:06d}"
    c.setTitle(f"Recibo {numero}")

    x, logo = izq, logo_clinica()
    if logo:
        c.drawImage(ImageReader(io.BytesIO(logo)), izq, alto - 84, width=44, height=44,
                    preserveAspectRatio=True, mask="auto")
        x += 56
    c.setFillColor(TINTA)
    c.setFont("Helvetica-Bold", 15)
    c.drawString(x, alto - 54, clinica["nombre"][:40])
    c.setFont("Helvetica", 9)
    c.setFillColor(GRIS)
    c.drawString(x, alto - 68, (clinica["direccion"] or "")[:60])
    c.drawString(x, alto - 80, " / ".join(clinica["telefonos"]))

    c.drawRightString(der, alto - 54, "Recibo interno")
    c.setFillColor(TINTA)
    c.setFont("Helvetica-Bold", 15)
    c.drawRightString(der, alto - 72, f"N.º {numero}")
    c.setStrokeColor(LINEA)
    c.line(izq, alto - 100, der, alto - 100)

    concepto = (pago.get("tratamientos") or {}).get("descripcion") or "Pago a cuenta"
    documento = paciente.get("documento")
    filas = [
        ("Fecha", texto_fecha(pago["fecha"])),
        ("Recibimos de", paciente.get("nombre") or ""),
        (ROTULO_CORTO.get(paciente.get("tipo_documento") or "dni", "Documento"), documento or "No registrado"),
        ("Por concepto de", concepto),
        ("Forma de pago", METODOS_PAGO.get(pago["metodo"], pago["metodo"])),
    ]
    y = alto - 128
    for rotulo, valor in filas:
        c.setFont("Helvetica", 10)
        c.setFillColor(GRIS)
        c.drawString(izq, y, rotulo)
        c.setFillColor(TINTA)
        for linea in simpleSplit(str(valor), "Helvetica", 10, der - izq - 110)[:2]:
            c.drawString(izq + 110, y, linea)
            y -= 13
        y -= 7

    c.line(izq, 124, der, 124)
    c.setFont("Helvetica", 11)
    c.setFillColor(GRIS)
    c.drawString(izq, 98, "Total recibido")
    c.setFillColor(TINTA)
    c.setFont("Helvetica-Bold", 20)
    c.drawString(izq + 110, 94, f"S/ {float(pago['monto']):,.2f}")
    c.line(der - 150, 78, der, 78)
    c.setFont("Helvetica", 8.5)
    c.setFillColor(GRIS)
    c.drawCentredString(der - 75, 67, "Firma o sello")
    c.drawString(izq, 34, "Documento interno de control. No es boleta ni factura y no tiene valor tributario.")

    if pago.get("anulado"):
        c.saveState()
        c.translate(ancho / 2, alto / 2)
        c.rotate(24)
        c.setFillColor(ROJO)
        c.setFillAlpha(.3)
        c.setFont("Helvetica-Bold", 78)
        c.drawCentredString(0, -20, "ANULADO")
        c.restoreState()
    c.save()
    return salida.getvalue()
