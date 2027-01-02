/* =====================================================================
   KrizDent — Periodontograma

   La carta es el dibujo y el mando de abajo es el teclado. Siempre hay un
   sitio elegido: se escribe su medida y pasa solo al siguiente, en el orden
   en que se sondea la boca (por fuera de un extremo al otro, y de vuelta
   por dentro). También se puede hacer clic en cualquier sitio.

   Escala: 10 unidades del dibujo = 1 mm, la misma de dientes.js. Por eso la
   barra de cada sitio llega sobre la raíz justo hasta donde entró la sonda.
   ===================================================================== */
(function () {
    "use strict";

    const caja = document.getElementById("periodontograma");
    if (!caja) return;
    const K = window.KDDientes, { filas, datos, anterior } = JSON.parse(caja.dataset.carta);
    const form = document.getElementById("form-periodonto"), mando = document.getElementById("pg-mando");
    const porId = id => document.getElementById(id);
    const MARCAS = ["sangrado", "supuracion", "placa"];
    const color = mm => mm >= 6 ? "#D23B3B" : mm >= 4 ? "#E08A1E" : "#2E8B6E";

    const caraVacia = () => ({ furca: "", anchura: null, sangrado: [false, false, false], supuracion: [false, false, false],
                               placa: [false, false, false], margen: [null, null, null], sondaje: [null, null, null] });
    const sinSalir = fdi => filas.sin_salir.includes(fdi);
    const piezas = [...filas.superior, ...filas.inferior].filter(p => !sinSalir(p));
    piezas.forEach(function (fdi) {
        const d = datos[fdi] || {};
        datos[fdi] = { ausencia: false, implante: false, movilidad: "", pronostico: "", ...d,
                       vestibular: { ...caraVacia(), ...d.vestibular }, palatina: { ...caraVacia(), ...d.palatina } };
    });
    const conFurca = fdi => K.tipo(fdi) === "molar" || fdi === 14 || fdi === 24;

    // ----- Medidas del dibujo --------------------------------------------
    const todas = [...filas.superior, ...filas.inferior].map(K.medidas);
    const RAIZ = Math.max(...todas.map(m => m.raiz)) + 10, CORONA = Math.max(...todas.map(m => m.corona));
    const NUMEROS = 62, CENTRO = 62, ROTULO = 128, LINEA_MEDIA = 22, SEPARACION = 9, MINIMO = 64;
    const ALTO = 2 * (NUMEROS + RAIZ + CORONA) + CENTRO;
    const CUELLO = [NUMEROS + RAIZ, ALTO - NUMEROS - RAIZ];      // franja de arriba y de abajo

    function repartir(fila) {
        let x = ROTULO;
        return fila.map(function (fdi, i) {
            if (i === fila.length / 2) x += LINEA_MEDIA;
            const w = K.medidas(fdi).ancho, col = Math.max(w, MINIMO), lugar = { fdi, x: x + col / 2, w: w / 2, col };
            x += col + SEPARACION;
            return lugar;
        });
    }
    const arcadas = ["superior", "inferior"].map(function (nombre) {
        const lugares = repartir(filas[nombre]), ultimo = lugares[lugares.length - 1];
        return { nombre, lugares, ancho: ultimo.x + ultimo.col / 2 + 12,
                 caras: nombre === "superior" ? ["vestibular", "palatina"] : ["palatina", "vestibular"] };
    });
    const ANCHO = Math.max(...arcadas.map(a => a.ancho));
    const sitioX = (p, i) => p.x + (i - 1) * p.w * .62;
    const numeroX = (p, i) => p.x + (i - 1) * p.col * .31;

    // ----- Orden en que se recorre la boca -------------------------------
    function recorrido() {
        const orden = [];
        arcadas.forEach(function (a) {
            [["vestibular", 1], ["palatina", -1]].forEach(function ([cara, sentido]) {
                const fila = a.lugares.map(p => p.fdi).filter(f => !sinSalir(f) && !datos[f].ausencia);
                const vuelta = fila.flatMap(fdi => [0, 1, 2].map(i => ({ fdi, cara, i })));
                orden.push(...(sentido > 0 ? vuelta : vuelta.reverse()));
            });
        });
        return orden;
    }
    const mismo = (a, b) => a && b && a.fdi === b.fdi && a.cara === b.cara && a.i === b.i;

    // ----- Dibujo ---------------------------------------------------------
    /** Curva suave que pasa por todos los puntos. */
    function curva(p) {
        let d = `M${p[0][0]} ${p[0][1]}`;
        for (let i = 0; i < p.length - 1; i++) {
            const a = p[i - 1] || p[i], b = p[i], c = p[i + 1], e = p[i + 2] || c;
            d += `C${b[0] + (c[0] - a[0]) / 6} ${b[1] + (c[1] - a[1]) / 6} ${c[0] - (e[0] - b[0]) / 6} ${c[1] - (e[1] - b[1]) / 6} ${c[0]} ${c[1]}`;
        }
        return d;
    }

    /** Borde de la encía: baja o sube en cada sitio según su retracción. */
    function encia(lugares, cara, cuello, v) {
        const puntos = [];
        lugares.forEach(function (p, n) {
            const d = datos[p.fdi], falta = !d || d.ausencia;
            const y = i => falta ? -6 : -10 * (d[cara].margen[i] || 0) - (i === 1 ? 6 : 0);
            const previa = puntos[puntos.length - 1];
            if (previa) {       // la papila, entre dos dientes
                const x = (lugares[n - 1].x + lugares[n - 1].col / 2 + p.x - p.col / 2) / 2;
                puntos.push([x, (previa[1] + y(0)) / 2 + (falta || lugares[n - 1].falta ? 2 : 17)]);
            } else puntos.push([p.x - p.col / 2 - 10, y(0) + 12]);
            p.falta = falta;
            [0, 1, 2].forEach(i => puntos.push([sitioX(p, i), y(i)]));
        });
        const u = lugares[lugares.length - 1];
        puntos.push([u.x + u.col / 2 + 10, puntos[puntos.length - 1][1] + 12]);
        const fondo = -RAIZ * .6, en = puntos.map(([x, y]) => [x, cuello + v * y]);
        return `<path d="${curva(en)}L${en[en.length - 1][0]} ${cuello + v * fondo}L${en[0][0]} ${cuello + v * fondo}Z" ` +
               `fill="url(#${v > 0 ? "kdd-encia" : "kdd-encia-inf"})"/>`;
    }

    const gota = (x, y) => `<path d="M${x} ${y - 13}C${x + 4} ${y - 5} ${x + 8} ${y - 1} ${x + 8} ${y + 4}A8 8 0 0 1 ${x - 8} ${y + 4}C${x - 8} ${y - 1} ${x - 4} ${y - 5} ${x} ${y - 13}Z" fill="#C92A2A" stroke="#fff" stroke-width="2"/>`;

    function sitio(p, cara, i, cuello, v) {
        const c = datos[p.fdi][cara], x = sitioX(p, i), mm = c.sondaje[i];
        const borde = -10 * (c.margen[i] || 0) - (i === 1 ? 6 : 0), y = n => cuello + v * n;
        let s = "";
        if (mm !== null) {
            const a = Math.min(y(borde), y(borde - mm * 10)), r = Math.min(p.w * .24, 11);
            s += `<rect x="${x - r}" y="${a}" width="${2 * r}" height="${mm * 10}" rx="4" fill="${color(mm)}" fill-opacity=".78" stroke="#fff" stroke-width="1.6"/>`;
        }
        let n = borde + 15;
        const poner = (dibujo, alto) => { s += dibujo(y(n)); n += alto; };
        if (c.sangrado[i]) poner(a => gota(x, a), 21);
        if (c.supuracion[i]) poner(a => `<circle cx="${x}" cy="${a}" r="7" fill="#E3B21C" stroke="#fff" stroke-width="2"/>`, 17);
        if (c.placa[i]) poner(a => `<circle cx="${x}" cy="${a}" r="7" fill="#8E5BA6" stroke="#fff" stroke-width="2"/>`, 17);
        return s;
    }

    function franja(a, lado) {
        const cara = a.caras[lado], cuello = CUELLO[lado], v = lado ? -1 : 1;
        const yProf = lado ? ALTO - 8 : 22, yRet = lado ? ALTO - 36 : 50;
        let dientes = "", medidas = "", textos = "", zonas = "";
        a.lugares.forEach(function (p) {
            const d = datos[p.fdi], espejo = K.mesialALaDerecha(p.fdi) ? -1 : 1;
            const estado = !d ? "sin_salir" : d.ausencia ? "ausente" : d.implante ? "implante" : "sano";
            dientes += `<g transform="translate(${p.x} ${cuello}) scale(${espejo} ${v})">${K.frente(p.fdi, { estado }, cara === "palatina")}</g>`;
            if (!d) return;
            if (d.ausencia) {
                zonas += `<rect class="sitio" data-sitio="${p.fdi}|${cara}|1" x="${p.x - p.col / 2}" y="${lado ? ALTO / 2 : 0}" width="${p.col}" height="${ALTO / 2}"/>`;
                return;
            }
            const c = d[cara];
            [0, 1, 2].forEach(function (i) {
                medidas += sitio(p, cara, i, cuello, v);
                const mm = c.sondaje[i], r = c.margen[i], x = numeroX(p, i), ancho = p.col / 3;
                textos += `<text class="mm" x="${x}" y="${yProf}" ${mm === null ? 'fill="#B4C0C8"' : `fill="${color(mm)}"`}>${mm === null ? "·" : mm}</text>` +
                          `<text class="ret" x="${x}" y="${yRet}">${r === null ? "" : r < 0 ? "−" + -r : r}</text>`;
                zonas += `<rect class="sitio" data-sitio="${p.fdi}|${cara}|${i}" x="${p.x + (i - 1.5) * ancho}" y="${lado ? ALTO / 2 : 0}" width="${ancho}" height="${ALTO / 2}"/>`;
            });
            if (c.furca) {
                const y = cuello - v * 34;
                medidas += `<path d="M${p.x - 13} ${y + v * 11}H${p.x + 13}L${p.x} ${y - v * 12}Z" fill="#fff" stroke="#D23B3B" stroke-width="3" stroke-linejoin="round"/>` +
                           `<text class="furca" x="${p.x}" y="${y + (v > 0 ? 8 : 4)}">${c.furca}</text>`;
            }
        });
        const nombre = cara === "vestibular" ? "Por fuera" : "Por dentro";
        const clinico = cara === "vestibular" ? "vestibular" : a.nombre === "superior" ? "palatino" : "lingual";
        return dientes + encia(a.lugares, cara, cuello, v) + medidas + textos +
            `<text class="rotulo" x="0" y="${cuello - v * 40}">${nombre}</text><text class="rotulo chico" x="0" y="${cuello - v * 40 + 22}">${clinico}</text>` +
            `<text class="rotulo chico" x="0" y="${yProf}">Profundidad</text><text class="rotulo chico" x="0" y="${yRet}">Retracción</text>` + zonas;
    }

    const lienzos = arcadas.map(function (a) {
        const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
        svg.setAttribute("viewBox", `0 -4 ${ANCHO} ${ALTO + 8}`);
        svg.setAttribute("role", "group");
        svg.setAttribute("aria-label", a.nombre === "superior" ? "Dientes de arriba" : "Dientes de abajo");
        const titulo = document.createElement("h2");
        titulo.textContent = a.nombre === "superior" ? "Arriba" : "Abajo";
        caja.append(titulo, svg);
        return svg;
    });

    function dibujar() {
        arcadas.forEach(function (a, n) {
            const corrido = (ANCHO - a.ancho) / 2, yNumero = ALTO / 2;
            const numeros = a.lugares.map(function (p) {
                const d = datos[p.fdi], extra = d && !d.ausencia && d.movilidad ? `movilidad ${d.movilidad}` : "";
                return `<text class="pieza${actual && actual.fdi === p.fdi ? " elegida" : ""}" x="${p.x}" y="${yNumero + (extra ? 0 : 8)}">${p.fdi}</text>` +
                       (extra ? `<text class="extra" x="${p.x}" y="${yNumero + 20}">${extra}</text>` : "");
            }).join("");
            lienzos[n].innerHTML = (n ? "" : K.definiciones()) +
                `<g transform="translate(${corrido} 0)">${franja(a, 0)}${franja(a, 1)}${numeros}${cursor(a)}</g>`;
        });
    }

    function cursor(a) {
        const p = actual && a.lugares.find(l => l.fdi === actual.fdi);
        if (!p) return "";
        const lado = a.caras.indexOf(actual.cara), falta = datos[p.fdi].ausencia, ancho = falta ? p.col : p.col / 3;
        const x = falta ? p.x - p.col / 2 : p.x + (actual.i - 1.5) * ancho, alto = ALTO / 2 - CENTRO / 2;
        return `<rect class="cursor" x="${x}" y="${lado ? ALTO - alto : -3}" width="${ancho}" height="${alto + 3}" rx="6"/>`;
    }

    // ----- El mando -------------------------------------------------------
    let actual = recorrido()[0] || null, campo = "sondaje", ultimo = null, tocado = false;

    /** A quién se le pone la marca: al recién medido, o al que se eligió con un clic. */
    const marcable = () => ultimo || actual;
    const lugarDe = s => s.i === 1 ? "al centro" : (s.i === 2) === K.mesialALaDerecha(s.fdi) ? "hacia adelante (mesial)" : "hacia atrás (distal)";
    const ladoDe = s => s.cara === "vestibular" ? "por fuera" : "por dentro";

    function teclas() {
        const valores = campo === "sondaje" ? [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12] : [-3, -2, -1, 0, 1, 2, 3, 4, 5, 6, 7, 8];
        const botones = valores.map(function (n) {
            const b = document.createElement("button");
            b.type = "button";
            b.textContent = n < 0 ? "−" + -n : n;
            if (campo === "sondaje") b.style.setProperty("--tono", color(n));
            b.addEventListener("click", () => medir(n));
            return b;
        });
        const borrar = document.createElement("button");
        borrar.type = "button";
        borrar.className = "borrar";
        borrar.textContent = "Borrar";
        borrar.addEventListener("click", borrarMedida);
        porId("pg-teclas").replaceChildren(...botones, borrar);
        porId("pg-pregunta").textContent = campo === "sondaje" ? "¿Cuántos milímetros entró la sonda?"
            : "¿Cuánto bajó la encía? 0 si está en su sitio, con − si cubre de más.";
        mando.querySelectorAll("[data-campo]").forEach(b => {
            b.classList.toggle("active", b.dataset.campo === campo);
            b.setAttribute("aria-pressed", b.dataset.campo === campo);
        });
    }

    function pintarMando() {
        const d = actual && datos[actual.fdi], m = marcable();
        porId("pg-pieza").textContent = d ? `Diente ${actual.fdi}` : "Sin dientes por medir";
        porId("pg-sitio").textContent = !d ? "" : d.ausencia ? "No tiene este diente" : `${ladoDe(actual)}, ${lugarDe(actual)}`;
        const bloqueado = !d || d.ausencia;
        mando.querySelectorAll("#pg-teclas button, [data-marca]").forEach(b => { b.disabled = bloqueado && !ultimo; });
        porId("pg-marcable").textContent = bloqueado && !ultimo ? "" : ultimo
            ? `En el que acabas de medir (diente ${m.fdi}, ${datos[m.fdi][m.cara][campo][m.i]} mm):` : "En este sitio:";
        mando.querySelectorAll("[data-marca]").forEach(function (b) {
            const si = !!m && datos[m.fdi][m.cara][b.dataset.marca][m.i];
            b.classList.toggle("activo", si);
            b.setAttribute("aria-pressed", si);
        });
        if (!d) return;
        mando.querySelectorAll("[data-diente]").forEach(function (e) {
            if (e.type === "checkbox") e.checked = d[e.dataset.diente];
            else if (e !== document.activeElement) e.value = d[e.dataset.diente];
        });
        mando.querySelectorAll("[data-cara]").forEach(function (e) {
            if (e !== document.activeElement) e.value = d[actual.cara][e.dataset.cara] ?? "";
        });
        mando.querySelector("[data-solo-furca]").hidden = !conFurca(actual.fdi);
    }

    // ----- Resumen --------------------------------------------------------
    function resumir() {
        const r = { sitios: 0, medidos: 0, placa: 0, sangrado: 0, medias: 0, profundas: 0, dientes: [] };
        piezas.forEach(function (fdi) {
            const d = datos[fdi];
            if (d.ausencia) return;
            r.sitios += 6;
            let peor = 0;
            [d.vestibular, d.palatina].forEach(c => [0, 1, 2].forEach(function (i) {
                r.placa += c.placa[i];
                r.sangrado += c.sangrado[i];
                const mm = c.sondaje[i];
                if (mm === null) return;
                r.medidos++;
                if (mm >= 6) r.profundas++; else if (mm >= 4) r.medias++;
                peor = Math.max(peor, mm);
            }));
            if (peor >= 4) r.dientes.push([fdi, peor]);
        });
        return r;
    }

    function pintarResumen() {
        const r = resumir(), pct = n => r.sitios ? Math.round(n / r.sitios * 100) : 0;
        const antes = n => anterior ? `antes ${n}` : "";
        const filas = [
            ["Medidos", `${r.medidos} de ${r.sitios}`, r.medidos === r.sitios ? "examen completo" : "sitios"],
            ["Sangrado", `${pct(r.sangrado)} %`, anterior ? antes(Math.round(anterior.indice_sangrado) + " %") : "lo sano es menos de 10 %"],
            ["Placa", `${pct(r.placa)} %`, antes(anterior && Math.round(anterior.indice_placa) + " %")],
            ["Bolsas de 4 a 5 mm", r.medias, antes(anterior && anterior.bolsas_medias)],
            ["Bolsas de 6 mm o más", r.profundas, antes(anterior && anterior.bolsas_profundas)],
        ];
        const lista = filas.map(function ([nombre, valor, pista]) {
            const caja = document.createElement("div"), dt = document.createElement("dt"), dd = document.createElement("dd");
            dt.textContent = nombre;
            dd.textContent = valor;
            if (pista) dd.append(Object.assign(document.createElement("small"), { textContent: pista }));
            caja.append(dt, dd);
            return caja;
        });
        const caja = document.createElement("div"), dt = document.createElement("dt"), dd = document.createElement("dd");
        caja.className = "dientes";
        dt.textContent = "Dientes con bolsas";
        r.dientes.forEach(function ([fdi, peor]) {
            const b = document.createElement("button");
            b.type = "button";
            b.textContent = fdi;
            b.style.setProperty("--tono", color(peor));
            b.title = `Hasta ${peor} mm`;
            b.addEventListener("click", () => ir(peorSitio(fdi)));
            dd.append(b);
        });
        if (!r.dientes.length) dd.textContent = r.medidos ? "Ninguno" : "Falta medir";
        caja.append(dt, dd);
        porId("pg-resumen").replaceChildren(...lista, caja);
    }

    function peorSitio(fdi) {
        return ["vestibular", "palatina"].flatMap(cara => [0, 1, 2].map(i => ({ fdi, cara, i })))
            .reduce((a, b) => (datos[fdi][b.cara].sondaje[b.i] || 0) > (datos[fdi][a.cara].sondaje[a.i] || 0) ? b : a);
    }

    // ----- Acciones -------------------------------------------------------
    function refrescar(cambio) {
        if (cambio) { tocado = true; pintarResumen(); }
        dibujar();
        pintarMando();
    }

    function aLaVista() {
        const c = caja.querySelector(".cursor");
        if (!c) return;
        const r = c.getBoundingClientRect(), libre = innerHeight - mando.offsetHeight;
        const arriba = document.querySelector(".kd-sidebar"), tapa = arriba && arriba.offsetWidth >= innerWidth ? arriba.offsetHeight : 0;
        if (r.top < tapa || r.bottom > libre) {
            scrollBy({ top: r.top - tapa - Math.max(8, (libre - tapa - r.height) / 2), behavior: "smooth" });
        }
        const v = caja.getBoundingClientRect();
        if (r.left < v.left + 40 || r.right > v.right - 40) caja.scrollBy({ left: r.left - v.left - v.width / 2, behavior: "smooth" });
    }

    function ir(s) {
        if (!s) return;
        actual = s;
        ultimo = null;
        refrescar();
        aLaVista();
    }

    function mover(paso) {
        const orden = recorrido(), n = orden.findIndex(s => mismo(s, actual));
        ir(orden[n < 0 ? 0 : Math.min(orden.length - 1, Math.max(0, n + paso))]);
    }

    function medir(mm) {
        if (!actual || datos[actual.fdi].ausencia) return;
        const medido = actual, orden = recorrido(), n = orden.findIndex(s => mismo(s, actual));
        datos[medido.fdi][medido.cara][campo][medido.i] = mm;
        actual = orden[n + 1] || actual;
        ultimo = medido;
        refrescar(true);
        aLaVista();
    }

    function borrarMedida() {
        const s = ultimo || actual;
        if (!s) return;
        datos[s.fdi][s.cara][campo][s.i] = null;
        actual = s;
        ultimo = null;
        refrescar(true);
    }

    function marcar(cual) {
        const s = marcable();
        if (!s || datos[s.fdi].ausencia) return;
        const lista = datos[s.fdi][s.cara][cual];
        lista[s.i] = !lista[s.i];
        refrescar(true);
    }

    caja.addEventListener("click", function (e) {
        const zona = e.target.closest("[data-sitio]");
        if (!zona) return;
        if (document.activeElement) document.activeElement.blur();      // los números vuelven a la carta
        const [fdi, cara, i] = zona.dataset.sitio.split("|");
        ir({ fdi: Number(fdi), cara, i: Number(i) });
    });
    mando.addEventListener("click", function (e) {
        const b = e.target.closest("button");
        if (!b) return;
        if (b.dataset.mover) mover(Number(b.dataset.mover));
        if (b.dataset.marca) marcar(b.dataset.marca);
        if (b.dataset.campo) { campo = b.dataset.campo; ultimo = null; teclas(); pintarMando(); }
    });
    mando.addEventListener("input", function (e) {
        const { diente, cara } = e.target.dataset;
        if (!actual || !diente && !cara) return;
        const d = datos[actual.fdi], v = e.target.type === "checkbox" ? e.target.checked : e.target.value;
        if (cara === "anchura") d[actual.cara].anchura = v === "" ? null : Number(v);
        else if (cara) d[actual.cara][cara] = v;
        else d[diente] = v;
        ultimo = null;
        refrescar(true);
    });

    // Con el teclado: números, flechas, S sangra, P placa, U pus.
    let espera = null;
    document.addEventListener("keydown", function (e) {
        if (e.ctrlKey || e.altKey || e.metaKey || e.target.matches("textarea, select, input:not([type=checkbox])")) return;
        const tecla = e.key.toLowerCase(), listo = () => { e.preventDefault(); };
        if (/^\d$/.test(tecla)) {
            listo();
            if (espera) {               // venía un 1: puede ser 10, 11, 12…
                clearTimeout(espera);
                espera = null;
                if (Number(tecla) <= 5) return medir(10 + Number(tecla));
                medir(1);
            } else if (tecla === "1") {
                espera = setTimeout(() => { espera = null; medir(1); }, 450);
                return;
            }
            if (tecla !== "0" || campo === "margen") medir(Number(tecla));
        } else if (tecla === "arrowright" || tecla === "arrowleft") {
            listo();
            const derecha = tecla === "arrowright", vuelta = actual && actual.cara === "palatina";
            mover(derecha !== vuelta ? 1 : -1);
        } else if (tecla === "backspace" || tecla === "delete") { listo(); borrarMedida(); }
        else if ("spu".includes(tecla)) { listo(); marcar({ s: "sangrado", p: "placa", u: "supuracion" }[tecla]); }
    });

    form.addEventListener("submit", function () {
        form.elements.datos.value = JSON.stringify(Object.fromEntries(piezas.map(p => [p, datos[p]])));
        tocado = false;
    });
    form.elements.notas.addEventListener("input", () => { tocado = true; });
    addEventListener("beforeunload", e => { if (tocado) e.preventDefault(); });

    teclas();
    pintarResumen();
    refrescar();
})();
