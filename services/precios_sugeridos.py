"""
Precios de ejemplo para empezar el catálogo, en soles. No son una tarifa
oficial: cada clínica los cambia por los suyos.

De dónde salen (consultado el 2027-01-01):
- «Perú, abril 2026»: cuantomecuesta.com/pe/dentista y /pe/endodoncia, que
  publican rangos de clínicas de Lima y provincias. Se tomó el punto medio,
  redondeado a la decena.
- «una clínica de Tacna, 2020»: tarifa publicada en cmactacna.com.pe. Es
  antigua, así que probablemente quede corta.
"""

_2026, _2020 = "Perú, abril 2026", "una clínica de Tacna, 2020"

CATEGORIAS_PRECIO = {
    "diagnostico": "Diagnóstico y prevención",
    "restauracion": "Restauraciones",
    "endodoncia": "Endodoncia",
    "cirugia": "Cirugía e implantes",
    "periodoncia": "Periodoncia",
    "protesis": "Coronas y prótesis",
    "ortodoncia": "Ortodoncia",
    "estetica": "Estética",
    "otros": "Otros",
}

# (categoría, tratamiento, precio, referencia)
PRECIOS_SUGERIDOS = [
    ("diagnostico", "Consulta y diagnóstico", 80, f"S/ 40 a 120 ({_2026})"),
    ("diagnostico", "Radiografía periapical", 20, f"S/ 20 ({_2020})"),
    ("diagnostico", "Radiografía panorámica", 90, f"S/ 60 a 120 ({_2026})"),
    ("diagnostico", "Limpieza dental (profilaxis)", 120, f"S/ 80 a 150 ({_2026})"),
    ("diagnostico", "Aplicación de flúor en gel", 100, f"S/ 100 ({_2020})"),
    ("diagnostico", "Sellante, por pieza", 30, f"S/ 30 ({_2020})"),
    ("restauracion", "Curación con resina", 180, f"S/ 100 a 250 ({_2026})"),
    ("restauracion", "Incrustación de porcelana", 375, f"S/ 375 ({_2020})"),
    ("endodoncia", "Endodoncia de incisivo", 420, f"S/ 350 a 490 ({_2026})"),
    ("endodoncia", "Endodoncia de premolar", 660, f"S/ 550 a 770 ({_2026})"),
    ("endodoncia", "Endodoncia de molar", 960, f"S/ 800 a 1120 ({_2026})"),
    ("endodoncia", "Perno de fibra de vidrio", 200, f"S/ 200 ({_2020})"),
    ("cirugia", "Extracción simple", 140, f"S/ 80 a 200 ({_2026})"),
    ("cirugia", "Extracción de muela del juicio", 350, f"S/ 200 a 500 ({_2026})"),
    ("cirugia", "Implante dental", 3500, f"Desde S/ 3500 ({_2026})"),
    ("periodoncia", "Raspaje y curetaje", 300, f"S/ 300 ({_2020})"),
    ("protesis", "Corona de porcelana", 750, f"S/ 600 a 900 ({_2026})"),
    ("protesis", "Corona de zirconio", 1600, f"S/ 1200 a 2000 ({_2026})"),
    ("protesis", "Prótesis parcial acrílica", 550, f"S/ 550 ({_2020})"),
    ("protesis", "Prótesis parcial metálica", 650, f"S/ 650 ({_2020})"),
    ("protesis", "Prótesis total superior e inferior", 1300, f"S/ 1300 ({_2020})"),
    ("ortodoncia", "Ortodoncia con brackets metálicos", 4000, f"S/ 3000 a 5000 ({_2026})"),
    ("ortodoncia", "Ortodoncia con brackets estéticos", 5000, f"S/ 4000 a 6000 ({_2026})"),
    ("estetica", "Blanqueamiento dental", 550, f"S/ 300 a 800 ({_2026})"),
    ("estetica", "Carilla de resina", 200, f"S/ 200 ({_2020})"),
]


def filas_sugeridas() -> list:
    return [{"categoria": c, "nombre": n, "precio": p, "referencia": r, "sugerido": True}
            for c, n, p, r in PRECIOS_SUGERIDOS]
