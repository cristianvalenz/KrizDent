/* =====================================================================
   KrizDent — Odontograma interactivo

   Coloca las piezas (notación FDI) que dibuja dientes.js y guarda cada cambio
   apenas se hace clic, sin recargar la página.

     - Con «Ver diente» se abre su panel: hallazgos, tratamientos e historia.
     - Con cualquier otro pincel, el clic marca la cara o la pieza.
   ===================================================================== */

(function () {
    "use strict";

    // Posiciones verticales, en las unidades de dientes.js (décimas de mm).
    // De afuera hacia el centro: ortodoncia, diente de frente, desde arriba, número.
    const ALTO = 1010;
    const ARRIBA = { orto: 24, cuello: 235, caras: 412, numero: 498, signo: 1 };
    const ABAJO = { orto: ALTO - 24, cuello: ALTO - 235, caras: ALTO - 412, numero: ALTO - 480, signo: -1 };
    const SEPARACION = 7, LINEA_MEDIA = 16, MARGEN = 42, ANCHO_MINIMO = 1150;

    const SVG_NS = "http://www.w3.org/2000/svg";
    const K = window.KDDientes;

    function crear(tipo, atributos) {
        const el = document.createElementNS(SVG_NS, tipo);
        for (const nombre in atributos) el.setAttribute(nombre, atributos[nombre]);
        return el;
    }

    /** Centro de cada pieza, según su ancho real. Devuelve [{fdi, x, w}] desde 0. */
    function repartir(piezas) {
        let x = 0;
        const lugares = piezas.map(function (fdi, i) {
            if (i === piezas.length / 2) x += LINEA_MEDIA;
            const ancho = K.medidas(fdi).ancho;
            const lugar = { fdi, x: x + ancho / 2, w: ancho / 2 };
            x += ancho + SEPARACION;
            return lugar;
        });
        return { lugares, ancho: x - SEPARACION };
    }

    /** Encía: festoneada, sube entre las piezas y se apaga hacia la raíz. */
    function formaEncia(lugares, nivel) {
        const y = nivel.cuello, v = nivel.signo;
        const primero = lugares[0], ultimo = lugares[lugares.length - 1];
        let d = `M${primero.x - primero.w - 14} ${y - v * 62}L${primero.x - primero.w - 14} ${y + v * 16}`;
        lugares.forEach(function (p, i) {
            const sig = lugares[i + 1], fin = sig ? (p.x + p.w + sig.x - sig.w) / 2 : p.x + p.w + 14;
            d += `C${p.x - p.w * .82} ${y + v * 14} ${p.x - p.w * .72} ${y - v * 13} ${p.x} ${y - v * 13}` +
                 `S${p.x + p.w * .82} ${y + v * 14} ${fin} ${y + v * 18}`;
        });
        return d + `L${ultimo.x + ultimo.w + 14} ${y - v * 62}Z`;
    }

    /**
     * Dibuja los aparatos de ortodoncia (NTS 188-MINSA 6.1.1 y 6.1.2):
     * "fijo" = cuadrito con cruz en cada extremo, unidos por una línea recta.
     * "removible" = línea en zigzag sobre toda la arcada en tratamiento.
     * Azul (bueno) o rojo (malo). mapaPiezas: fdi -> {cx, esSuperior}.
     */
    function dibujarOrtodoncia(svg, aparatos, mapaPiezas, coloresOrto) {
        const grupo = crear("g", { id: "capa-ortodoncia" });

        function marcaExtremo(cx, y, color) {
            const l = 11;
            grupo.appendChild(crear("rect", {
                x: cx - l, y: y - l, width: 2 * l, height: 2 * l,
                fill: "#fff", stroke: color, "stroke-width": 2.4,
            }));
            grupo.appendChild(crear("line", { x1: cx - l, y1: y, x2: cx + l, y2: y, stroke: color, "stroke-width": 2 }));
            grupo.appendChild(crear("line", { x1: cx, y1: y - l, x2: cx, y2: y + l, stroke: color, "stroke-width": 2 }));
        }

        aparatos.forEach(function (aparato) {
            const info = coloresOrto[aparato.estado] || coloresOrto.bueno;
            const color = info.color;

            if (aparato.tipo === "fijo") {
                const desde = mapaPiezas[aparato.pieza_desde];
                const hasta = mapaPiezas[aparato.pieza_hasta];
                if (!desde || !hasta) return;
                const y = (desde.esSuperior ? ARRIBA : ABAJO).orto;
                grupo.appendChild(crear("line", {
                    x1: desde.cx, y1: y, x2: hasta.cx, y2: y,
                    stroke: color, "stroke-width": 3,
                }));
                marcaExtremo(desde.cx, y, color);
                marcaExtremo(hasta.cx, y, color);
            } else {
                const esSuperior = aparato.arcada === "superior";
                const piezas = esSuperior ? FILA_SUPERIOR_ACTUAL : FILA_INFERIOR_ACTUAL;
                if (!piezas || !piezas.length) return;
                const y = (esSuperior ? ARRIBA : ABAJO).orto;
                const amplitud = 9;
                let puntos = "";
                piezas.forEach(function (fdi, i) {
                    const info2 = mapaPiezas[fdi];
                    if (!info2) return;
                    const yy = y + (i % 2 === 0 ? -amplitud : amplitud);
                    puntos += `${info2.cx},${yy} `;
                });
                grupo.appendChild(crear("polyline", {
                    points: puntos.trim(), fill: "none",
                    stroke: color, "stroke-width": 3, "stroke-linejoin": "round",
                }));
            }
        });

        svg.appendChild(grupo);
    }

    // Filas actualmente dibujadas (se fijan en iniciar() según tipo de paciente),
    // las necesita dibujarOrtodoncia() para saber qué piezas abarca "removible".
    let FILA_SUPERIOR_ACTUAL = null;
    let FILA_INFERIOR_ACTUAL = null;

    // -----------------------------------------------------------------
    // 3. Inicialización
    // -----------------------------------------------------------------
    function iniciar() {
        const contenedor = document.getElementById("odontograma");
        if (!contenedor) return;   // la página actual no tiene odontograma

        const pacienteId = contenedor.dataset.pacienteId;
        const estados = JSON.parse(contenedor.dataset.estados || "{}");
        const caras = JSON.parse(contenedor.dataset.caras || "{}");
        const colores = JSON.parse(contenedor.dataset.colores || "{}");
        const nombresCara = JSON.parse(contenedor.dataset.nombresCara || "{}");
        let ortodoncia = JSON.parse(contenedor.dataset.ortodoncia || "[]");
        const coloresOrto = JSON.parse(contenedor.dataset.estadosOrto || "{}");
        const aviso = document.getElementById("odontograma-aviso");

        // Las filas vienen del servidor; en una dentición mixta cambian al marcar.
        let piezas = JSON.parse(contenedor.dataset.filas);
        const svg = crear("svg", { role: "group", "aria-label": "Odontograma del paciente" });
        contenedor.appendChild(svg);
        // Por pieza: los datos, lo que se dibuja y dónde está.
        const datos = {};
        let capas = {}, mapaPiezas = {};

        function construir() {
        FILA_SUPERIOR_ACTUAL = piezas.superior;
        FILA_INFERIOR_ACTUAL = piezas.inferior;
        const filas = [[repartir(piezas.superior), ARRIBA], [repartir(piezas.inferior), ABAJO]];
        const ancho = Math.max(ANCHO_MINIMO, filas[0][0].ancho + 2 * MARGEN, filas[1][0].ancho + 2 * MARGEN);
        svg.setAttribute("viewBox", `0 0 ${ancho} ${ALTO}`);
        svg.innerHTML = K.definiciones();
        svg.appendChild(crear("path", { class: "kd-eje-central", d: `M${ancho / 2} 8V${ALTO - 8}M${MARGEN / 2} ${ALTO / 2 - 1}H${ancho - MARGEN / 2}` }));

        capas = {};
        mapaPiezas = {};
        filas.forEach(function ([fila, nivel]) {
            const corrido = (ancho - fila.ancho) / 2;
            fila.lugares.forEach(function (p) {
                p.x += corrido;
                const espejo = K.mesialALaDerecha(p.fdi) ? -1 : 1;
                const poner = y => crear("g", { transform: `translate(${p.x} ${y}) scale(${espejo} ${nivel.signo})` });
                const frente = poner(nivel.cuello), arriba = poner(nivel.caras);
                arriba.setAttribute("class", "diente-arriba");
                svg.appendChild(frente);
                capas[p.fdi] = { frente, arriba };
                mapaPiezas[p.fdi] = { cx: p.x, esSuperior: nivel === ARRIBA };
                const info = estados[p.fdi] || {};
                if (!datos[p.fdi]) datos[p.fdi] = { estado: info.estado || "sano", perno: !!info.perno,
                                 endodoncia: info.endodoncia || "", caras: Object.assign({}, caras[p.fdi]) };
            });
            svg.appendChild(crear("path", {
                d: formaEncia(fila.lugares, nivel), "pointer-events": "none",
                fill: `url(#${nivel === ARRIBA ? "kdd-encia" : "kdd-encia-inf"})`,
            }));
            // Encima de la encía, lo que se toca.
            fila.lugares.forEach(function (p) {
                const g = crear("g", { class: "diente", "data-pieza": p.fdi, tabindex: "0", role: "button" });
                const desde = nivel === ARRIBA ? 46 : ALTO / 2 + 4;
                g.appendChild(crear("rect", { class: "zona-diente", x: p.x - p.w - 3, y: desde, width: p.w * 2 + 6, height: ALTO / 2 - 50, rx: 8 }));
                g.appendChild(capas[p.fdi].arriba);
                g.appendChild(crear("text", { class: "numero-pieza", x: p.x, y: nivel.numero })).textContent = p.fdi;
                svg.appendChild(g);
                capas[p.fdi].g = g;
                pintar(p.fdi);
            });
        });
        redibujarOrtodoncia();
        }

        function redibujarOrtodoncia() {
            const capaVieja = svg.querySelector("#capa-ortodoncia");
            if (capaVieja) capaVieja.remove();
            dibujarOrtodoncia(svg, ortodoncia, mapaPiezas, coloresOrto);
        }
        construir();

        // --- Pintado ---------------------------------------------------
        function pintar(fdi) {
            const d = datos[fdi], { g, frente, arriba } = capas[fdi];
            if (piezas.sin_salir.includes(Number(fdi))) {
                frente.innerHTML = K.frente(fdi, { estado: "sin_salir" });
                arriba.innerHTML = K.arriba(fdi, { estado: "sin_salir" });
                g.setAttribute("aria-label", `Pieza ${fdi}: todavía no sale`);
                return;
            }
            // Antes se podía marcar caries u obturado en la pieza entera.
            const entera = d.estado === "caries" || d.estado === "obturado";
            const vista = { estado: d.estado, perno: d.perno, endodoncia: d.endodoncia,
                            caras: entera ? { oclusal: d.estado } : d.estado === "sano" ? d.caras : {} };
            frente.innerHTML = K.frente(fdi, vista);
            arriba.innerHTML = K.arriba(fdi, vista);
            arriba.querySelectorAll(".cara-diente").forEach(function (cara) {
                const rotulo = crear("title", {});
                rotulo.textContent = `Pieza ${fdi} · ${nombresCara[cara.dataset.cara]}`;
                cara.appendChild(rotulo);
            });
            const marcas = Object.entries(vista.caras).filter(([, e]) => e !== "sano");
            const textos = d.estado !== "sano" ? [colores[d.estado].etiqueta]
                : marcas.map(([c, e]) => `${colores[e].etiqueta} en ${nombresCara[c]}`);
            if (d.endodoncia) textos.push("endodoncia " + d.endodoncia);
            if (d.perno) textos.push("con perno");
            g.dataset.estado = d.estado;
            g.classList.toggle("marcado", textos.length > 0);
            g.setAttribute("aria-label", `Pieza ${fdi}: ${(textos.join(", ") || "sana").toLowerCase()}`);
        }

        // --- Paleta ------------------------------------------------------
        // Cada botón dice a qué se aplica (data-nivel) y qué marca (data-estado).
        let pincel = "ver";
        let nivelPincel = "ver";
        const botones = document.querySelectorAll(".kd-pincel");
        botones.forEach(function (btn) {
            btn.addEventListener("click", function () {
                pincel = btn.dataset.estado;
                nivelPincel = btn.dataset.nivel;
                botones.forEach(function (b) {
                    b.classList.toggle("activo", b === btn);
                    b.setAttribute("aria-pressed", b === btn);
                });
            });
        });

        // La muestra de cada botón es el mismo dibujo que queda en el diente.
        document.querySelectorAll(".kd-pincel [data-muestra]").forEach(function (m) {
            m.innerHTML = `<svg viewBox="-60 -142 120 226" aria-hidden="true"><g transform="scale(-1 1)">${K.frente(16, JSON.parse(m.dataset.muestra))}</g></svg>`;
        });

        // --- Guardado ----------------------------------------------------
        function mostrarAviso(texto, esError) {
            if (!aviso) return;
            aviso.textContent = texto;
            aviso.classList.toggle("error", !!esError);
            aviso.classList.add("visible");
            clearTimeout(aviso._t);
            aviso._t = setTimeout(function () { aviso.classList.remove("visible"); }, esError ? 5000 : 1800);
        }

        /** Pinta el cambio al instante y lo guarda; si falla, lo deshace. */
        function guardar(fdi, ruta, cuerpo, cambiar, texto) {
            const antes = JSON.stringify(datos[fdi]);
            cambiar(datos[fdi]);
            if (JSON.stringify(datos[fdi]) === antes) return;
            pintar(fdi);
            function deshacer(mensaje) {
                datos[fdi] = JSON.parse(antes);
                pintar(fdi);
                mostrarAviso(mensaje, true);
            }
            fetch(`/odontograma/${pacienteId}${ruta}`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(Object.assign({ pieza: fdi }, cuerpo)),
            })
                .then(r => r.json())
                .then(function (data) {
                    if (!data.ok) return deshacer(data.error || "No se pudo guardar");
                    mostrarAviso(`Pieza ${fdi} · ${texto}`);
                    verPieza(fdi);
                })
                .catch(() => deshacer("No se pudo guardar. Revisa la conexión."));
        }

        /** Dentición mixta: el de leche pasa a permanente, y al revés. */
        function recambiar(fdi) {
            const salio = fdi >= 51 || piezas.sin_salir.includes(fdi);
            fetch(`/odontograma/${pacienteId}/recambio`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ pieza: fdi, salio }),
            })
                .then(r => r.json())
                .then(function (data) {
                    if (!data.ok) return mostrarAviso(data.error || "No se pudo guardar", true);
                    piezas = data.filas;
                    construir();
                    const n = fdi >= 51 ? fdi - 40 : fdi;
                    mostrarAviso(salio ? `Ya salió la pieza ${n}`
                        : n % 10 > 5 ? `La pieza ${n} todavía no sale` : `Vuelve el diente de leche ${n + 40}`);
                    if (selectArcada) selectArcada.dispatchEvent(new Event("change"));
                })
                .catch(() => mostrarAviso("No se pudo guardar. Revisa la conexión.", true));
        }

        function aplicar(fdi, cara) {
            const d = datos[fdi], nombre = (colores[pincel] || {}).etiqueta;
            if (nivelPincel === "recambio") return recambiar(fdi);
            if (piezas.sin_salir.includes(fdi)) {
                mostrarAviso(`La pieza ${fdi} todavía no sale. Si ya salió, márcala con «Cambiar diente».`, true);
                return;
            }
            if (nivelPincel === "cara") {
                if (d.estado !== "sano") {
                    mostrarAviso(`La pieza ${fdi} está marcada como «${colores[d.estado].etiqueta}». Márcala como sana para pintar una cara.`, true);
                } else if (!cara) {
                    mostrarAviso("Haz clic en una de las cinco caras, en la vista desde arriba.", true);
                } else {        // repetir la misma marca la quita
                    const estado = d.caras[cara] === pincel ? "sano" : pincel;
                    guardar(fdi, "/cara", { cara, estado }, x => { x.caras[cara] = estado; },
                            estado === "sano" ? "marca quitada" : `${nombre}: ${nombresCara[cara]}`);
                }
            } else if (nivelPincel === "endodoncia" || nivelPincel === "perno") {
                if (d.estado === "ausente" || d.estado === "implante") {
                    mostrarAviso(`La pieza ${fdi} está marcada como «${colores[d.estado].etiqueta}» y no tiene raíz.`, true);
                } else if (nivelPincel === "perno") {
                    const perno = !d.perno;
                    guardar(fdi, "/perno", { perno }, x => { x.perno = perno; }, perno ? "con perno" : "sin perno");
                } else {
                    const endodoncia = d.endodoncia === pincel ? "" : pincel;
                    guardar(fdi, "/endodoncia", { endodoncia }, x => { x.endodoncia = endodoncia; },
                            endodoncia ? "endodoncia " + (endodoncia === "hecha" ? "hecha" : "por hacer") : "sin endodoncia");
                }
            } else {
                guardar(fdi, "", { estado: pincel }, x => { x.estado = pincel; }, nombre);
            }
        }

        // --- Panel del diente --------------------------------------------
        const panel = document.getElementById("panel-diente");
        let elegida = null;

        function nodo(etiqueta, clase, texto) {
            const el = document.createElement(etiqueta);
            if (clase) el.className = clase;
            if (texto !== undefined) el.textContent = texto;
            return el;
        }
        const fecha = f => f.split("-").reverse().join("/");
        const soles = n => "S/ " + Number(n).toFixed(2);

        function seccion(titulo, filas, vacio) {
            const caja = nodo("section");
            caja.appendChild(nodo("h3", "", titulo));
            if (!filas.length) caja.appendChild(nodo("p", "kd-pista mb-0", vacio));
            filas.forEach(f => caja.appendChild(f));
            return caja;
        }

        // --- Fotos del diente --------------------------------------------
        function seccionFotos(fdi, fotos) {
            const caja = nodo("section", "fotos"), titulo = nodo("div", "cabeza");
            titulo.appendChild(nodo("h3", "mb-0", "Fotos y radiografías"));
            const botones = nodo("div", "d-flex gap-2");
            const subir = nodo("label", "btn btn-outline-secondary btn-sm mb-0", "Subir foto");
            const entrada = nodo("input", "visually-hidden");
            Object.assign(entrada, { type: "file", accept: "image/png,image/jpeg,image/webp", multiple: true });
            entrada.addEventListener("change", function () {
                const datos = new FormData();
                datos.append("pieza", fdi);
                Array.from(entrada.files).forEach(f => datos.append("imagenes", f));
                subir.firstChild.textContent = "Subiendo…";
                entrada.disabled = true;
                fetch(`/historial/${pacienteId}/foto`, { method: "POST", body: datos })
                    .then(r => r.json())
                    .then(d => mostrarAviso(d.error || "Foto guardada", !!d.error))
                    .catch(() => mostrarAviso("No se pudo subir la foto.", true))
                    .finally(() => { if (elegida === fdi) verPieza(fdi); });
            });
            subir.appendChild(entrada);
            botones.append(subir);
            titulo.appendChild(botones);
            caja.appendChild(titulo);
            if (!fotos.length) {
                caja.appendChild(nodo("p", "kd-pista mb-0", "Son opcionales. Con dos fotos también podrás compararlas en «Antes y después»."));
            }
            if (!fotos.length) return caja;
            const tira = nodo("div", "tira");
            fotos.forEach(function (f) {
                const enlace = nodo("a"), img = nodo("img");
                Object.assign(enlace, { href: f.url, target: "_blank", rel: "noopener" });
                Object.assign(img, { src: f.url, alt: `Pieza ${fdi}, ${fecha(f.fecha)}`, loading: "lazy" });
                enlace.append(img, nodo("span", "kd-pista", fecha(f.fecha)));
                tira.appendChild(enlace);
            });
            caja.appendChild(tira);
            return caja;
        }

        // --- Antes y después ---------------------------------------------
        /** El diente de frente y desde arriba, en un recuadro de medida = {ancho, raiz, corona, fondo}. */
        function lamina(momento, medida) {
            const fdi = momento.pieza, m = K.medidas(fdi), v = K.esSuperior(fdi) ? 1 : -1;
            const espejo = K.mesialALaDerecha(fdi) ? -1 : 1;
            const ancho = medida.ancho + 90, alto = medida.raiz + medida.corona + medida.fondo + 84;
            const cuello = medida.raiz + 22, caras = cuello + medida.corona + 34 + medida.fondo / 2;
            const y = n => v > 0 ? n : alto - n;
            const poner = (n, dibujo) => `<g transform="translate(${ancho / 2} ${y(n)}) scale(${espejo} ${v})">${dibujo}</g>`;
            const svg = crear("svg", { viewBox: `0 0 ${ancho} ${alto}`, role: "img", "aria-label": `Pieza ${fdi}: ${momento.texto}` });
            svg.innerHTML = poner(cuello, K.frente(fdi, momento.vista)) +
                `<path d="${formaEncia([{ x: ancho / 2, w: m.ancho / 2 + 10 }], { cuello: y(cuello), signo: v })}" fill="url(#${v > 0 ? "kdd-encia" : "kdd-encia-inf"})"/>` +
                poner(caras, K.arriba(fdi, momento.vista));
            return svg;
        }

        const cuando = m => m.fecha ? `${fecha(m.fecha)}, ${m.hora}` : "Al empezar";

        function abrirComparar(fdi, comparar, fotos) {
            const modal = document.getElementById("modalComparar"), { momentos, antes } = comparar;
            const figuras = modal.querySelectorAll("figure"), cambio = modal.querySelector("[data-comparar-que]");
            const hayDibujos = momentos.length > 1, hayFotos = fotos.length > 1;
            document.getElementById("tituloComparar").textContent = `Antes y después · Pieza ${fdi}`;
            const medida = {};
            momentos.forEach(function (m) {
                Object.entries(K.medidas(m.pieza)).forEach(([k, n]) => { medida[k] = Math.max(medida[k] || 0, n); });
            });

            function mostrar(que) {
                const lista = que === "fotos" ? fotos : momentos;
                cambio.querySelectorAll("button").forEach(function (b) {
                    b.classList.toggle("active", b.dataset.que === que);
                    b.setAttribute("aria-pressed", b.dataset.que === que);
                });
                figuras.forEach(function (figura, lado) {
                    const opciones = figura.querySelector("select"), lugar = figura.querySelector(".lamina");
                    const texto = figura.querySelector(".detalle");
                    opciones.replaceChildren(...lista.map((x, i) => new Option(
                        que === "fotos" ? `${fecha(x.fecha)} (foto ${i + 1})` : `${cuando(x)} · ${x.texto}`, i)));
                    opciones.value = lado ? lista.length - 1 : que === "fotos" ? 0 : antes;
                    opciones.onchange = function () {
                        const x = lista[opciones.value];
                        if (que === "fotos") {
                            const img = nodo("img");
                            Object.assign(img, { src: x.url, alt: `Pieza ${fdi}, ${fecha(x.fecha)}` });
                            lugar.replaceChildren(img);
                            texto.textContent = fecha(x.fecha);
                        } else {
                            lugar.replaceChildren(lamina(x, medida));
                            texto.replaceChildren(nodo("strong", "", x.texto), nodo("span", "kd-pista", cuando(x)));
                        }
                    };
                    opciones.onchange();
                });
            }
            cambio.hidden = !(hayDibujos && hayFotos);
            cambio.querySelectorAll("button").forEach(b => { b.onclick = () => mostrar(b.dataset.que); });
            mostrar(hayDibujos ? "dibujos" : "fotos");
            bootstrap.Modal.getOrCreateInstance(modal).show();
        }

        // Quien no tiene el módulo Presupuestos no ve precios ni la pestaña Cuenta.
        const veCuenta = Boolean(document.getElementById("tab-presupuesto"));

        /** El panel queda debajo del dibujo: se baja hasta él para que se note que abrió. */
        function mostrarPanel() {
            const quieto = matchMedia("(prefers-reduced-motion: reduce)").matches;
            panel.scrollIntoView({ behavior: quieto ? "auto" : "smooth", block: "start" });
        }

        function verPieza(fdi, bajar) {
            if (!panel) return;
            elegida = fdi;
            Object.entries(capas).forEach(([n, c]) => c.g.classList.toggle("elegido", Number(n) === fdi));
            fetch(`/odontograma/${pacienteId}/pieza/${fdi}`)
                .then(function (r) { if (!r.ok) throw new Error(); return r.json(); })
                .then(function (d) {
                    if (elegida !== fdi) return;      // ya se eligió otro diente
                    const hallazgos = d.hallazgos.map(function (h) {
                        const fila = nodo("div", "fila");
                        const texto = nodo("div");
                        texto.appendChild(nodo("strong", "", h.texto));
                        if (h.sugerido) {
                            texto.appendChild(nodo("div", "kd-pista", h.precio === null ? `Sugerido: ${h.sugerido}`
                                : `Sugerido: ${h.sugerido}, ${soles(h.precio)}`));
                        }
                        fila.appendChild(texto);
                        if (h.sugerido && veCuenta) {
                            const boton = nodo("button", "btn btn-primary btn-sm", "Pasar al presupuesto");
                            boton.type = "button";
                            boton.addEventListener("click", () => window.vincularAPresupuesto(fdi, h.sugerido, h.precio));
                            fila.appendChild(boton);
                        }
                        return fila;
                    });
                    const tratamientos = d.tratamientos.map(function (t) {
                        const fila = nodo("div", "fila"), texto = nodo("div");
                        texto.appendChild(nodo("strong", "", t.descripcion));
                        texto.appendChild(nodo("div", "kd-pista", `${fecha(t.fecha)} · ${soles(t.costo)}`));
                        fila.append(texto, nodo("span", "kd-estado " + t.estado.clase, t.estado.etiqueta));
                        return fila;
                    });
                    const historia = d.historia.map(function (h) {
                        const fila = nodo("div", "fila"), texto = nodo("div", "", h.texto);
                        fila.append(texto, nodo("span", "kd-pista", fecha(h.fecha) + (h.quien ? " · " + h.quien : "")));
                        return fila;
                    });
                    const cabeza = nodo("div", "cabeza");
                    cabeza.appendChild(nodo("h2", "", `Pieza ${fdi}`));
                    const otro = nodo("button", "btn btn-outline-secondary btn-sm", "Otro tratamiento");
                    otro.type = "button";
                    otro.addEventListener("click", () => window.vincularAPresupuesto(fdi, "", null));
                    const volver = nodo("button", "btn btn-outline-secondary btn-sm", "Elegir otro diente");
                    volver.type = "button";
                    volver.addEventListener("click", () => svg.scrollIntoView({ behavior: "smooth", block: "center" }));
                    const comparar = nodo("button", "btn btn-primary btn-sm", "Antes y después");
                    comparar.type = "button";
                    comparar.disabled = d.comparar.momentos.length < 2 && d.fotos.length < 2;
                    comparar.addEventListener("click", () => abrirComparar(fdi, d.comparar, d.fotos));
                    const acciones = nodo("div", "d-flex flex-wrap gap-2");
                    acciones.append(comparar);
                    if (veCuenta) acciones.append(otro);
                    acciones.append(volver);
                    cabeza.appendChild(acciones);
                    const cuerpo = nodo("div", "cuerpo");
                    cuerpo.append(seccion("Estado actual", hallazgos, "Sin nada marcado."));
                    if (veCuenta) cuerpo.append(seccion("Tratamientos", tratamientos, "Ninguno en el presupuesto."));
                    cuerpo.append(seccion("Cambios", historia, "Sin cambios anotados."));
                    const pista = nodo("p", "kd-pista", comparar.disabled
                        ? "«Antes y después» se activa apenas marques algo en este diente, por ejemplo una caries."
                        : "«Antes y después» compara cómo estaba este diente y cómo está ahora.");
                    panel.replaceChildren(cabeza, pista, cuerpo, seccionFotos(fdi, d.fotos));
                    if (bajar) mostrarPanel();
                })
                .catch(function () {
                    panel.replaceChildren(nodo("p", "mb-0", `No se pudo abrir la pieza ${fdi}. Actualiza la página e inténtalo otra vez.`));
                    if (bajar) mostrarPanel();
                });
        }

        function manejarClic(objetivo) {
            const g = objetivo.closest(".diente");
            if (!g) return;
            const fdi = Number(g.dataset.pieza), cara = objetivo.closest(".cara-diente");
            if (nivelPincel === "ver") verPieza(fdi, true);
            else aplicar(fdi, cara && cara.dataset.cara);
        }

        svg.addEventListener("click", function (e) { manejarClic(e.target); });

        // Accesibilidad: se puede recorrer con Tab y marcar con Enter o Espacio.
        svg.addEventListener("keydown", function (e) {
            if (e.key !== "Enter" && e.key !== " ") return;
            const g = e.target.closest(".diente");
            if (!g) return;
            e.preventDefault();
            manejarClic(e.target);
        });

        // --- Reiniciar odontograma -----------------------------------
        const btnReiniciar = document.getElementById("odontograma-reiniciar");
        if (btnReiniciar) {
            btnReiniciar.addEventListener("click", function () {
                const total = piezas.superior.length + piezas.inferior.length;
                if (!confirm(`Se marcarán las ${total} piezas como sanas. ¿Continuar?`)) return;
                fetch(`/odontograma/${pacienteId}/reiniciar`, { method: "POST" })
                    .then(function (r) { return r.json(); })
                    .then(function () {
                        Object.keys(datos).forEach(function (fdi) {
                            datos[fdi] = { estado: "sano", perno: false, endodoncia: "", caras: {} };
                            if (capas[fdi]) pintar(Number(fdi));
                        });
                        if (elegida) verPieza(elegida);
                        mostrarAviso("Odontograma reiniciado");
                    });
            });
        }

        // --- Tipo de mordida ------------------------------------------
        const selectMordida = document.getElementById("mordida-select");
        const avisoMordida = document.getElementById("mordida-aviso");
        if (selectMordida) {
            selectMordida.addEventListener("change", function () {
                const valor = selectMordida.value;
                fetch(`/pacientes/${pacienteId}/mordida`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ mordida: valor || null }),
                })
                    .then(function (r) { return r.json(); })
                    .then(function (data) {
                        if (!avisoMordida) return;
                        avisoMordida.textContent = data.ok ? "Guardado" : (data.error || "No se pudo guardar");
                        avisoMordida.classList.toggle("error", !data.ok);
                        avisoMordida.classList.add("visible");
                        clearTimeout(avisoMordida._t);
                        avisoMordida._t = setTimeout(function () {
                            avisoMordida.classList.remove("visible");
                        }, 1800);
                    });
            });
        }

        // --- Aparato ortodóntico ---------------------------------------
        const selectTipo = document.getElementById("orto-tipo");
        const selectDesde = document.getElementById("orto-desde");
        const selectHasta = document.getElementById("orto-hasta");
        const selectArcada = document.getElementById("orto-arcada");
        const selectEstadoOrto = document.getElementById("orto-estado");
        const camposFijo = document.getElementById("orto-campos-fijo");
        const listaOrto = document.getElementById("ortodoncia-lista");
        const btnAgregarOrto = document.getElementById("orto-agregar");
        const avisoOrto = document.getElementById("ortodoncia-aviso");

        if (selectTipo && selectDesde && selectHasta && selectArcada) {
            // "Desde"/"Hasta" solo muestran las piezas de la arcada elegida arriba.
            function poblarPiezasPorArcada() {
                const opciones = selectArcada.value === "superior" ? piezas.superior : piezas.inferior;
                const anteriorDesde = selectDesde.value;
                const anteriorHasta = selectHasta.value;
                selectDesde.innerHTML = "";
                selectHasta.innerHTML = "";
                opciones.forEach(function (fdi) {
                    selectDesde.appendChild(new Option(fdi, fdi));
                    selectHasta.appendChild(new Option(fdi, fdi));
                });
                if (opciones.includes(Number(anteriorDesde))) selectDesde.value = anteriorDesde;
                if (opciones.includes(Number(anteriorHasta))) selectHasta.value = anteriorHasta;
            }
            selectArcada.addEventListener("change", poblarPiezasPorArcada);
            poblarPiezasPorArcada();

            function actualizarCamposOrto() {
                const esFijo = selectTipo.value === "fijo";
                camposFijo.style.display = esFijo ? "flex" : "none";
            }
            selectTipo.addEventListener("change", actualizarCamposOrto);
            actualizarCamposOrto();

            function mostrarAvisoOrto(texto, esError) {
                if (!avisoOrto) return;
                avisoOrto.textContent = texto;
                avisoOrto.classList.toggle("error", !!esError);
                avisoOrto.classList.add("visible");
                clearTimeout(avisoOrto._t);
                avisoOrto._t = setTimeout(function () { avisoOrto.classList.remove("visible"); }, 1800);
            }

            function pintarListaOrto() {
                listaOrto.innerHTML = "";
                if (!ortodoncia.length) {
                    const vacio = document.createElement("span");
                    vacio.className = "small text-muted";
                    vacio.textContent = "Sin aparato de ortodoncia registrado.";
                    listaOrto.appendChild(vacio);
                    return;
                }
                ortodoncia.forEach(function (aparato) {
                    const fila = document.createElement("div");
                    fila.className = "d-flex align-items-center gap-2 small";

                    const muestra = document.createElement("span");
                    muestra.style.cssText = "width:12px;height:12px;border-radius:3px;display:inline-block;background:" +
                        (coloresOrto[aparato.estado] || coloresOrto.bueno).color;
                    fila.appendChild(muestra);

                    const texto = document.createElement("span");
                    const estadoTxt = (coloresOrto[aparato.estado] || {}).etiqueta || aparato.estado;
                    texto.textContent = aparato.tipo === "fijo"
                        ? `Fijo · piezas ${aparato.pieza_desde}–${aparato.pieza_hasta} · ${estadoTxt}`
                        : `Removible · arcada ${aparato.arcada} · ${estadoTxt}`;
                    fila.appendChild(texto);

                    const btnEliminar = document.createElement("button");
                    btnEliminar.type = "button";
                    btnEliminar.className = "btn btn-link btn-sm text-decoration-none p-0 text-muted";
                    btnEliminar.style.fontSize = ".76rem";
                    btnEliminar.textContent = "Eliminar";
                    btnEliminar.addEventListener("click", function () {
                        fetch(`/odontograma/ortodoncia/${aparato.id}`, { method: "DELETE" })
                            .then(function (r) { return r.json(); })
                            .then(function () {
                                ortodoncia = ortodoncia.filter(function (a) { return a.id !== aparato.id; });
                                pintarListaOrto();
                                redibujarOrtodoncia();
                                mostrarAvisoOrto("Aparato eliminado");
                            });
                    });
                    fila.appendChild(btnEliminar);

                    listaOrto.appendChild(fila);
                });
            }
            pintarListaOrto();

            if (btnAgregarOrto) {
                btnAgregarOrto.addEventListener("click", function () {
                    const tipo = selectTipo.value;
                    const cuerpo = { tipo, estado: selectEstadoOrto.value };
                    if (tipo === "fijo") {
                        cuerpo.pieza_desde = Number(selectDesde.value);
                        cuerpo.pieza_hasta = Number(selectHasta.value);
                    } else {
                        cuerpo.arcada = selectArcada.value;
                    }

                    fetch(`/odontograma/${pacienteId}/ortodoncia`, {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify(cuerpo),
                    })
                        .then(function (r) { return r.json(); })
                        .then(function (data) {
                            if (data.ok) {
                                ortodoncia.push(data.aparato);
                                pintarListaOrto();
                                redibujarOrtodoncia();
                                mostrarAvisoOrto("Aparato registrado");
                            } else {
                                mostrarAvisoOrto(data.error || "No se pudo guardar", true);
                            }
                        })
                        .catch(function () {
                            mostrarAvisoOrto("Sin conexión con el servidor", true);
                        });
                });
            }
        }
    }

    document.addEventListener("DOMContentLoaded", iniciar);
})();
