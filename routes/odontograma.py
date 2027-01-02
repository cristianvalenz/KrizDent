"""
API del odontograma.

El diagrama se dibuja en el navegador (static/js/odontograma.js) y cada clic
manda un POST con la pieza y su nuevo estado. Se responde JSON, no HTML,
para que la página no se recargue mientras el odontólogo marca piezas.

Hay dos niveles de estado:
  - Pieza completa (tabla "odontograma"): sano, ausente, corona, implante.
  - Por cara (tabla "odontograma_caras"): sano, caries, obturado — una
    caries u obturación se documenta en la cara donde está, no en toda
    la pieza.
"""

from flask import Blueprint, abort, jsonify, request

from services.constantes import (ARCADAS, CARAS_PIEZA, ENDODONCIA, ESTADOS_CARA,
                                  ESTADOS_ORTODONCIA, ESTADOS_PIEZA,
                                  ESTADOS_TRATAMIENTO, TIPOS_ORTODONCIA)
from services.dientes import (PIEZAS_VALIDAS, antes_y_despues, filas, fotos, hallazgos,
                              historia, leer, permanentes)
from services.fechas import hoy
from services.auth import dele, ins, puede, requiere_titular, sel, upd, ups


bp = Blueprint("odontograma", __name__, url_prefix="/odontograma")


@bp.route("/<int:paciente_id>", methods=["GET"])
def obtener(paciente_id):
    """Devuelve {"11": {"estado": "caries", "perno": false, "endodoncia": ""}, ...}."""
    return jsonify(leer(paciente_id)[0])


@bp.route("/<int:paciente_id>/pieza/<int:pieza>", methods=["GET"])
def ver_pieza(paciente_id, pieza):
    """Todo lo de un diente: hallazgos con precio sugerido, tratamientos y cambios."""
    if pieza not in PIEZAS_VALIDAS:
        abort(404)
    paciente = sel("pacientes", "*").eq("id", paciente_id).limit(1).execute().data
    if not paciente:
        abort(404)
    piezas, caras = leer(paciente_id)
    clave = str(pieza)
    precios = (sel("precios", "nombre, precio").eq("activo", True).execute().data or []
               ) if puede("presupuestos") else []
    tratamientos = (sel("tratamientos", "descripcion, costo, fecha, estado")
                    .eq("paciente_id", paciente_id).eq("pieza", pieza)
                    .order("fecha", desc=True).order("id", desc=True).execute().data or []
                    ) if puede("presupuestos") else []
    return jsonify({
        "hallazgos": hallazgos({clave: piezas.get(clave, {})}, {clave: caras.get(clave, {})},
                               precios, solo_pendientes=False),
        "tratamientos": [{"descripcion": t["descripcion"], "costo": float(t["costo"]), "fecha": str(t["fecha"]),
                          "estado": ESTADOS_TRATAMIENTO[t["estado"]]} for t in tratamientos],
        "historia": historia(paciente_id, pieza),
        "fotos": fotos(paciente_id, pieza),
        "comparar": antes_y_despues(paciente[0], pieza),
    })


@bp.route("/<int:paciente_id>", methods=["POST"])
def guardar(paciente_id):
    """
    Guarda el estado de una pieza completa. Body JSON: {"pieza": 36, "estado": "ausente"}

    Usa upsert sobre la restricción unique(paciente_id, pieza): si la pieza ya
    tenía un registro lo actualiza, y si no, lo crea. Una sola llamada a la BD.
    """
    datos = request.get_json(silent=True) or {}

    try:
        pieza = int(datos.get("pieza"))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Pieza inválida."}), 400

    estado = datos.get("estado")

    if pieza not in PIEZAS_VALIDAS:
        return jsonify({"ok": False, "error": f"La pieza {pieza} no existe en notación FDI."}), 400
    if estado not in ESTADOS_PIEZA:
        return jsonify({"ok": False, "error": f"El estado «{estado}» no está permitido."}), 400

    ups("odontograma", 
        {"paciente_id": paciente_id, "pieza": pieza, "estado": estado},
        on_conflict="paciente_id,pieza",
    ).execute()

    return jsonify({"ok": True, "pieza": pieza, "estado": estado})


@bp.route("/<int:paciente_id>/perno", methods=["POST"])
def guardar_perno(paciente_id):
    """
    Marca o desmarca el perno de una pieza. Body JSON: {"pieza": 36, "perno": true}

    Es independiente del "estado": una pieza puede tener perno sin corona
    (a la espera de una) o corona sin perno.
    """
    datos = request.get_json(silent=True) or {}

    try:
        pieza = int(datos.get("pieza"))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Pieza inválida."}), 400

    if pieza not in PIEZAS_VALIDAS:
        return jsonify({"ok": False, "error": f"La pieza {pieza} no existe en notación FDI."}), 400

    perno = bool(datos.get("perno"))

    existente = (
        sel("odontograma", "estado").eq("paciente_id", paciente_id)
        .eq("pieza", pieza).limit(1).execute().data
    )
    estado_actual = existente[0]["estado"] if existente else "sano"

    ups("odontograma", 
        {"paciente_id": paciente_id, "pieza": pieza, "estado": estado_actual, "con_perno": perno},
        on_conflict="paciente_id,pieza",
    ).execute()

    return jsonify({"ok": True, "pieza": pieza, "perno": perno})


@bp.route("/<int:paciente_id>/endodoncia", methods=["POST"])
def guardar_endodoncia(paciente_id):
    """Body JSON: {"pieza": 36, "endodoncia": "pendiente" | "hecha" | ""}"""
    datos = request.get_json(silent=True) or {}
    pieza, valor = datos.get("pieza"), datos.get("endodoncia")
    if pieza not in PIEZAS_VALIDAS or valor not in ("", *ENDODONCIA):
        return jsonify({"ok": False, "error": "Pieza o endodoncia inválida."}), 400

    existente = (sel("odontograma", "estado").eq("paciente_id", paciente_id)
                 .eq("pieza", pieza).limit(1).execute().data)
    ups("odontograma",
        {"paciente_id": paciente_id, "pieza": pieza, "endodoncia": valor,
         "estado": existente[0]["estado"] if existente else "sano"},
        on_conflict="paciente_id,pieza").execute()
    return jsonify({"ok": True, "pieza": pieza, "endodoncia": valor})


@bp.route("/<int:paciente_id>/recambio", methods=["POST"])
def guardar_recambio(paciente_id):
    """
    Dentición mixta: dice si en un lugar ya salió el permanente.
    Body JSON: {"pieza": 55 o 15, "salio": true}. Devuelve las filas nuevas.
    """
    datos = request.get_json(silent=True) or {}
    pieza, salio = datos.get("pieza"), datos.get("salio")
    if pieza not in PIEZAS_VALIDAS or pieza < 51 and pieza % 10 == 8 or not isinstance(salio, bool):
        return jsonify({"ok": False, "error": "Pieza inválida."}), 400
    paciente = sel("pacientes", "*").eq("id", paciente_id).limit(1).execute().data
    if not paciente:
        abort(404)
    paciente = paciente[0]
    if paciente["tipo_paciente"] != "mixta":
        return jsonify({"ok": False, "error": "El paciente no está en recambio."}), 400

    permanente = pieza - 40 if pieza >= 51 else pieza
    lista = {*permanentes(paciente)} - {permanente} | ({permanente} if salio else set())
    paciente["permanentes"] = sorted(lista)
    upd("pacientes", {"permanentes": paciente["permanentes"]}).eq("id", paciente_id).execute()
    return jsonify({"ok": True, "filas": filas(paciente)})


@bp.route("/<int:paciente_id>/caras", methods=["GET"])
def obtener_caras(paciente_id):
    """Devuelve {"36": {"oclusal": "caries", "mesial": "obturado"}, ...}."""
    return jsonify(leer(paciente_id)[1])


@bp.route("/<int:paciente_id>/cara", methods=["POST"])
def guardar_cara(paciente_id):
    """
    Guarda el estado de una cara. Body JSON: {"pieza": 36, "cara": "oclusal", "estado": "caries"}
    """
    datos = request.get_json(silent=True) or {}

    try:
        pieza = int(datos.get("pieza"))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Pieza inválida."}), 400

    cara = datos.get("cara")
    estado = datos.get("estado")

    if pieza not in PIEZAS_VALIDAS:
        return jsonify({"ok": False, "error": f"La pieza {pieza} no existe en notación FDI."}), 400
    if cara not in CARAS_PIEZA:
        return jsonify({"ok": False, "error": f"La cara «{cara}» no existe."}), 400
    if estado not in ESTADOS_CARA:
        return jsonify({"ok": False, "error": f"El estado «{estado}» no está permitido en una cara."}), 400

    ups("odontograma_caras", 
        {"paciente_id": paciente_id, "pieza": pieza, "cara": cara, "estado": estado},
        on_conflict="paciente_id,pieza,cara",
    ).execute()

    return jsonify({"ok": True, "pieza": pieza, "cara": cara, "estado": estado})


@bp.route("/<int:paciente_id>/reiniciar", methods=["POST"])
@requiere_titular
def reiniciar(paciente_id):
    """Deja todas las piezas y caras en 'sano' borrando los registros del paciente."""
    dele("odontograma").eq("paciente_id", paciente_id).execute()
    dele("odontograma_caras").eq("paciente_id", paciente_id).execute()
    return jsonify({"ok": True})


@bp.route("/<int:paciente_id>/ortodoncia", methods=["GET"])
def obtener_ortodoncia(paciente_id):
    """Lista los aparatos de ortodoncia del paciente (normalmente 0 o 1, pero
    nada impide tener uno fijo arriba y uno removible abajo a la vez)."""
    filas = (
        sel("ortodoncia_aparatos", "*")
        .eq("paciente_id", paciente_id).order("id").execute().data or []
    )
    return jsonify(filas)


@bp.route("/<int:paciente_id>/ortodoncia", methods=["POST"])
def guardar_ortodoncia(paciente_id):
    """
    Registra un aparato de ortodoncia.
    Fijo:      {"tipo": "fijo", "estado": "bueno", "pieza_desde": 16, "pieza_hasta": 26}
    Removible: {"tipo": "removible", "estado": "bueno", "arcada": "superior"}
    """
    datos = request.get_json(silent=True) or {}
    tipo = datos.get("tipo")
    estado = datos.get("estado", "bueno")

    if tipo not in TIPOS_ORTODONCIA:
        return jsonify({"ok": False, "error": f"Tipo de aparato «{tipo}» no reconocido."}), 400
    if estado not in ESTADOS_ORTODONCIA:
        return jsonify({"ok": False, "error": f"Estado «{estado}» no reconocido."}), 400

    fila = {"paciente_id": paciente_id, "tipo": tipo, "estado": estado}

    if tipo == "fijo":
        try:
            desde = int(datos.get("pieza_desde"))
            hasta = int(datos.get("pieza_hasta"))
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "Elige las dos piezas extremas del aparato."}), 400
        if desde not in PIEZAS_VALIDAS or hasta not in PIEZAS_VALIDAS:
            return jsonify({"ok": False, "error": "Pieza inválida."}), 400
        fila["pieza_desde"] = desde
        fila["pieza_hasta"] = hasta
    else:
        arcada = datos.get("arcada")
        if arcada not in ARCADAS:
            return jsonify({"ok": False, "error": "Elige la arcada (superior o inferior)."}), 400
        fila["arcada"] = arcada

    creado = ins("ortodoncia_aparatos", fila).execute().data[0]
    return jsonify({"ok": True, "aparato": creado})


@bp.route("/ortodoncia/<int:aparato_id>", methods=["DELETE"])
def eliminar_ortodoncia(aparato_id):
    dele("ortodoncia_aparatos").eq("id", aparato_id).execute()
    return jsonify({"ok": True})


# -----------------------------------------------------------------------
# Versiones del odontograma: "Inicial" y "Alta" son fotos congeladas de un
# momento puntual; "Evolución" es simplemente el estado vivo de arriba
# (las tablas odontograma/odontograma_caras), no necesita nada especial.
# -----------------------------------------------------------------------
@bp.route("/<int:paciente_id>/version/<tipo>", methods=["GET"])
def obtener_version(paciente_id, tipo):
    if tipo not in ("inicial", "alta"):
        abort(400)
    fila = (
        sel("odontograma_versiones", "*")
        .eq("paciente_id", paciente_id).eq("tipo", tipo).limit(1).execute().data
    )
    if not fila:
        return jsonify(None)
    return jsonify(fila[0])


@bp.route("/<int:paciente_id>/version/<tipo>", methods=["POST"])
def guardar_version(paciente_id, tipo):
    """Congela el estado ACTUAL del odontograma como 'inicial' o 'alta'."""
    if tipo not in ("inicial", "alta"):
        abort(400)

    odontograma_actual, caras_actual = leer(paciente_id)
    ortodoncia_actual = (
        sel("ortodoncia_aparatos", "*")
        .eq("paciente_id", paciente_id).execute().data or []
    )

    creado = ups("odontograma_versiones", {
        "paciente_id": paciente_id,
        "tipo": tipo,
        "fecha": hoy().isoformat(),
        "odontograma": odontograma_actual,
        "odontograma_caras": caras_actual,
        "ortodoncia": ortodoncia_actual,
    }, on_conflict="paciente_id,tipo").execute().data[0]

    return jsonify({"ok": True, "version": creado})
