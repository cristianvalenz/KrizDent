"""Presupuesto del paciente en A4, con rebajas, pagos y avance."""

import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from services.auth import datos_clinica, logo_clinica
from services.constantes import ESTADOS_TRATAMIENTO
from services.documentos import ROTULO_CORTO
from services.fechas import hoy
from services.filtros import fecha as texto_fecha
from services.presupuesto import precio_y_rebaja

TINTA, GRIS, LINEA, AZUL, FONDO = (colors.HexColor(c) for c in
                                   ("#16232E", "#5C6D79", "#C6D0D6", "#1B6E8C", "#F4F7F8"))
TEXTO = ParagraphStyle("texto", fontName="Helvetica", fontSize=9.5, leading=13, textColor=TINTA)
CHICO = ParagraphStyle("chico", parent=TEXTO, fontSize=8.5, leading=12, textColor=GRIS)
DERECHA = ParagraphStyle("derecha", parent=TEXTO, alignment=2)
ROTULO = ParagraphStyle("rotulo", parent=CHICO, alignment=2)
MARGEN, CABECERA = 42, 92


def _soles(n) -> str:
    return f"S/ {n:,.2f}"


def generar_presupuesto_pdf(paciente: dict, r: dict) -> bytes:
    clinica, logo = datos_clinica(), logo_clinica()

    def marco(c, doc):
        ancho, alto = A4
        x = MARGEN
        c.saveState()
        if logo:
            c.drawImage(ImageReader(io.BytesIO(logo)), x, alto - 78, width=44, height=44,
                        preserveAspectRatio=True, mask="auto")
            x += 56
        c.setFillColor(TINTA)
        c.setFont("Helvetica-Bold", 15)
        c.drawString(x, alto - 50, clinica["nombre"][:40])
        c.setFont("Helvetica", 9)
        c.setFillColor(GRIS)
        c.drawString(x, alto - 64, (clinica["direccion"] or "")[:60])
        c.drawString(x, alto - 76, " / ".join(clinica["telefonos"]))
        c.setFillColor(TINTA)
        c.setFont("Helvetica-Bold", 15)
        c.drawRightString(ancho - MARGEN, alto - 50, "Presupuesto")
        c.setFont("Helvetica", 9)
        c.setFillColor(GRIS)
        c.drawRightString(ancho - MARGEN, alto - 64, texto_fecha(hoy().isoformat()))
        c.setStrokeColor(LINEA)
        c.line(MARGEN, alto - CABECERA, ancho - MARGEN, alto - CABECERA)
        c.setFont("Helvetica", 8)
        c.drawString(MARGEN, 30, "No es boleta ni factura y no tiene valor tributario.")
        c.drawRightString(ancho - MARGEN, 30, f"Página {doc.page}")
        c.restoreState()

    documento = paciente.get("documento")
    datos = f"<b>{escape(paciente['nombre'])}</b>"
    if documento:
        datos += f"<br/>{ROTULO_CORTO.get(paciente.get('tipo_documento') or 'dni', 'Documento')} {escape(documento)}"
    partes = [Paragraph(datos, TEXTO), Spacer(1, 14)]

    con_rebaja = r["rebaja"] > 0
    titulos = ["Tratamiento", "Pieza", "Estado"] + (["Precio", "Rebaja"] if con_rebaja else []) + ["Total"]
    filas = [[Paragraph(t, CHICO if i < 3 else ROTULO) for i, t in enumerate(titulos)]]
    for t in r["vigentes"]:
        precio, rebaja = precio_y_rebaja(t)
        filas.append(
            [Paragraph(escape(t["descripcion"]), TEXTO), Paragraph(str(t.get("pieza") or ""), TEXTO),
             Paragraph(ESTADOS_TRATAMIENTO[t["estado"]]["etiqueta"], TEXTO)]
            + ([Paragraph(_soles(precio), DERECHA), Paragraph(f"- {_soles(rebaja)}" if rebaja else "", DERECHA)]
               if con_rebaja else [])
            + [Paragraph(_soles(float(t["costo"])), DERECHA)])
    util = A4[0] - 2 * MARGEN
    fijos = [38, 68] + ([76, 76] if con_rebaja else []) + [80]
    tabla = Table(filas, colWidths=[util - sum(fijos)] + fijos, repeatRows=1)
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), FONDO), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), .5, LINEA),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    partes += [tabla, Spacer(1, 14)]

    totales = [("Precio", _soles(r["precio"])), ("Rebaja", f"- {_soles(r['rebaja'])}")] if con_rebaja else []
    totales.append(("<b>Total</b>", f"<b>{_soles(r['total'])}</b>"))
    totales += [("Pagado", _soles(r["pagado"])),
                ("Saldo a favor" if r["saldo"] < 0 else "Falta pagar", _soles(abs(r["saldo"])))]
    cuentas = Table([[Paragraph(a, TEXTO), Paragraph(b, DERECHA)] for a, b in totales],
                    colWidths=[90, 100], hAlign="RIGHT")
    cuentas.setStyle(TableStyle([("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))

    largo = 220
    hecho = largo * r["avance"] / 100
    barra = Table([["", ""]] if 0 < hecho < largo else [[""]],
                  colWidths=[hecho, largo - hecho] if 0 < hecho < largo else [largo], rowHeights=[6], hAlign="LEFT")
    barra.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), LINEA)]
                              + ([("BACKGROUND", (0, 0), (0, 0), AZUL)] if hecho else [])))
    partes.append(KeepTogether([
        cuentas, Spacer(1, 16),
        Paragraph(f"Avance del tratamiento: {r['avance']} % ({r['hechos']} de {len(r['vigentes'])} terminados)", TEXTO),
        Spacer(1, 5), barra, Spacer(1, 20),
        Paragraph("El presupuesto puede cambiar si durante la atención se encuentra algo que no se veía en la "
                  "evaluación. Cualquier cambio se conversa antes con el paciente.", CHICO),
    ]))

    salida = io.BytesIO()
    SimpleDocTemplate(salida, pagesize=A4, leftMargin=MARGEN, rightMargin=MARGEN, topMargin=CABECERA + 14,
                      bottomMargin=54, title=f"Presupuesto de {paciente['nombre']}", author=clinica["nombre"]
                      ).build(partes, onFirstPage=marco, onLaterPages=marco)
    return salida.getvalue()
