/* =====================================================================
   KrizDent — Odontograma interactivo

   Dibuja las 32 piezas permanentes (notación FDI) como SVG y guarda el
   estado de cada una en Supabase apenas se hace clic.

   Cómo funciona:
     1. Se elige un estado en la paleta ("pincel").
     2. Se hace clic en una pieza y esta toma ese estado.
     3. El cambio se envía al backend con fetch; no se recarga la página.

   TODAS las coordenadas son ajustables desde el objeto LAYOUT de abajo.
   ===================================================================== */

(function () {
    "use strict";

    // -----------------------------------------------------------------
    // 1. LAYOUT — ajusta aquí el tamaño y la posición del diagrama
    // -----------------------------------------------------------------
    // La arcada inferior es el reflejo exacto de la superior.
    const ALTURA = 326;
    const LAYOUT = {
        radioDiente: 15,       // mitad del lado del cuadro clickeable de cada pieza
        separacion: 7,         // espacio horizontal entre piezas
        margenIzq: 28,         // margen izquierdo del diagrama
        separacionArcadas: 16, // espacio extra entre el hemiarco derecho e izquierdo
        anchoDiente: 34,       // ancho del molar más grande; el resto es proporcional
        altoDiente: 30,        // alto de la corona
        altoRaiz: 46,          // alto de la raíz más larga (canino)
        // De afuera hacia la línea media: [ortodoncia] → raíz → corona → cuadro → número.
        ortoSuperiorY: 23,
        cuelloSuperiorY: 78,   // donde la corona se une a la raíz
        filaSuperiorY: 128,    // centro del cuadro clickeable
        numeroSuperiorY: 156,  // baseline del número
        cuelloInferiorY: ALTURA - 78,
        filaInferiorY: ALTURA - 128,
        numeroInferiorY: ALTURA - 148,
        ortoInferiorY: ALTURA - 23,
        alturaTotal: ALTURA,
    };

    // Orden de las piezas tal como se ven en un odontograma frente al paciente.
    // Arriba: cuadrante 1 (der. del paciente) | cuadrante 2 (izq. del paciente)
    // Abajo:  cuadrante 4                     | cuadrante 3
    // Adulto: dentición permanente, 32 piezas (8 por cuadrante).
    const FILA_SUPERIOR_ADULTO = [18, 17, 16, 15, 14, 13, 12, 11, 21, 22, 23, 24, 25, 26, 27, 28];
    const FILA_INFERIOR_ADULTO = [48, 47, 46, 45, 44, 43, 42, 41, 31, 32, 33, 34, 35, 36, 37, 38];
    // Niño: dentición temporal, 20 piezas (5 por cuadrante, sin premolares).
    const FILA_SUPERIOR_NINO = [55, 54, 53, 52, 51, 61, 62, 63, 64, 65];
    const FILA_INFERIOR_NINO = [85, 84, 83, 82, 81, 71, 72, 73, 74, 75];

    const SVG_NS = "http://www.w3.org/2000/svg";

    /** El último dígito del número FDI indica el tipo de pieza. La dentición
     *  temporal (piezas 51-85) no tiene premolares: solo incisivo/canino/molar. */
    function tipoDePieza(fdi) {
        const n = fdi % 10;
        const esTemporal = fdi >= 51;
        if (n <= 2) return "incisivo";
        if (n === 3) return "canino";
        if (esTemporal) return "molar";
        if (n <= 5) return "premolar";
        return "molar";
    }

    /** Las piezas de los cuadrantes 1, 2, 5 y 6 están en la arcada superior. */
    function esSuperiorFDI(fdi) {
        const cuadrante = Math.floor(fdi / 10);
        return cuadrante === 1 || cuadrante === 2 || cuadrante === 5 || cuadrante === 6;
    }

    // Ancho de cada corona respecto de la más ancha: un incisivo inferior mide
    // la mitad que un primer molar. Índice: último dígito FDI.
    const ANCHO_SUPERIOR = [0, .84, .68, .78, .74, .72, 1, .96, .86];
    const ANCHO_INFERIOR = [0, .56, .60, .72, .74, .76, 1.04, 1, .94];
    const ANCHO_TEMPORAL = [0, .72, .62, .74, .88, 1];
    // Largo de la raíz, también relativo.
    const LARGO_RAIZ = [0, .84, .82, 1, .88, .88, .86, .82, .70];

    function anchoPieza(fdi) {
        const n = fdi % 10;
        if (fdi >= 51) return ANCHO_TEMPORAL[n];
        return (esSuperiorFDI(fdi) ? ANCHO_SUPERIOR : ANCHO_INFERIOR)[n];
    }

    /** Mesial mira siempre a la línea media: a la derecha del dibujo en los
     *  cuadrantes 1, 4, 5 y 8, y a la izquierda en los demás. */
    function mesialALaDerecha(fdi) {
        return [1, 4, 5, 8].includes(Math.floor(fdi / 10));
    }

    /**
     * Silueta vestibular de la pieza (referencia visual, sin interacción).
     * Se describe en unidades propias: x de -1 (mesial) a 1 (distal); y de 0
     * (cuello) a 1 (borde), y de 0 a -1 hacia el ápice. Después se escala y se
     * espeja según el cuadrante, así cada forma se define una sola vez.
     */
    function formaCorona(fdi) {
        const tipo = tipoDePieza(fdi), n = fdi % 10, sup = esSuperiorFDI(fdi);
        if (tipo === "incisivo") {
            return sup
                ? "M-.66 0C-.8 .24-1 .5-.98 .84Q-.97 1-.8 1L.66 .99Q.97 .96 .98 .72C1 .48 .8 .22 .66 0C.4 -.16-.4 -.16-.66 0Z"
                : "M-.6 0C-.72 .25-.98 .55-.97 .9Q-.96 1-.84 1L.8 1Q.96 1 .97 .88C.98 .55 .72 .25 .6 0C.35 -.14-.35 -.14-.6 0Z";
        }
        if (tipo === "canino") {
            return "M-.64 0C-.8 .18-1 .4-.95 .64C-.78 .8-.42 .95-.1 1Q0 1.02 .1 .98C.45 .88 .78 .72 .96 .54C1 .36 .8 .16 .64 0C.4 -.18-.4 -.18-.64 0Z";
        }
        if (tipo === "premolar") {
            return "M-.68 0C-.86 .18-1 .4-.95 .7C-.8 .84-.38 .96-.08 1Q.02 1.01 .1 .99C.42 .94 .8 .82 .95 .68C1 .4 .86 .18 .68 0C.4 -.13-.4 -.13-.68 0Z";
        }
        // Molares: dos cúspides vestibulares; el primero inferior tiene tres.
        return !sup && (n === 6 || fdi >= 80 && n === 5 || fdi >= 70 && fdi < 80 && n === 5)
            ? "M-.8 0C-.94 .2-1.02 .5-.95 .8C-.86 .97-.66 1-.52 .97C-.42 .94-.36 .87-.3 .86C-.2 .9-.08 1 .08 .98C.24 .97 .34 .86 .42 .85C.54 .9 .68 .95 .8 .9C.94 .84 1.02 .5 .95 .3C.92 .18 .86 .1 .8 0C.5 -.1 .2 -.05 0 .03C-.2 -.05-.5 -.1-.8 0Z"
            : "M-.8 0C-.94 .2-1.02 .5-.95 .8C-.86 .98-.62 1.02-.44 .98C-.24 .94-.12 .85-.02 .84C.1 .87 .24 .98 .44 .97C.68 .96 .88 .9 .94 .74C1.02 .5 .92 .2 .8 0C.5 -.1 .2 -.05 0 .03C-.2 -.05-.5 -.1-.8 0Z";
    }

    /** Surcos y relieves: lo que hace que se lea como esmalte y no como un ícono. */
    function relieves(fdi) {
        const tipo = tipoDePieza(fdi), sup = esSuperiorFDI(fdi), n = fdi % 10;
        if (tipo === "incisivo") return ["M-.3 .94C-.34 .75-.33 .6-.26 .42", "M.3 .94C.34 .75 .32 .6 .26 .42"];
        if (tipo === "canino") return ["M-.02 .9C-.08 .65-.06 .4 0 .2"];
        if (tipo === "premolar") return ["M0 .9C-.05 .68-.04 .48 0 .3"];
        return !sup && n === 6
            ? ["M-.3 .86C-.28 .7-.3 .58-.27 .44", "M.42 .85C.4 .7 .42 .6 .39 .5"]
            : ["M-.02 .84C0 .68-.04 .55-.01 .4"];
    }

    /** Una raíz: de x0 a x1 en el cuello, con el ápice en ax y una leve curva. */
    function raiz(x0, x1, ax, largo) {
        const l = -largo, g = .1;
        return `M${x0} .08C${x0} ${l * .35} ${ax - g * 2} ${l * .7} ${ax - g} ${l * .95}` +
               `Q${ax} ${l * 1.03} ${ax + g} ${l * .95}C${ax + g * 1.8} ${l * .68} ${x1} ${l * .35} ${x1} .08Z`;
    }

    /** Lista de raíces, de atrás hacia adelante. */
    function formaRaices(fdi) {
        const tipo = tipoDePieza(fdi), n = fdi % 10, sup = esSuperiorFDI(fdi);
        const l = fdi >= 51 ? .8 : LARGO_RAIZ[n];
        if (tipo === "molar") {
            const abre = n === 8 ? .6 : 1;      // la cordal suele tener las raíces juntas
            return sup
                ? [raiz(-.34, .34, 0, l * 1.06),
                   raiz(-.76, -.08, -.5 * abre, l * .92),
                   raiz(.08, .76, .62 * abre, l * .88)]
                : [raiz(-.76, .02, -.42 * abre, l), raiz(-.02, .76, .6 * abre, l * .95)];
        }
        if (fdi === 14 || fdi === 24) return [raiz(-.1, .62, .36, l * .94), raiz(-.62, .22, -.22, l)];
        return [raiz(-.6, .6, .1, l)];
    }

    /** Dónde se ve cada cara en la silueta, para reflejar caries y obturaciones. */
    const MANCHA = {
        vestibular: "M-.26 .5C-.3 .36-.1 .3 .06 .33C.26 .36 .32 .5 .22 .6C.1 .72-.2 .7-.26 .5Z",
        oclusal: "M-.4 .88C-.3 .74-.1 .72 .04 .74C.24 .74 .38 .8 .4 .9C.2 .97-.2 .98-.4 .88Z",
        mesial: "M-.93 .56C-.8 .44-.62 .48-.6 .6C-.58 .74-.74 .84-.93 .76Z",
        distal: "M.93 .5C.8 .4 .62 .46 .6 .58C.58 .72 .74 .8 .93 .7Z",
    };

    function definirDegradados(svg) {
        const defs = crear("defs", {});
        [["kd-esmalte", [["0", "#EBDDBF"], [".35", "#F8F1E1"], ["1", "#FFFEFB"]]],
         ["kd-raiz", [["0", "#D9C398"], ["1", "#EBDDBD"]]]].forEach(function ([id, tonos]) {
            const d = crear("linearGradient", { id: id, x1: 0, y1: 0, x2: 0, y2: 1 });
            tonos.forEach(function ([donde, color]) { d.appendChild(crear("stop", { offset: donde, "stop-color": color })); });
            defs.appendChild(d);
        });
        svg.appendChild(defs);
    }

    function dibujarSilueta(fdi, cx, yCuello) {
        const sup = esSuperiorFDI(fdi);
        const g = crear("g", {
            class: "diente-silueta", "data-pieza": fdi, "data-estado": "sano", "pointer-events": "none",
        });
        const medio = LAYOUT.anchoDiente / 2 * anchoPieza(fdi) * (mesialALaDerecha(fdi) ? -1 : 1);
        const haciaBorde = sup ? 1 : -1;
        const trazo = { "vector-effect": "non-scaling-stroke" };
        const raices = crear("g", { transform: `translate(${cx} ${yCuello}) scale(${medio} ${haciaBorde * LAYOUT.altoRaiz})` });
        formaRaices(fdi).forEach(function (d) { raices.appendChild(crear("path", { class: "silueta-raiz", d: d, ...trazo })); });
        const corona = crear("g", { transform: `translate(${cx} ${yCuello}) scale(${medio} ${haciaBorde * LAYOUT.altoDiente})` });
        corona.appendChild(crear("path", { class: "silueta-corona", d: formaCorona(fdi), ...trazo }));
        relieves(fdi).forEach(function (d) { corona.appendChild(crear("path", { class: "silueta-relieve", d: d, ...trazo })); });
        Object.entries(MANCHA).forEach(function ([cara, d]) {
            corona.appendChild(crear("path", { class: "silueta-mancha", "data-cara-silueta": cara, d: d }));
        });
        g.appendChild(raices);
        g.appendChild(corona);
        return g;
    }

    function crear(tag, atributos) {
        const el = document.createElementNS(SVG_NS, tag);
        for (const [k, v] of Object.entries(atributos)) el.setAttribute(k, v);
        return el;
    }

    /**
     * Centro X de la pieza i-ésima de una fila, con hueco en la línea media.
     * porHemiarco: cuántas piezas hay antes del hueco (8 en adulto, 5 en niño).
     */
    function centroX(i, porHemiarco) {
        const { radioDiente: r, separacion: s, margenIzq, separacionArcadas } = LAYOUT;
        const paso = 2 * r + s;
        return margenIzq + r + i * paso + (i >= porHemiarco ? separacionArcadas : 0);
    }

    /**
     * Devuelve los 5 polígonos de las caras de una pieza: un cuadrado dividido
     * por una cruz en un centro (oclusal/incisal) y 4 triángulos (vestibular,
     * lingual, mesial, distal) — la notación clásica de un odontograma clínico.
     * Vestibular queda hacia afuera de la boca y mesial hacia la línea media.
     */
    function poligonosCaras(cx, cy, L, fdi) {
        const h = L / 2;
        const li = L * 0.21; // medio lado del cuadrado interior (oclusal)
        const p = function (x, y) { return `${x},${y}`; };

        const TL = [cx - h, cy - h], TR = [cx + h, cy - h];
        const BL = [cx - h, cy + h], BR = [cx + h, cy + h];
        const iTL = [cx - li, cy - li], iTR = [cx + li, cy - li];
        const iBL = [cx - li, cy + li], iBR = [cx + li, cy + li];

        const poligonos = {
            vestibular: [TL, TR, iTR, iTL].map(function (pt) { return p(pt[0], pt[1]); }).join(" "),
            lingual: [BL, BR, iBR, iBL].map(function (pt) { return p(pt[0], pt[1]); }).join(" "),
            mesial: [TL, BL, iBL, iTL].map(function (pt) { return p(pt[0], pt[1]); }).join(" "),
            distal: [TR, BR, iBR, iTR].map(function (pt) { return p(pt[0], pt[1]); }).join(" "),
            oclusal: [iTL, iTR, iBR, iBL].map(function (pt) { return p(pt[0], pt[1]); }).join(" "),
        };
        if (!esSuperiorFDI(fdi)) {
            [poligonos.vestibular, poligonos.lingual] = [poligonos.lingual, poligonos.vestibular];
        }
        if (mesialALaDerecha(fdi)) {
            [poligonos.mesial, poligonos.distal] = [poligonos.distal, poligonos.mesial];
        }
        return poligonos;
    }

    // -----------------------------------------------------------------
    // 2. Construcción del diagrama — de la línea media hacia afuera:
    //    número FDI → cuadro de caras clickeable → silueta anatómica (referencia).
    // -----------------------------------------------------------------
    function dibujarFila(svg, piezas, esSuperior, porHemiarco, nombresCara) {
        const mitadCaja = LAYOUT.radioDiente;
        const yCentro = esSuperior ? LAYOUT.filaSuperiorY : LAYOUT.filaInferiorY;
        const yNumero = esSuperior ? LAYOUT.numeroSuperiorY : LAYOUT.numeroInferiorY;
        const yCuello = esSuperior ? LAYOUT.cuelloSuperiorY : LAYOUT.cuelloInferiorY;
        const L = mitadCaja * 2;

        piezas.forEach(function (fdi, i) {
            const cx = centroX(i, porHemiarco);

            // La silueta va DENTRO del grupo de la pieza para que el diagrama se
            // lea como un solo diente: al pasar el mouse se resaltan juntos.
            const g = crear("g", {
                class: "diente",
                "data-pieza": fdi,
                "data-estado": "sano",
                "data-perno": "false",
                tabindex: "0",
                role: "button",
                "aria-label": `Pieza ${fdi}, estado sano`,
            });

            g.appendChild(dibujarSilueta(fdi, cx, yCuello));

            // --- Cuadro de caras clickeable -------------------------------
            g.appendChild(crear("rect", {
                class: "borde-diente",
                x: cx - mitadCaja, y: yCentro - mitadCaja, width: L, height: L,
                rx: 2,
            }));

            const caras = poligonosCaras(cx, yCentro, L, fdi);
            Object.entries(caras).forEach(function ([nombre, puntos]) {
                const poligono = crear("polygon", {
                    class: "cara-diente",
                    "data-cara": nombre,
                    "data-estado": "sano",
                    points: puntos,
                });
                // Tooltip nativo: saber qué sector se está por marcar sin adivinar.
                const rotulo = crear("title", {});
                rotulo.textContent = `Pieza ${fdi} · ${(nombresCara || {})[nombre] || nombre}`;
                poligono.appendChild(rotulo);
                g.appendChild(poligono);
            });

            // Aspa que marca la pieza ausente (oculta por CSS hasta que aplique)
            const d = mitadCaja * 0.85;
            const aspa = crear("g", { class: "marca-ausente", "pointer-events": "none" });
            aspa.appendChild(crear("line", { x1: cx - d, y1: yCentro - d, x2: cx + d, y2: yCentro + d }));
            aspa.appendChild(crear("line", { x1: cx + d, y1: yCentro - d, x2: cx - d, y2: yCentro + d }));
            g.appendChild(aspa);

            // Marca de perno: un mango con cabeza redondeada apoyado en el cuello
            // de la pieza (oculta por CSS hasta que la pieza tenga con_perno = true).
            const signo = esSuperior ? -1 : 1;
            const yBordeCuello = yCentro + signo * mitadCaja;
            const yCabeza = yBordeCuello + signo * 6.5;
            const grupoPerno = crear("g", { class: "marca-perno", "pointer-events": "none" });
            grupoPerno.appendChild(crear("line", {
                class: "perno-mango",
                x1: cx, y1: yBordeCuello,
                x2: cx, y2: yBordeCuello + signo * 4,
            }));
            grupoPerno.appendChild(crear("ellipse", {
                class: "perno-cabeza",
                cx: cx + 0.6, cy: yCabeza, rx: 2.3, ry: 3.1,
                transform: `rotate(${signo * 18} ${cx + 0.6} ${yCabeza})`,
            }));
            g.appendChild(grupoPerno);

            // Número FDI, entre el cuadro y la línea media.
            g.appendChild(crear("text", {
                class: "numero-pieza",
                x: cx,
                y: yNumero,
            })).textContent = fdi;

            svg.appendChild(g);
        });
    }

    function dibujarEjes(svg, totalPiezas, porHemiarco, filaSuperior, filaInferior) {
        const { margenIzq, numeroSuperiorY, numeroInferiorY, alturaTotal } = LAYOUT;
        const xMedio = (centroX(porHemiarco - 1, porHemiarco) + centroX(porHemiarco, porHemiarco)) / 2;
        const derecha = centroX(totalPiezas - 1, porHemiarco) + LAYOUT.radioDiente;
        const izquierda = centroX(0, porHemiarco) - LAYOUT.radioDiente;
        const yMedio = (numeroSuperiorY + numeroInferiorY) / 2;

        // Fondo tenue por arcada: separa visualmente maxilar de mandíbula sin
        // meter ruido; los cuadrantes quedan definidos por la línea media.
        [[17, yMedio - 7], [yMedio + 7, alturaTotal - 17]].forEach(function (par) {
            svg.appendChild(crear("rect", {
                class: "kd-banda-arcada",
                x: izquierda - 8, y: par[0],
                width: derecha - izquierda + 16, height: par[1] - par[0],
                rx: 9,
            }));
        });

        // Línea media vertical
        svg.appendChild(crear("line", {
            class: "kd-eje-central",
            x1: xMedio, y1: 6,
            x2: xMedio, y2: alturaTotal - 6,
        }));
        // Línea horizontal que separa arcada superior de inferior
        svg.appendChild(crear("line", {
            class: "kd-eje-central",
            x1: izquierda - 8, y1: yMedio,
            x2: derecha + 8, y2: yMedio,
        }));

        // Rótulo del rango FDI de cada cuadrante, en las cuatro esquinas.
        const centroIzq = (centroX(0, porHemiarco) + centroX(porHemiarco - 1, porHemiarco)) / 2;
        const centroDer = (centroX(porHemiarco, porHemiarco) + centroX(totalPiezas - 1, porHemiarco)) / 2;
        const ultimo = totalPiezas - 1;
        [
            [centroIzq, 13, `${filaSuperior[0]}–${filaSuperior[porHemiarco - 1]}`],
            [centroDer, 13, `${filaSuperior[porHemiarco]}–${filaSuperior[ultimo]}`],
            [centroIzq, alturaTotal - 5, `${filaInferior[0]}–${filaInferior[porHemiarco - 1]}`],
            [centroDer, alturaTotal - 5, `${filaInferior[porHemiarco]}–${filaInferior[ultimo]}`],
        ].forEach(function (r) {
            svg.appendChild(crear("text", {
                class: "kd-cuadrante-rotulo", x: r[0], y: r[1],
            })).textContent = r[2];
        });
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
            const l = 5;
            grupo.appendChild(crear("rect", {
                x: cx - l, y: y - l, width: 2 * l, height: 2 * l,
                fill: "#fff", stroke: color, "stroke-width": 1.2,
            }));
            grupo.appendChild(crear("line", { x1: cx - l, y1: y, x2: cx + l, y2: y, stroke: color, "stroke-width": 1 }));
            grupo.appendChild(crear("line", { x1: cx, y1: y - l, x2: cx, y2: y + l, stroke: color, "stroke-width": 1 }));
        }

        aparatos.forEach(function (aparato) {
            const info = coloresOrto[aparato.estado] || coloresOrto.bueno;
            const color = info.color;

            if (aparato.tipo === "fijo") {
                const desde = mapaPiezas[aparato.pieza_desde];
                const hasta = mapaPiezas[aparato.pieza_hasta];
                if (!desde || !hasta) return;
                const y = desde.esSuperior ? LAYOUT.ortoSuperiorY : LAYOUT.ortoInferiorY;
                grupo.appendChild(crear("line", {
                    x1: desde.cx, y1: y, x2: hasta.cx, y2: y,
                    stroke: color, "stroke-width": 1.4,
                }));
                marcaExtremo(desde.cx, y, color);
                marcaExtremo(hasta.cx, y, color);
            } else {
                const esSuperior = aparato.arcada === "superior";
                const piezas = esSuperior ? FILA_SUPERIOR_ACTUAL : FILA_INFERIOR_ACTUAL;
                if (!piezas || !piezas.length) return;
                const y = esSuperior ? LAYOUT.ortoSuperiorY : LAYOUT.ortoInferiorY;
                const amplitud = 4;
                let puntos = "";
                piezas.forEach(function (fdi, i) {
                    const info2 = mapaPiezas[fdi];
                    if (!info2) return;
                    const yy = y + (i % 2 === 0 ? -amplitud : amplitud);
                    puntos += `${info2.cx},${yy} `;
                });
                grupo.appendChild(crear("polyline", {
                    points: puntos.trim(), fill: "none",
                    stroke: color, "stroke-width": 1.4, "stroke-linejoin": "round",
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
        const esNino = contenedor.dataset.tipoPaciente === "nino";
        const estados = JSON.parse(contenedor.dataset.estados || "{}");
        const caras = JSON.parse(contenedor.dataset.caras || "{}");
        const colores = JSON.parse(contenedor.dataset.colores || "{}");
        const nombresCara = JSON.parse(contenedor.dataset.nombresCara || "{}");
        let ortodoncia = JSON.parse(contenedor.dataset.ortodoncia || "[]");
        const coloresOrto = JSON.parse(contenedor.dataset.estadosOrto || "{}");
        const aviso = document.getElementById("odontograma-aviso");

        const filaSuperior = esNino ? FILA_SUPERIOR_NINO : FILA_SUPERIOR_ADULTO;
        const filaInferior = esNino ? FILA_INFERIOR_NINO : FILA_INFERIOR_ADULTO;
        const porHemiarco = esNino ? 5 : 8;
        const totalPiezas = filaSuperior.length;
        FILA_SUPERIOR_ACTUAL = filaSuperior;
        FILA_INFERIOR_ACTUAL = filaInferior;

        const anchoTotal = centroX(totalPiezas - 1, porHemiarco) + LAYOUT.margenIzq + LAYOUT.radioDiente;

        const svg = crear("svg", {
            viewBox: `0 0 ${anchoTotal} ${LAYOUT.alturaTotal}`,
            xmlns: SVG_NS,
            role: "group",
            "aria-label": "Odontograma del paciente",
        });

        definirDegradados(svg);
        dibujarEjes(svg, totalPiezas, porHemiarco, filaSuperior, filaInferior);
        dibujarFila(svg, filaSuperior, true, porHemiarco, nombresCara);
        dibujarFila(svg, filaInferior, false, porHemiarco, nombresCara);
        contenedor.appendChild(svg);

        // Mapa fdi -> {cx, esSuperior}, para ubicar los extremos de los aparatos.
        const mapaPiezas = {};
        filaSuperior.forEach(function (fdi, i) { mapaPiezas[fdi] = { cx: centroX(i, porHemiarco), esSuperior: true }; });
        filaInferior.forEach(function (fdi, i) { mapaPiezas[fdi] = { cx: centroX(i, porHemiarco), esSuperior: false }; });

        function redibujarOrtodoncia() {
            const capaVieja = svg.querySelector("#capa-ortodoncia");
            if (capaVieja) capaVieja.remove();
            dibujarOrtodoncia(svg, ortodoncia, mapaPiezas, coloresOrto);
        }
        redibujarOrtodoncia();

        // --- Pintado ---------------------------------------------------
        // Nivel pieza: sano/ausente/corona → toda la pieza toma un solo color
        // y se oculta la distinción por cara mientras dure ese estado.
        function pintarPieza(fdi, estado) {
            const g = svg.querySelector(`.diente[data-pieza="${fdi}"]`);
            if (!g) return;
            const info = colores[estado] || colores.sano;
            g.dataset.estado = estado;
            g.classList.toggle("marcado", estado !== "sano");
            g.setAttribute("aria-label", `Pieza ${fdi}, estado ${info.etiqueta.toLowerCase()}`);

            // La silueta anatómica (corona + raíz) refleja el mismo estado:
            // "ausente" apaga toda la silueta, "remanente_radicular" apaga
            // solo la corona y resalta la raíz.
            const silueta = svg.querySelector(`.diente-silueta[data-pieza="${fdi}"]`);
            if (silueta) silueta.dataset.estado = estado;

            if (estado === "sano") {
                // Vuelven a verse los colores individuales de cada cara.
                g.querySelectorAll(".cara-diente").forEach(function (poligono) {
                    const infoC = colores[poligono.dataset.estado] || colores.sano;
                    poligono.style.fill = infoC.color;
                });
            } else {
                g.querySelectorAll(".cara-diente").forEach(function (poligono) {
                    poligono.style.fill = info.color;
                });
            }
        }

        // Nivel cara: caries/obturado → solo el sector donde se hizo clic.
        function pintarCara(fdi, cara, estado) {
            const g = svg.querySelector(`.diente[data-pieza="${fdi}"]`);
            if (!g) return;
            const poligono = g.querySelector(`.cara-diente[data-cara="${cara}"]`);
            if (!poligono) return;
            poligono.dataset.estado = estado;
            const mancha = g.querySelector(`[data-cara-silueta="${cara}"]`);
            if (mancha) mancha.style.fill = estado === "sano" ? "none" : (colores[estado] || {}).color || "none";
            // Si la pieza está marcada como ausente/corona, ese color manda
            // visualmente; el cambio de cara igual se guarda por debajo.
            if (g.dataset.estado === "sano") {
                const info = colores[estado] || colores.sano;
                poligono.style.fill = info.color;
            }
        }

        // Perno: independiente del estado, solo cambia una marca visual.
        function pintarPerno(fdi, tienePerno) {
            const g = svg.querySelector(`.diente[data-pieza="${fdi}"]`);
            if (!g) return;
            g.dataset.perno = tienePerno ? "true" : "false";
        }

        // Estado inicial que llegó desde la base de datos
        Object.entries(caras).forEach(function ([fdi, porCara]) {
            Object.entries(porCara).forEach(function ([cara, estado]) {
                pintarCara(fdi, cara, estado);
            });
        });
        Object.entries(estados).forEach(function ([fdi, info]) {
            pintarPieza(fdi, info.estado);
            pintarPerno(fdi, info.perno);
        });

        // --- Paleta de estados ("pincel") ------------------------------
        // Cada botón trae su nivel (data-nivel="pieza" o "cara") además del estado.
        let pincel = "caries";
        let nivelPincel = "cara";
        const botones = document.querySelectorAll(".kd-pincel");
        botones.forEach(function (btn) {
            btn.addEventListener("click", function () {
                pincel = btn.dataset.estado;
                nivelPincel = btn.dataset.nivel;
                botones.forEach(function (b) { b.classList.remove("activo"); });
                btn.classList.add("activo");
            });
        });
        const inicial = document.querySelector(`.kd-pincel[data-estado="${pincel}"]`);
        if (inicial) inicial.classList.add("activo");

        // --- Guardado ----------------------------------------------------
        function mostrarAviso(texto, esError) {
            if (!aviso) return;
            aviso.textContent = texto;
            aviso.classList.toggle("error", !!esError);
            aviso.classList.add("visible");
            clearTimeout(aviso._t);
            aviso._t = setTimeout(function () { aviso.classList.remove("visible"); }, 1800);
        }

        function aplicarPieza(g) {
            const fdi = g.dataset.pieza;
            const anterior = g.dataset.estado;
            if (anterior === pincel) return;

            pintarPieza(fdi, pincel);   // respuesta visual inmediata

            fetch(`/odontograma/${pacienteId}`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ pieza: Number(fdi), estado: pincel }),
            })
                .then(function (r) { return r.json(); })
                .then(function (data) {
                    if (data.ok) {
                        mostrarAviso(`Pieza ${fdi} guardada`);
                    } else {
                        pintarPieza(fdi, anterior);
                        mostrarAviso(data.error || "No se pudo guardar", true);
                    }
                })
                .catch(function () {
                    pintarPieza(fdi, anterior);
                    mostrarAviso("Sin conexión con el servidor", true);
                });
        }

        function aplicarCara(fdi, poligono) {
            const cara = poligono.dataset.cara;
            const anterior = poligono.dataset.estado;
            if (anterior === pincel) return;

            pintarCara(fdi, cara, pincel);   // respuesta visual inmediata

            fetch(`/odontograma/${pacienteId}/cara`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ pieza: Number(fdi), cara, estado: pincel }),
            })
                .then(function (r) { return r.json(); })
                .then(function (data) {
                    const nombreCara = nombresCara[cara] || cara;
                    if (data.ok) {
                        mostrarAviso(`Pieza ${fdi} · ${nombreCara} guardada`);
                    } else {
                        pintarCara(fdi, cara, anterior);
                        mostrarAviso(data.error || "No se pudo guardar", true);
                    }
                })
                .catch(function () {
                    pintarCara(fdi, cara, anterior);
                    mostrarAviso("Sin conexión con el servidor", true);
                });
        }

        function aplicarPerno(g) {
            const fdi = g.dataset.pieza;
            const anterior = g.dataset.perno === "true";
            const nuevo = !anterior;

            pintarPerno(fdi, nuevo);   // respuesta visual inmediata

            fetch(`/odontograma/${pacienteId}/perno`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ pieza: Number(fdi), perno: nuevo }),
            })
                .then(function (r) { return r.json(); })
                .then(function (data) {
                    if (data.ok) {
                        mostrarAviso(`Pieza ${fdi} · ${nuevo ? "con perno" : "sin perno"}`);
                    } else {
                        pintarPerno(fdi, anterior);
                        mostrarAviso(data.error || "No se pudo guardar", true);
                    }
                })
                .catch(function () {
                    pintarPerno(fdi, anterior);
                    mostrarAviso("Sin conexión con el servidor", true);
                });
        }

        function manejarClic(objetivo) {
            const g = objetivo.closest(".diente");
            if (!g) return;

            if (nivelPincel === "cara") {
                const poligono = objetivo.closest(".cara-diente");
                if (poligono) aplicarCara(g.dataset.pieza, poligono);
            } else if (nivelPincel === "perno") {
                aplicarPerno(g);
            } else {
                aplicarPieza(g);
            }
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
                const total = filaSuperior.length + filaInferior.length;
                if (!confirm(`Se marcarán las ${total} piezas como sanas. ¿Continuar?`)) return;
                fetch(`/odontograma/${pacienteId}/reiniciar`, { method: "POST" })
                    .then(function (r) { return r.json(); })
                    .then(function () {
                        svg.querySelectorAll(".diente").forEach(function (g) {
                            g.querySelectorAll(".cara-diente").forEach(function (poligono) {
                                poligono.dataset.estado = "sano";
                            });
                            pintarPieza(g.dataset.pieza, "sano");
                            pintarPerno(g.dataset.pieza, false);
                        });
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
                const piezas = selectArcada.value === "superior" ? filaSuperior : filaInferior;
                const anteriorDesde = selectDesde.value;
                const anteriorHasta = selectHasta.value;
                selectDesde.innerHTML = "";
                selectHasta.innerHTML = "";
                piezas.forEach(function (fdi) {
                    selectDesde.appendChild(new Option(fdi, fdi));
                    selectHasta.appendChild(new Option(fdi, fdi));
                });
                if (piezas.includes(Number(anteriorDesde))) selectDesde.value = anteriorDesde;
                if (piezas.includes(Number(anteriorHasta))) selectHasta.value = anteriorHasta;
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
