"""Las preguntas de la ficha médica y el aviso que deja cada «Sí»."""

ALTO, CUIDADO = "alto", "cuidado"

# clave, pregunta, ayuda, título del aviso, qué tener en cuenta, nivel
GRUPOS = [
    ("Sangrado", [
        ("anticoagulante", "¿Toma medicinas para la sangre?", "Warfarina, aspirina diaria, clopidogrel, rivaroxabán",
         "Toma medicinas para la sangre", "Puede sangrar más. No suspenderlas sin hablar con su médico.", ALTO),
        ("coagulacion", "¿Sangra mucho o tiene un problema de coagulación?", "Hemofilia, plaquetas bajas, sangrado largo tras una extracción",
         "Problema de coagulación", "Consultar con su médico antes de una extracción o cirugía.", ALTO),
    ]),
    ("Corazón y presión", [
        ("presion_alta", "¿Tiene presión alta?", "Aunque esté controlada con pastillas",
         "Presión alta", "Medir la presión antes de atender.", CUIDADO),
        ("corazon", "¿Tiene alguna enfermedad del corazón?", "Infarto, angina, arritmia, marcapasos",
         "Enfermedad del corazón", "Preguntar cómo está y revisar el anestésico con vasoconstrictor.", ALTO),
        ("valvula", "¿Tiene una válvula artificial o tuvo endocarditis?", "También algunas enfermedades del corazón de nacimiento",
         "Válvula artificial o endocarditis", "Evaluar antibiótico preventivo antes de un procedimiento que sangre.", ALTO),
        ("derrame", "¿Tuvo un derrame cerebral?", "", "Tuvo un derrame cerebral",
         "Preguntar cuándo fue y qué medicinas toma.", CUIDADO),
    ]),
    ("Otras enfermedades", [
        ("diabetes", "¿Tiene diabetes?", "", "Diabetes",
         "Preguntar si comió y cómo está su azúcar. Puede cicatrizar más lento.", CUIDADO),
        ("asma", "¿Tiene asma?", "", "Asma", "Que tenga su inhalador a la mano.", CUIDADO),
        ("epilepsia", "¿Tiene epilepsia o convulsiones?", "", "Epilepsia o convulsiones",
         "Preguntar cuándo fue la última y si tomó su medicina.", CUIDADO),
        ("rinon", "¿Tiene una enfermedad del riñón?", "Incluye diálisis", "Enfermedad del riñón",
         "Revisar la dosis de lo que se recete.", CUIDADO),
        ("higado", "¿Tiene hepatitis u otra enfermedad del hígado?", "", "Enfermedad del hígado",
         "Revisar la dosis de lo que se recete. Puede sangrar más.", CUIDADO),
        ("tiroides", "¿Tiene un problema de tiroides?", "", "Problema de tiroides",
         "Preguntar si está controlado.", CUIDADO),
        ("defensas", "¿Tiene las defensas bajas?", "Trasplante, quimioterapia, VIH, corticoides por mucho tiempo",
         "Defensas bajas", "Mayor riesgo de infección. Coordinar con su médico.", ALTO),
        ("huesos", "¿Toma o tomó medicinas para los huesos?", "Alendronato, ibandronato, ácido zoledrónico, denosumab",
         "Medicinas para los huesos", "Evaluar el riesgo en el hueso antes de una extracción o implante.", ALTO),
        ("radioterapia", "¿Recibió radioterapia en la cabeza o el cuello?", "", "Radioterapia en cabeza o cuello",
         "Evaluar el riesgo en el hueso antes de una extracción o implante.", ALTO),
    ]),
    ("Atenciones anteriores y hábitos", [
        ("anestesia", "¿Le cayó mal la anestesia alguna vez?", "", "Tuvo una reacción con la anestesia",
         "Preguntar qué pasó y con cuál antes de anestesiar.", ALTO),
        ("fuma", "¿Fuma?", "", "Fuma", "Puede cicatrizar más lento.", CUIDADO),
    ]),
    ("Embarazo y lactancia", [
        ("embarazo", "¿Está embarazada o podría estarlo?", "", "Embarazo",
         "Revisar las medicinas antes de recetar. Preguntar en qué mes está.", ALTO),
        ("lactancia", "¿Está dando de lactar?", "", "Lactancia", "Revisar las medicinas antes de recetar.", CUIDADO),
    ]),
]
SOLO_ADULTOS = {"fuma", "embarazo", "lactancia"}
PREGUNTAS = {p[0]: p for _, lista in GRUPOS for p in lista}
