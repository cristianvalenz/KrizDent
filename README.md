# KrizDent

Sistema web para centro odontológico: pacientes, agenda, historial clínico con
radiografías y odontograma interactivo de 32 piezas.

**Flask + PostgreSQL (en tu PC, en un servidor o en Supabase) + Bootstrap 5.**

---

## Probar en tu PC con PostgreSQL

Con PostgreSQL y Python instalados, desde la carpeta del proyecto en Windows:

```bat
preparar.bat
iniciar.bat
```

`preparar.bat` pide la contraseña del usuario `postgres`, crea la base
`krizdent` con pacientes inventados y deja los usuarios de prueba en
`ACCESOS-PRUEBA.txt`. `iniciar.bat` abre el sistema en el navegador.

La configuración queda en `.env.local`, que tiene prioridad sobre `.env`. Para
volver a Supabase, cámbiale el nombre a `.env.local`.

### Copias de seguridad

`iniciar.bat` guarda una copia al día en `respaldos\`, con la base y los archivos,
y conserva las últimas 30. Para hacer una en el momento o comprobar que sirve:

```bat
.venv\Scripts\python respaldar.py
.venv\Scripts\python respaldar.py --probar respaldos\NOMBRE.zip
```

Las copias llevan datos de pacientes: guarda también una en un disco externo.

Para publicar en un servidor se usa el mismo código: define `DATABASE_URL`,
`SECRET_KEY` y `CARPETA_ARCHIVOS` en el servicio contratado.

---

## 1. Instalación con Supabase

```bash
# 1. Entra a la carpeta del proyecto
cd KrizDent

# 2. Crea un entorno virtual
python -m venv .venv

#    Windows
.venv\Scripts\activate
#    macOS / Linux
source .venv/bin/activate

# 3. Instala las dependencias
pip install -r requirements.txt
```

## 2. Configura Supabase

**a) Crea las tablas.** En tu proyecto de Supabase entra a **SQL Editor → New
query**, pega todo el contenido de `schema.sql` y pulsa **Run**.

**b) Crea el bucket de imágenes.** Ve a **Storage → New bucket**:

| Campo | Valor |
|---|---|
| Name | `historial` |
| Public bucket | desactivado |

**c) Copia tus credenciales.** En **Project Settings → Data API** está la
*Project URL*; en **Project Settings → API Keys** está la llave `service_role`
(la marcada como *secret*).

**d) Crea el archivo `.env`** a partir del ejemplo:

```bash
cp .env.example .env      # en Windows:  copy .env.example .env
```

Ábrelo y pega tus valores:

```
SUPABASE_URL=https://abcdefgh.supabase.co
SUPABASE_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6...
SUPABASE_BUCKET=historial
SECRET_KEY=pega-aqui-el-resultado-del-comando-de-abajo
FLASK_DEBUG=1
```

Para generar el `SECRET_KEY`:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

## 3. Ejecuta

```bash
python app.py
```

Abre **http://localhost:5000**.

Para que la segunda persona del consultorio entre desde otra PC de la misma red,
averigua la IP de esta máquina (`ipconfig` en Windows, `ip addr` en Linux) y que
abra `http://192.168.x.x:5000`. La app ya escucha en `0.0.0.0`.

---

## Pruebas

```bash
python -m unittest discover -s pruebas
```

Usan una base simulada en memoria: no tocan Supabase ni leen tu `.env`.
Con PostgreSQL, `python pruebas/postgres_real.py` crea una base aparte y la borra
al terminar (necesita `PGPASSWORD`).

---

## Módulos

- **Agenda:** día y semana por horas, mes y lista. Avisa si dos citas se cruzan.
- **Pacientes:** ficha, odontograma, periodontograma, ortodoncia, historial,
  consentimientos, recetas y controles.
- **Caja:** apertura y cierre, ingresos, gastos y recibos en PDF. Lo cobrado se
  anula con un motivo, no se borra.
- **Seguimiento:** a quién escribir hoy, con un botón gratuito que abre WhatsApp.
- **Actividad:** quién cambió qué y cuándo. Solo la ve el titular.
- **Precios y presupuestos:** catálogo de precios sugeridos, rebaja por tratamiento,
  PDF con avance y botón gratuito de WhatsApp. El PDF se adjunta a mano.
- **Almacén, reportes y equipo.**

---

## Estructura

```
KrizDent/
├── app.py                      Arranque de Flask y registro de blueprints
├── requirements.txt
├── .env.example                Plantilla de variables de entorno
├── schema.sql                  Tablas y permisos por clínica
├── preparar_base.py            Crea la base de datos en PostgreSQL
├── respaldar.py                Copias de seguridad
├── pruebas/                    Pruebas automáticas
├── routes/
│   ├── dashboard.py            Panel con cifras del día
│   ├── pacientes.py            ABM de pacientes + ficha
│   ├── citas.py                Agenda y cambio de estado
│   ├── caja.py                 Caja del día, gastos y cierre
│   ├── seguimiento.py          Recordatorios y controles
│   ├── actividad.py            Registro de cambios
│   ├── historial.py            Entradas clínicas y subida de imágenes
│   └── odontograma.py          API JSON que consume el diagrama
├── services/
│   ├── base.py                 Elige PostgreSQL (DATABASE_URL) o Supabase
│   ├── postgres.py             Conexión a PostgreSQL y permisos por clínica
│   ├── supabase_client.py      Cliente de Supabase
│   ├── storage.py              Imágenes privadas: guardar, leer y borrar
│   ├── constantes.py           Estados de cita y de pieza dental
│   └── filtros.py              Filtros Jinja: |fecha, |edad, |iniciales…
├── templates/
│   ├── base.html               Layout con barra lateral
│   ├── index.html              Panel
│   ├── error.html
│   ├── partials/_flash.html
│   ├── pacientes/              lista · formulario · detalle
│   └── citas/                  lista · formulario
└── static/
    ├── css/krizdent.css
    └── js/odontograma.js       Dibuja y guarda el odontograma
```

---

## El odontograma

Se dibuja como SVG en el navegador: 32 piezas en notación FDI (11-18, 21-28,
31-38, 41-48), con la forma real de cada tipo de pieza — el canino tiene punta,
premolares y molares tienen surcos.

**Cómo se usa:** eliges un estado en la paleta y haces clic en las piezas. Cada
clic se guarda solo, sin recargar la página. También funciona con teclado: Tab
para recorrer las piezas, Enter o Espacio para marcarlas.

Los colores siguen la convención clínica y son la base de toda la paleta visual
del sistema:

| Estado | Color |
|---|---|
| Sano | blanco |
| Caries | rojo — patología por tratar |
| Obturado | azul petróleo — trabajo realizado |
| Corona | dorado |
| Ausente | gris con aspa |

**Ajustar el diagrama:** todas las coordenadas viven en el objeto `LAYOUT`, al
inicio de `static/js/odontograma.js`. Cambiando `anchoDiente`, `altoDiente`,
`separacion`, `filaSuperiorY` o `filaInferiorY` se reacomoda todo solo; el
`viewBox` se recalcula a partir de esos valores.

**Agregar un estado nuevo** (por ejemplo *Endodoncia*) requiere tres cambios:

1. `schema.sql` → añadirlo al `check (estado in (...))` de la tabla `odontograma`
2. `services/constantes.py` → añadirlo a `ESTADOS_PIEZA` con su color
3. Nada más: la paleta y la validación del backend lo toman de ahí

---

## Antes de usarlo con pacientes reales

Antes de cargar historias reales, revisa estas tres cosas:

**1. Crea tu cuenta con una contraseña propia.** Se entra con usuario y
contraseña (mínimo 10 caracteres). La primera cuenta se crea desde la terminal:
`python crear_usuario.py --superadmin Admin "Tu nombre"`. Quien tenga una
contraseña antigua y débil deberá cambiarla al entrar.

**2. Deja el bucket privado.** El sistema entrega cada radiografía solo a quien
inició sesión en la clínica. Si tu bucket era público, desactiva «Public bucket»
en Supabase; los archivos antiguos se siguen viendo.

**3. Usa el usuario de permisos limitados.** Con PostgreSQL, el sistema entra
como `krizdent_app` y la base misma separa los datos de cada clínica (RLS). Si
pones el usuario `postgres`, el sistema se niega a trabajar.

Además: un historial clínico es dato sensible bajo la Ley 29733. Vale la pena
que el consentimiento informado del paciente mencione que sus datos se almacenan
digitalmente en un servicio en la nube.

---

## Extensiones naturales

- **Recordatorios de cita** — la tabla `citas` ya tiene el campo pensado para
  esto. Un script con APScheduler que corra cada hora, busque citas de las
  próximas 24 h y mande el aviso por Telegram o correo.
- **Vista de calendario** — FullCalendar consumiendo un endpoint JSON de `citas`.
- **Presupuestos y pagos** — una tabla `tratamientos` ligada a `historial`, con
  costo y saldo por paciente.
