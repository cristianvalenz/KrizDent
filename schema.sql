-- =====================================================================
-- KrizDent — Esquema de base de datos (PostgreSQL / Supabase)
-- Ejecutar completo en: Supabase → SQL Editor → New query → Run
--
-- El sistema es multi-inquilino: se alquila por mensualidad a varias
-- clínicas y cada una ve SOLO sus datos. Por eso todas las tablas
-- operativas llevan clinica_id y el backend filtra por él en cada
-- consulta (ver los ayudantes sel/ins/upd/dele de services/auth.py).
-- =====================================================================

-- ---------------------------------------------------------------------
-- 00. CLÍNICAS Y CUENTAS
-- ---------------------------------------------------------------------
-- Cada clínica que alquila el sistema es un inquilino aislado.
create table if not exists clinicas (
    id          bigserial primary key,
    nombre      text not null,
    slug        text not null unique,          -- identificador corto y estable
    ruc         text,                          -- 11 dígitos, verificado módulo 11 al guardar
    direccion   text,
    -- Hasta 3 números de contacto para el encabezado de recetas e historias.
    -- Los vacíos no ocupan lugar; con uno solo el diseño queda igual que antes.
    telefono    text,
    telefono2   text,
    telefono3   text,
    -- Marca propia: la clínica la ve en su barra lateral y sale en el
    -- encabezado de sus recetas e historias. Si está vacía se usan las
    -- iniciales del nombre. logo_path es la ruta en el bucket, para poder
    -- borrar el archivo viejo al reemplazarlo.
    logo_url    text,
    logo_path   text,
    -- Suscripción mensual: se entra solo si está activa y no vencida.
    activa      boolean not null default true,
    vence_el    date,                          -- nulo = sin vencimiento
    -- Módulos contratados. Claves de services/constantes.py → MODULOS.
    modulos     jsonb not null default '[]',
    creada_en   timestamptz not null default now()
);

-- clinica_id nulo = superadministrador (dueño de la plataforma). No
-- pertenece a ninguna clínica, y por eso nunca ve historias clínicas:
-- el guardia de services/auth.py solo lo deja entrar a /admin.
create table if not exists usuarios (
    id            bigserial primary key,
    clinica_id    bigint references clinicas(id) on delete cascade,
    -- Se entra con 'usuario', no con el correo. El correo es opcional y solo
    -- se guarda para recuperar la clave y mandar avisos.
    usuario       text not null,
    nombre        text not null,
    email         text unique,
    password_hash text not null,               -- werkzeug.security, nunca en claro
    rol           text not null default 'usuario'
                  check (rol in ('superadmin', 'dueno', 'usuario')),
    -- Subconjunto de los módulos de su clínica; el titular los reparte.
    modulos       jsonb not null default '[]',
    activo        boolean not null default true,
    ultimo_acceso timestamptz,
    creado_en     timestamptz not null default now()
);
create index if not exists idx_usuarios_clinica on usuarios (clinica_id);
create index if not exists idx_usuarios_email   on usuarios (lower(email));
-- Único sin distinguir mayúsculas: "Admin" y "admin" son la misma cuenta.
create unique index if not exists idx_usuarios_usuario on usuarios (lower(usuario));

-- Primera clínica: la del propio consultorio.
insert into clinicas (nombre, slug, direccion, telefono, activa, modulos)
values ('KrizDent', 'krizdent', 'Santa Cruz de Cajamarquilla, MZ D lote 5', '900181998', true,
        '["panel","pacientes","agenda","presupuestos","recetas","almacen","reportes","profesionales"]'::jsonb)
on conflict (slug) do nothing;

-- El primer superadministrador NO se puede crear desde la web (haría falta
-- una cuenta para entrar). Se crea desde la terminal:
--     python crear_usuario.py --superadmin Admin "Nombre"
--     python crear_usuario.py --clinica krizdent krizdent "KrizDent"

-- ---------------------------------------------------------------------
-- 0. PROFESIONALES (odontólogos que se asignan a citas y tratamientos)
-- ---------------------------------------------------------------------
create table if not exists profesionales (
    id        bigserial primary key,
    nombre    text not null,
    activo    boolean not null default true,
    creado_en timestamptz not null default now()
);

-- ---------------------------------------------------------------------
-- 1. PACIENTES
-- ---------------------------------------------------------------------
create table if not exists pacientes (
    id            bigserial primary key,
    nombre        text not null,               -- nombre completo
    -- El tipo va aparte del número porque cada uno valida distinto: el DNI
    -- son 8 dígitos y el carné de extranjería es alfanumérico y más largo.
    -- La validación vive en services/documentos.py.
    tipo_documento text not null default 'dni'
                  check (tipo_documento in ('dni', 'ce', 'pasaporte')),
    documento     varchar(15),                 -- opcional: a veces se atiende antes de tener papeles
    fecha_nac     date,
    telefono      varchar(25),
    email         text,
    direccion     text,
    alergias      text,                        -- texto libre: "Penicilina, látex"
    activo        boolean not null default true, -- baja lógica: nunca borramos historial clínico
    -- 'nino' = dentición temporal (20 piezas, FDI 51-85); 'adulto' = dentición
    -- permanente (32 piezas, FDI 11-48); 'mixta' = en pleno recambio. Define qué odontograma se dibuja.
    tipo_paciente text not null default 'adulto'
                  check (tipo_paciente in ('nino', 'adulto')),
    -- Tipo de mordida aproximado (clasificación de Angle + variantes clínicas comunes).
    -- Si agregas un tipo nuevo, actualiza también TIPOS_MORDIDA en services/constantes.py
    mordida       text
                  check (mordida in ('clase_i', 'clase_ii', 'clase_iii', 'cruzada', 'abierta',
                                      'borde_a_borde', 'sobremordida', 'resalte')),
    creado_en     timestamptz not null default now()
);

alter table pacientes drop constraint if exists pacientes_tipo_paciente_check;
alter table pacientes add constraint pacientes_tipo_paciente_check
    check (tipo_paciente in ('nino', 'mixta', 'adulto'));
-- Dentición mixta: lista de piezas permanentes que ya salieron, p. ej. [16, 11].
-- Vacío (null) = nadie lo marcó todavía y se estima por la edad.
alter table pacientes add column if not exists permanentes jsonb;

-- ---------------------------------------------------------------------
-- 2. CITAS
-- ---------------------------------------------------------------------
create table if not exists citas (
    id            bigserial primary key,
    paciente_id   bigint not null references pacientes(id) on delete restrict,
    fecha_hora    timestamptz not null,
    duracion_min  int not null default 30,
    motivo        text,
    -- Estados permitidos. Si agregas uno nuevo, actualiza también ESTADOS_CITA en services/constantes.py
    estado        text not null default 'pendiente'
                  constraint citas_estado_check
                  check (estado in ('pendiente', 'confirmada', 'en_atencion',
                                    'completada', 'no_asistio', 'cancelada')),
    notas         text,
    -- El recordatorio se envía manualmente por WhatsApp (enlace wa.me con el
    -- mensaje ya escrito); esto solo evita reenviarlo dos veces por error.
    recordatorio_enviado boolean not null default false,
    profesional_id bigint references profesionales(id) on delete set null,
    creado_en     timestamptz not null default now()
);

-- ---------------------------------------------------------------------
-- 3. HISTORIAL CLÍNICO
-- ---------------------------------------------------------------------
-- Cada cita se avisa 2 días antes y 1 día antes; aquí queda cuándo se abrió cada mensaje.
alter table citas add column if not exists aviso_2d timestamptz;
alter table citas add column if not exists aviso_1d timestamptz;

create table if not exists historial (
    id            bigserial primary key,
    paciente_id   bigint not null references pacientes(id) on delete restrict,
    fecha         date not null default current_date,
    diagnostico   text,
    tratamiento   text,
    notas         text,
    creado_en     timestamptz not null default now()
);

-- Imágenes asociadas a una entrada del historial (radiografías, fotos intraorales).
-- El archivo vive en Supabase Storage; aquí solo guardamos la ruta y la URL pública.
create table if not exists historial_imagenes (
    id            bigserial primary key,
    historial_id  bigint not null references historial(id) on delete cascade,
    storage_path  text not null,               -- ruta dentro del bucket: "3/uuid.jpg"
    url           text not null,               -- URL pública lista para <img src="">
    nombre_orig   text,
    subido_en     timestamptz not null default now()
);

-- El diente que muestra la foto o radiografía; vacío si es de toda la boca.
alter table historial_imagenes add column if not exists pieza smallint;

-- Recetas médicas: el "Rp." se guarda como texto libre y se genera un PDF
-- con membrete al vuelo (services/receta_pdf.py), no se guarda el PDF en sí.
create table if not exists recetas (
    id                 bigserial primary key,
    paciente_id        bigint not null references pacientes(id) on delete restrict,
    fecha              date not null default current_date,
    contenido          text not null,
    odontologo_nombre  text,
    odontologo_cop     text,
    creado_en          timestamptz not null default now()
);
create index if not exists idx_recetas_paciente on recetas (paciente_id, fecha desc);

-- ---------------------------------------------------------------------
-- 4. ODONTOGRAMA
-- Una fila por pieza dental registrada. Las piezas sin fila se consideran "sano".
-- Notación FDI: 11-18, 21-28, 31-38, 41-48 (32 piezas permanentes).
-- ---------------------------------------------------------------------
create table if not exists odontograma (
    id             bigserial primary key,
    paciente_id    bigint not null references pacientes(id) on delete cascade,
    pieza          smallint not null,          -- número FDI
    -- 'remanente_radicular' = solo queda la raíz, la corona está destruida o perdida
    -- (distinto de 'ausente', donde no queda nada de la pieza).
    -- 'corona_buena'/'corona_mala' = estado de la corona protésica (no confundir
    -- con la corona anatómica del diente propio).
    estado         text not null default 'sano'
                   check (estado in ('sano', 'caries', 'ausente', 'obturado',
                                      'corona_buena', 'corona_mala', 'remanente_radicular')),
    -- El perno (poste/muñón) es independiente de la corona: puede haber perno sin
    -- corona (a la espera de una), o corona sin perno (retenida solo en la pieza).
    con_perno      boolean not null default false,
    actualizado_en timestamptz not null default now(),
    -- Un paciente no puede tener dos registros de la misma pieza.
    -- Esto habilita el "upsert" que usa la app al hacer clic en un diente.
    unique (paciente_id, pieza)
);

-- Estado por CARA de la pieza (mesial, distal, oclusal, vestibular, lingual).
-- Se usa para marcar caries/obturaciones localizadas, en vez de la pieza entera.
-- Los estados de toda la pieza (ausente, corona) siguen viviendo en "odontograma".
create table if not exists odontograma_caras (
    id             bigserial primary key,
    paciente_id    bigint not null references pacientes(id) on delete cascade,
    pieza          smallint not null,
    cara           text not null
                   check (cara in ('oclusal', 'vestibular', 'lingual', 'mesial', 'distal')),
    -- 'obturado' = obturación en buen estado; 'obturado_mal' = obturación deteriorada,
    -- filtrada o con caries secundaria — se distingue con color propio en la paleta.
    estado         text not null default 'sano'
                   check (estado in ('sano', 'caries', 'obturado', 'obturado_mal')),
    actualizado_en timestamptz not null default now(),
    unique (paciente_id, pieza, cara)
);
-- Implante (pieza completa) y endodoncia (aparte del estado, como el perno).
alter table odontograma drop constraint if exists odontograma_estado_check;
alter table odontograma add constraint odontograma_estado_check
    check (estado in ('sano', 'caries', 'ausente', 'obturado', 'corona_buena',
                      'corona_mala', 'remanente_radicular', 'implante'));
alter table odontograma add column if not exists endodoncia text not null default '';
alter table odontograma drop constraint if exists odontograma_endodoncia_check;
alter table odontograma add constraint odontograma_endodoncia_check
    check (endodoncia in ('', 'pendiente', 'hecha'));

create index if not exists idx_odont_caras_paciente on odontograma_caras (paciente_id);

-- Aparatos de ortodoncia (norma NTS 188-MINSA, secciones 6.1.1 y 6.1.2):
-- 'fijo' se dibuja como una línea recta entre pieza_desde y pieza_hasta;
-- 'removible' como una línea en zigzag sobre toda la arcada en tratamiento.
-- Azul (bueno) o rojo (malo) según el estado del aparato.
create table if not exists ortodoncia_aparatos (
    id            bigserial primary key,
    paciente_id   bigint not null references pacientes(id) on delete cascade,
    tipo          text not null check (tipo in ('fijo', 'removible')),
    estado        text not null default 'bueno' check (estado in ('bueno', 'malo')),
    pieza_desde   smallint,
    pieza_hasta   smallint,
    arcada        text check (arcada in ('superior', 'inferior')),
    creado_en     timestamptz not null default now()
);
create index if not exists idx_ortodoncia_paciente on ortodoncia_aparatos (paciente_id);

-- ---------------------------------------------------------------------
-- 4b. ALMACÉN — productos (insumos de salud) + kardex de movimientos
-- ---------------------------------------------------------------------
create table if not exists productos_almacen (
    id              bigserial primary key,
    nombre          text not null,
    descripcion     text,
    -- Agrupación clínica de insumos de salud.
    categoria       text not null default 'otros'
                    check (categoria in ('material_curacion', 'proteccion_personal',
                                          'anestesia_desechables', 'insumos_dentales',
                                          'medicamentos', 'instrumental', 'otros')),
    unidad_medida   text not null default 'unidad'
                    check (unidad_medida in ('unidad', 'paquete', 'caja', 'frasco', 'ml', 'mg', 'gr')),
    tiene_vencimiento boolean not null default false,
    fecha_vencimiento date,
    -- Stock en la MISMA unidad_medida. Numeric admite fracciones: "medio paquete" = 0.5.
    stock_actual    numeric(10,2) not null default 0,
    stock_minimo    numeric(10,2),           -- umbral para avisar "stock bajo" (opcional)
    -- El estado físico va aparte de la cantidad: un instrumental puede tener
    -- stock de sobra y aun así estar inservible. Lo que no esté 'bueno' sale
    -- como alerta en el panel, igual que el stock bajo o lo por vencer.
    estado          text not null default 'bueno'
                    check (estado in ('bueno', 'mal_estado', 'baja')),
    nota_estado     text,                    -- "la turbina pierde presión"
    activo          boolean not null default true,
    creado_en       timestamptz not null default now()
);
create index if not exists idx_productos_categoria on productos_almacen (categoria);
create index if not exists idx_productos_vencimiento on productos_almacen (fecha_vencimiento)
    where tiene_vencimiento;

-- Kardex: una fila por cada entrada o salida. saldo_resultante deja el
-- historial auditable sin tener que recalcular sumas cada vez.
create table if not exists movimientos_almacen (
    id                bigserial primary key,
    producto_id       bigint not null references productos_almacen(id) on delete cascade,
    tipo              text not null check (tipo in ('entrada', 'salida')),
    cantidad          numeric(10,2) not null check (cantidad > 0),
    saldo_resultante  numeric(10,2) not null,
    -- Solo tiene sentido en 'entrada': cuánto costó esa compra, para poder
    -- sumar "cuánto gasté en este material" a lo largo del tiempo.
    costo_unitario    numeric(10,2),
    motivo            text,
    creado_en         timestamptz not null default now()
);
create index if not exists idx_movimientos_producto on movimientos_almacen (producto_id, creado_en desc);

-- ---------------------------------------------------------------------
-- 4c. PRESUPUESTOS Y PAGOS
-- ---------------------------------------------------------------------
create table if not exists tratamientos (
    id           bigserial primary key,
    paciente_id  bigint not null references pacientes(id) on delete cascade,
    descripcion  text not null,
    costo        numeric(10,2) not null check (costo >= 0),
    fecha        date not null default current_date,
    estado       text not null default 'pendiente'
                 check (estado in ('pendiente', 'en_proceso', 'completado', 'cancelado')),
    profesional_id bigint references profesionales(id) on delete set null,
    -- Vincula la línea de presupuesto con la pieza que la originó, para poder
    -- crear el presupuesto directo desde un hallazgo del odontograma.
    pieza        smallint,
    creado_en    timestamptz not null default now()
);
create index if not exists idx_tratamientos_paciente on tratamientos (paciente_id);

-- El precio antes de la rebaja. «costo» es siempre lo que paga el paciente, así
-- que la rebaja es precio_lista - costo. Vacío en lo registrado antes.
alter table tratamientos add column if not exists precio_lista numeric(10,2);
alter table tratamientos drop constraint if exists tratamientos_rebaja_check;
alter table tratamientos add constraint tratamientos_rebaja_check
    check (precio_lista is null or (precio_lista >= costo and precio_lista < 'NaN'));

-- Catálogo de precios sugeridos. Se copia al presupuesto: cambiarlo no altera
-- los presupuestos ya hechos. «sugerido» marca los de ejemplo, sin revisar.
create table if not exists precios (
    id         bigserial primary key,
    nombre     text not null,
    categoria  text not null default 'otros',
    precio     numeric(10,2) not null check (precio >= 0 and precio < 'NaN'),
    referencia text,
    sugerido   boolean not null default false,
    activo     boolean not null default true,
    creado_en  timestamptz not null default now()
);
-- Cuándo se cambió el precio por última vez. Ocultarlo o mostrarlo no cuenta.
alter table precios add column if not exists actualizado_en timestamptz;
update precios set actualizado_en = creado_en where actualizado_en is null;
alter table precios alter column actualizado_en set default now(), alter column actualizado_en set not null;

create table if not exists pagos (
    id             bigserial primary key,
    paciente_id    bigint not null references pacientes(id) on delete cascade,
    tratamiento_id bigint references tratamientos(id) on delete set null,
    monto          numeric(10,2) not null check (monto > 0),
    metodo         text not null default 'efectivo'
                   check (metodo in ('efectivo', 'yape_plin', 'tarjeta', 'transferencia', 'otro')),
    fecha          date not null default current_date,
    notas          text,
    creado_en      timestamptz not null default now()
);
create index if not exists idx_pagos_paciente on pagos (paciente_id);

-- ---------------------------------------------------------------------
-- 4d. CONSENTIMIENTO INFORMADO CON FIRMA
-- ---------------------------------------------------------------------
create table if not exists consentimientos (
    id            bigserial primary key,
    paciente_id   bigint not null references pacientes(id) on delete cascade,
    titulo        text not null default 'Consentimiento informado',
    texto         text not null,
    firma_url     text not null,     -- PNG de la firma, en el bucket de Storage
    firmado_en    timestamptz not null default now()
);
create index if not exists idx_consentimientos_paciente on consentimientos (paciente_id);

-- ---------------------------------------------------------------------
-- 4e. LABORATORIO DENTAL
-- ---------------------------------------------------------------------
create table if not exists trabajos_laboratorio (
    id                bigserial primary key,
    paciente_id       bigint not null references pacientes(id) on delete cascade,
    laboratorio       text,
    descripcion       text not null,
    fecha_envio       date not null default current_date,
    fecha_estimada    date,
    fecha_recibido    date,
    estado            text not null default 'enviado'
                      check (estado in ('enviado', 'en_proceso', 'listo', 'entregado')),
    notas             text,
    creado_en         timestamptz not null default now()
);
create index if not exists idx_laboratorio_paciente on trabajos_laboratorio (paciente_id);

-- ---------------------------------------------------------------------
-- 4f. VERSIONES DEL ODONTOGRAMA (Inicial / Alta — "Evolución" es lo vivo)
-- ---------------------------------------------------------------------
create table if not exists odontograma_versiones (
    id                bigserial primary key,
    paciente_id       bigint not null references pacientes(id) on delete cascade,
    tipo              text not null check (tipo in ('inicial', 'alta')),
    fecha             date not null default current_date,
    odontograma       jsonb not null,
    odontograma_caras jsonb not null,
    ortodoncia        jsonb not null default '[]',
    creado_en         timestamptz not null default now(),
    unique (paciente_id, tipo)
);

-- ---------------------------------------------------------------------
-- 4g. PERIODONTOGRAMA (carta periodontal: placa, sangrado, sondaje)
-- ---------------------------------------------------------------------
create table if not exists periodontogramas (
    id                 bigserial primary key,
    paciente_id        bigint not null references pacientes(id) on delete cascade,
    fecha              date not null default current_date,
    indice_placa       numeric(5,2) not null default 0,
    indice_sangrado    numeric(5,2) not null default 0,
    sitios_supuracion  int not null default 0,
    media_sondaje      numeric(5,2) not null default 0,   -- profundidad media (mm)
    media_nic          numeric(5,2) not null default 0,   -- nivel de inserción medio (mm)
    -- datos: { "<fdi>": { ausencia, implante, movilidad, pronostico,
    --                     vestibular|palatina: { furca, anchura,
    --                       sangrado[3], supuracion[3], placa[3],
    --                       margen[3], sondaje[3] } } }
    datos              jsonb not null default '{}',
    notas              text,
    creado_en          timestamptz not null default now()
);
create index if not exists idx_periodontogramas_paciente on periodontogramas (paciente_id, fecha desc);

-- ---------------------------------------------------------------------
-- 4d. SOPORTE: REPORTES DE LA CLÍNICA AL ADMINISTRADOR
-- ---------------------------------------------------------------------
-- Canal de la clínica hacia el dueño de la plataforma: fallas, pedidos o
-- consultas. Queda registrado con su respuesta, a diferencia de un correo.
create table if not exists reportes_plataforma (
    id          bigserial primary key,
    clinica_id  bigint not null references clinicas(id) on delete cascade,
    usuario_id  bigint references usuarios(id) on delete set null,
    asunto      text not null,
    detalle     text not null,
    tipo        text not null default 'falla'
                check (tipo in ('falla', 'pedido', 'consulta', 'otro')),
    estado      text not null default 'pendiente'
                check (estado in ('pendiente', 'en_proceso', 'resuelto')),
    respuesta   text,
    creado_en   timestamptz not null default now(),
    resuelto_en timestamptz
);
create index if not exists idx_reportes_clinica on reportes_plataforma (clinica_id, creado_en desc);
create index if not exists idx_reportes_estado  on reportes_plataforma (estado, creado_en desc);

-- ---------------------------------------------------------------------
-- 4h. CAJA DEL DÍA, GASTOS Y RECIBOS
-- ---------------------------------------------------------------------
-- Los módulos nuevos se agregan una sola vez a las clínicas que ya existen; si
-- después se los quitas a una, volver a ejecutar este archivo no los repone.
do $$
begin
    if to_regclass('cajas') is null then
        update clinicas set modulos = modulos || '["caja"]'::jsonb
         where modulos ? 'presupuestos' and not modulos ? 'caja';
    end if;
    if to_regclass('controles') is null then
        update clinicas set modulos = modulos || '["seguimiento"]'::jsonb
         where modulos ? 'pacientes' and not modulos ? 'seguimiento';
    end if;
end $$;

-- Una caja por día. Mientras está cerrada no entran ni salen pagos de ese día.
create table if not exists cajas (
    id            bigserial primary key,
    fecha         date not null,
    monto_inicial numeric(10,2) not null default 0 check (monto_inicial >= 0),
    cerrada       boolean not null default false,
    esperado      numeric(10,2),                -- efectivo que debía haber al cerrar
    contado       numeric(10,2),                -- efectivo que se contó de verdad
    notas         text,
    creado_en     timestamptz not null default now()
);

create table if not exists gastos (
    id        bigserial primary key,
    fecha     date not null default current_date,
    concepto  text not null,
    categoria text not null default 'otros'
              check (categoria in ('insumos', 'laboratorio', 'servicios', 'personal', 'alquiler', 'otros')),
    monto     numeric(10,2) not null check (monto > 0 and monto < 'NaN'),
    metodo    text not null default 'efectivo'
              check (metodo in ('efectivo', 'yape_plin', 'tarjeta', 'transferencia', 'otro')),
    anulado   boolean not null default false,
    motivo_anulacion text,
    creado_en timestamptz not null default now()
);
create index if not exists idx_gastos_fecha on gastos (fecha);

-- Un pago no se borra: se anula con su motivo y conserva su número de recibo.
alter table pagos add column if not exists numero int;
alter table pagos add column if not exists anulado boolean not null default false;
alter table pagos add column if not exists motivo_anulacion text;
create index if not exists idx_pagos_fecha on pagos (fecha);

-- ---------------------------------------------------------------------
-- 4i. SEGUIMIENTO
-- ---------------------------------------------------------------------
alter table pacientes add column if not exists no_contactar boolean not null default false;

create table if not exists controles (
    id          bigserial primary key,
    paciente_id bigint not null references pacientes(id) on delete cascade,
    fecha       date not null,
    motivo      text not null,
    hecho       boolean not null default false,
    creado_en   timestamptz not null default now()
);
create index if not exists idx_controles_fecha on controles (fecha) where not hecho;

-- A quién se le escribió y por qué, para no repetir el mensaje.
create table if not exists contactos (
    id          bigserial primary key,
    paciente_id bigint not null references pacientes(id) on delete cascade,
    motivo      text not null check (motivo in ('cita', 'control', 'saldo', 'cumple', 'regreso')),
    creado_en   timestamptz not null default now()
);
create index if not exists idx_contactos_paciente on contactos (paciente_id, creado_en desc);

-- ---------------------------------------------------------------------
-- 4k. FICHA MÉDICA
-- ---------------------------------------------------------------------
-- Una por paciente. Qué se pregunta está en services/ficha_medica.py; lo que
-- decía antes de cada cambio queda en la bitácora. Las alergias siguen en pacientes.
create table if not exists fichas_medicas (
    id             bigserial primary key,
    paciente_id    bigint not null unique references pacientes(id) on delete cascade,
    datos          jsonb not null default '{}',
    actualizado_en timestamptz not null default now()
);
create table if not exists presiones (
    id          bigserial primary key,
    paciente_id bigint not null references pacientes(id) on delete cascade,
    sistolica   int not null check (sistolica between 50 and 280),
    diastolica  int not null check (diastolica between 30 and 180),
    pulso       int check (pulso between 30 and 250),
    creado_en   timestamptz not null default now()
);
create index if not exists idx_presiones_paciente on presiones (paciente_id, id desc);

-- ---------------------------------------------------------------------
-- 4j. REGISTRO DE CAMBIOS
-- ---------------------------------------------------------------------
-- Lo escribe la propia base con un disparador: ninguna pantalla puede olvidarse
-- de anotar, y el usuario del sistema no tiene permiso para modificarlo.
-- Sin llave foránea a clinicas, para que borrar una clínica no lo impida.
create table if not exists bitacora (
    id             bigserial primary key,
    clinica_id     bigint not null,
    usuario_id     bigint,
    usuario_nombre text,
    accion         text not null check (accion in ('creó', 'cambió', 'eliminó', 'ingresó')),
    tabla          text not null,
    fila_id        bigint,
    paciente_id    bigint,
    antes          jsonb,
    despues        jsonb,
    creado_en      timestamptz not null default now()
);
create index if not exists idx_bitacora_fecha on bitacora (clinica_id, creado_en desc);

create or replace function anotar_cambio() returns trigger
language plpgsql security definer set search_path = public, pg_temp as $$
declare
    viejo jsonb := '{}';
    nuevo jsonb := '{}';
    fila  jsonb;
    que   text  := case tg_op when 'INSERT' then 'creó' when 'UPDATE' then 'cambió' else 'eliminó' end;
    quien bigint := nullif(current_setting('app.usuario_id', true), '')::bigint;
begin
    if tg_op <> 'INSERT' then viejo := to_jsonb(old); end if;
    if tg_op <> 'DELETE' then nuevo := to_jsonb(new); end if;
    fila := case when tg_op = 'DELETE' then viejo else nuevo end;
    if fila->>'clinica_id' is null then return null; end if;

    if tg_op = 'UPDATE' then          -- solo lo que de verdad cambió
        select coalesce(jsonb_object_agg(n.key, n.value), '{}'),
               coalesce(jsonb_object_agg(n.key, viejo->n.key), '{}')
          into nuevo, viejo
          from jsonb_each(nuevo) n where n.value is distinct from viejo->n.key;
        if nuevo = '{}' then return null; end if;
    end if;

    if tg_table_name = 'usuarios' then
        if tg_op = 'UPDATE' and nuevo - 'ultimo_acceso' = '{}' then
            que := 'ingresó'; quien := (fila->>'id')::bigint; viejo := '{}'; nuevo := '{}';
        end if;
        -- Nunca se guarda la contraseña, ni siquiera cifrada.
        if nuevo ? 'password_hash' then nuevo := nuevo || '{"password_hash": "nueva"}'; end if;
        viejo := viejo - 'password_hash';
    end if;

    insert into bitacora (clinica_id, usuario_id, usuario_nombre, accion, tabla, fila_id, paciente_id, antes, despues)
    values ((fila->>'clinica_id')::bigint, quien, (select nombre from usuarios where id = quien), que,
            tg_table_name, (fila->>'id')::bigint,
            case when tg_table_name = 'pacientes' then (fila->>'id')::bigint
                 else (fila->>'paciente_id')::bigint end,
            nullif(viejo, '{}'), nullif(nuevo, '{}'));
    return null;
end $$;

-- Número de recibo correlativo por clínica. El candado evita que dos pagos
-- registrados a la vez reciban el mismo.
create or replace function numerar_pago() returns trigger
language plpgsql security definer set search_path = public, pg_temp as $$
begin
    perform pg_advisory_xact_lock(7401, new.clinica_id::int);
    select coalesce(max(numero), 0) + 1 into new.numero from pagos where clinica_id = new.clinica_id;
    return new;
end $$;

-- ---------------------------------------------------------------------
-- 5. ÍNDICES
-- ---------------------------------------------------------------------
-- Una base creada antes solo aceptaba tres estados: se amplía la regla.
alter table citas drop constraint if exists citas_estado_check;
alter table citas add constraint citas_estado_check
    check (estado in ('pendiente', 'confirmada', 'en_atencion', 'completada', 'no_asistio', 'cancelada'));

create index if not exists idx_citas_fecha        on citas (fecha_hora);
create index if not exists idx_citas_paciente     on citas (paciente_id);
create index if not exists idx_historial_paciente on historial (paciente_id, fecha desc);
create index if not exists idx_odont_paciente     on odontograma (paciente_id);
create index if not exists idx_pacientes_nombre   on pacientes (lower(nombre));

-- ---------------------------------------------------------------------
-- 5b. AISLAMIENTO POR CLÍNICA
-- ---------------------------------------------------------------------
-- Toda tabla operativa cuelga de una clínica. Se hace en bloque y no
-- columna por columna arriba para que el día que se agregue una tabla
-- nueva baste con sumarla a esta lista y no se pueda olvidar.
-- La data que ya existía pasa a la primera clínica (KrizDent).
do $$
declare
    t      text;
    kriz   bigint;
    tablas text[] := array[
        'cajas','citas','consentimientos','contactos','controles','fichas_medicas','gastos','historial','historial_imagenes',
        'movimientos_almacen','odontograma','odontograma_caras','odontograma_versiones',
        'ortodoncia_aparatos','pacientes','pagos','periodontogramas','precios','presiones','productos_almacen',
        'profesionales','recetas','trabajos_laboratorio','tratamientos'
    ];
begin
    select id into kriz from clinicas where slug = 'krizdent';
    if kriz is null then
        raise exception 'Falta la clínica krizdent: corre antes la sección 00.';
    end if;

    foreach t in array tablas loop
        execute format('alter table %I add column if not exists clinica_id bigint', t);
        execute format('update %I set clinica_id = %L where clinica_id is null', t, kriz);
        execute format('alter table %I alter column clinica_id set not null', t);

        if not exists (select 1 from pg_constraint where conname = t || '_clinica_fk') then
            execute format(
                'alter table %I add constraint %I foreign key (clinica_id) '
                'references clinicas(id) on delete cascade', t, t || '_clinica_fk');
        end if;

        execute format('create index if not exists %I on %I (clinica_id)',
                       'idx_' || t || '_clinica', t);
    end loop;
end $$;

create unique index if not exists idx_cajas_dia on cajas (clinica_id, fecha);

-- Los pagos anteriores reciben su número en el orden en que se registraron.
update pagos p set numero = n.orden
  from (select id, row_number() over (partition by clinica_id order by id) as orden from pagos) n
 where n.id = p.id and not exists (select 1 from pagos where numero is not null);
create unique index if not exists idx_pagos_numero on pagos (clinica_id, numero);
drop trigger if exists numerar on pagos;
create trigger numerar before insert on pagos for each row execute function numerar_pago();

do $$
declare
    t text;
begin
    foreach t in array array[
        'cajas','citas','consentimientos','contactos','controles','fichas_medicas','gastos','historial','historial_imagenes',
        'movimientos_almacen','odontograma','odontograma_caras','odontograma_versiones',
        'ortodoncia_aparatos','pacientes','pagos','periodontogramas','precios','presiones','productos_almacen',
        'profesionales','recetas','trabajos_laboratorio','tratamientos','usuarios'
    ] loop
        execute format('drop trigger if exists anotar on %I', t);
        execute format('create trigger anotar after insert or update or delete on %I '
                       'for each row execute function anotar_cambio()', t);
    end loop;
end $$;

-- ---------------------------------------------------------------------
-- 6. SEGURIDAD (RLS)
-- ---------------------------------------------------------------------
-- Segunda barrera: aunque una consulta de la aplicación olvide su filtro, la
-- base solo entrega las filas de la clínica declarada en esa transacción.
-- services/postgres.py declara dos valores antes de cada consulta:
--     app.clinica_id  = la clínica de la sesión
--     app.plataforma  = 'si' solo para clínicas, usuarios y reportes
-- Sin esos valores no se ve ni se cambia nada.
--
-- Solo funciona si la aplicación entra con un usuario común (krizdent_app, que
-- crea preparar_base.py). «postgres» y la llave service_role de Supabase se
-- saltan estas políticas; con Supabase, el aislamiento entre clínicas lo sigue
-- haciendo la aplicación, pero la llave pública (anon) queda sin acceso.
do $$
declare
    t text;
begin
    foreach t in array array[
        'cajas','citas','consentimientos','contactos','controles','fichas_medicas','gastos','historial','historial_imagenes',
        'movimientos_almacen','odontograma','odontograma_caras','odontograma_versiones',
        'ortodoncia_aparatos','pacientes','pagos','periodontogramas','precios','presiones','productos_almacen',
        'profesionales','recetas','trabajos_laboratorio','tratamientos'
    ] loop
        execute format('alter table %I enable row level security', t);
        execute format('drop policy if exists de_mi_clinica on %I', t);
        execute format(
            'create policy de_mi_clinica on %I for all '
            'using (clinica_id = nullif(current_setting(''app.clinica_id'', true), '''')::bigint) '
            'with check (clinica_id = nullif(current_setting(''app.clinica_id'', true), '''')::bigint)', t);
    end loop;

    foreach t in array array['clinicas','usuarios','reportes_plataforma'] loop
        execute format('alter table %I enable row level security', t);
        execute format('drop policy if exists de_la_plataforma on %I', t);
        execute format(
            'create policy de_la_plataforma on %I for all '
            'using (current_setting(''app.plataforma'', true) = ''si'') '
            'with check (current_setting(''app.plataforma'', true) = ''si'')', t);
    end loop;
end $$;

-- El registro de cambios solo se puede leer, y solo el de la propia clínica.
alter table bitacora enable row level security;
drop policy if exists leer_de_mi_clinica on bitacora;
create policy leer_de_mi_clinica on bitacora for select
    using (clinica_id = nullif(current_setting('app.clinica_id', true), '')::bigint);

-- ---------------------------------------------------------------------
-- 7. ARCHIVOS
-- ---------------------------------------------------------------------
-- Con PostgreSQL, las radiografías van a una carpeta del servidor.
-- Con Supabase: Storage → New bucket, nombre «historial», Public bucket
-- DESACTIVADO. No hace falta ninguna política: la aplicación entra con la
-- llave service_role y entrega cada archivo solo a quien inició sesión. Si
-- antes creaste las políticas anon_*_historial, bórralas.

-- Los pacientes de ejemplo ya no van aquí:  python preparar_base.py --demo
