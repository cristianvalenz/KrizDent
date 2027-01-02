/* =====================================================================
   Dibujo de los dientes del odontograma (formas propias, en SVG).

   Cada pieza se dibuja con las medidas promedio de la anatomía dental, en
   décimas de milímetro: dos vistas, de frente (corona y raíz) y desde
   arriba (las cinco caras, que son las que se marcan).

   En la vista de frente, x va de mesial (-) a distal (+) e y del cuello (0)
   al borde (+) o al ápice (-). Una sola forma sirve para los cuatro
   cuadrantes: después se espeja.
   ===================================================================== */
window.KDDientes = (function () {
    "use strict";

    // [ancho, alto de corona, largo de raíz, fondo vestíbulo-lingual] por
    // último dígito FDI. El ancho es el mesiodistal.
    const SUPERIOR = [0, [86, 105, 130, 70], [66, 92, 130, 62], [76, 102, 168, 80], [71, 86, 140, 92],
                      [68, 85, 140, 92], [102, 76, 128, 112], [94, 73, 118, 110], [86, 68, 108, 100]];
    const INFERIOR = [0, [54, 90, 125, 60], [59, 94, 138, 64], [69, 108, 158, 76], [71, 87, 142, 78],
                      [73, 82, 145, 84], [112, 77, 138, 104], [105, 73, 128, 102], [99, 70, 110, 96]];
    const TEMPORAL_SUP = [0, [68, 62, 100, 54], [54, 58, 108, 48], [70, 66, 128, 66], [74, 56, 98, 84], [90, 60, 104, 98]];
    const TEMPORAL_INF = [0, [44, 54, 92, 44], [48, 56, 98, 46], [58, 64, 112, 56], [80, 62, 94, 74], [100, 60, 104, 90]];

    const cuadrante = fdi => Math.floor(fdi / 10);
    const esSuperior = fdi => [1, 2, 5, 6].includes(cuadrante(fdi));
    const mesialALaDerecha = fdi => [1, 4, 5, 8].includes(cuadrante(fdi));
    const esTemporal = fdi => fdi >= 51;

    function tipo(fdi) {
        const n = fdi % 10;
        if (n <= 2) return "incisivo";
        if (n === 3) return "canino";
        return !esTemporal(fdi) && n <= 5 ? "premolar" : "molar";
    }

    function medidas(fdi) {
        const sup = esSuperior(fdi), n = fdi % 10;
        const t = esTemporal(fdi) ? (sup ? TEMPORAL_SUP : TEMPORAL_INF) : (sup ? SUPERIOR : INFERIOR);
        const [ancho, corona, raiz, fondo] = t[n];
        return { ancho, corona, raiz, fondo };
    }

    // ----- Formas de frente, en proporción: x de -1 a 1, y de 0 a 1 -------
    const CORONAS = {
        centralSup: "M-.7 .02C-.78 .2-.98 .5-1 .82C-1.01 .95-.95 1-.82 1C-.3 1.015 .3 1.01 .74 .985C.92 .97 1 .9 .99 .76C.97 .48 .82 .2 .7 .02C.46 -.15-.44 -.16-.7 .02Z",
        lateralSup: "M-.66 .02C-.76 .2-.97 .48-.98 .8C-.98 .94-.9 .99-.76 .995C-.3 1.01 .2 1 .6 .96C.86 .92 .98 .82 .97 .66C.95 .42 .8 .2 .66 .02C.44 -.16-.42 -.17-.66 .02Z",
        incisivoInf: "M-.6 .02C-.7 .24-.94 .56-.97 .9C-.97 .98-.92 1-.82 1L.8 1C.92 1 .97 .97 .96 .88C.93 .56 .7 .24 .6 .02C.38 -.14-.38 -.14-.6 .02Z",
        caninoSup: "M-.64 .02C-.76 .16-.99 .36-.97 .6C-.95 .7-.6 .84-.26 .96C-.12 1.01 .04 1.01 .16 .95C.5 .8 .9 .64 .98 .52C1.02 .34 .78 .16 .64 .02C.42 -.18-.42 -.18-.64 .02Z",
        caninoInf: "M-.62 .02C-.74 .2-.93 .44-.94 .7C-.93 .8-.56 .9-.24 .98C-.1 1.01 .02 1 .14 .95C.5 .82 .88 .7 .95 .58C.98 .38 .76 .18 .62 .02C.4 -.17-.4 -.17-.62 .02Z",
        premolarSup: "M-.66 .02C-.8 .16-1 .4-.97 .68C-.94 .78-.62 .87-.3 .95C-.1 1.01 .1 1.01 .28 .94C.6 .85 .94 .76 .97 .65C1 .4 .8 .16 .66 .02C.42 -.13-.42 -.13-.66 .02Z",
        premolarInf: "M-.64 .02C-.8 .2-1 .44-.97 .72C-.94 .82-.6 .88-.28 .95C-.08 1.01 .08 1.01 .24 .95C.56 .87 .92 .8 .96 .7C1 .44 .8 .2 .64 .02C.4 -.11-.4 -.11-.64 .02Z",
        molarSup: "M-.78 .02C-.9 .18-1.01 .46-.97 .74C-.95 .87-.76 .97-.54 .99C-.34 1-.16 .9-.02 .87C.12 .9 .28 .98 .46 .97C.7 .95 .92 .86 .95 .7C1 .44 .9 .18 .78 .02C.54 -.07 .2 -.06 0 .03C-.2 -.06-.54 -.07-.78 .02Z",
        molarInf3: "M-.8 .02C-.93 .2-1.02 .48-.98 .78C-.96 .92-.78 .99-.62 .98C-.48 .97-.38 .89-.3 .88C-.2 .9-.08 .99 .1 .98C.26 .97 .36 .88 .46 .87C.56 .9 .68 .93 .8 .88C.94 .8 1.01 .5 .95 .28C.92 .16 .86 .08 .8 .02C.52 -.08 .2 -.05 0 .04C-.2 -.05-.52 -.08-.8 .02Z",
        molarInf: "M-.8 .02C-.93 .2-1.02 .48-.98 .76C-.96 .91-.72 1-.5 .98C-.3 .96-.12 .88 0 .87C.12 .88 .3 .96 .5 .95C.74 .93 .93 .86 .96 .72C1.01 .46 .92 .2 .8 .02C.52 -.08 .2 -.05 0 .04C-.2 -.05-.52 -.08-.8 .02Z",
    };

    function formaCorona(fdi) {
        const sup = esSuperior(fdi), n = fdi % 10, t = tipo(fdi);
        if (t === "incisivo") return CORONAS[sup ? (n === 1 ? "centralSup" : "lateralSup") : "incisivoInf"];
        if (t === "molar") return CORONAS[sup ? "molarSup" : n === 6 || (esTemporal(fdi) && n === 5) ? "molarInf3" : "molarInf"];
        return CORONAS[t + (sup ? "Sup" : "Inf")];
    }

    /** Una raíz del cuello (x0, x1) al ápice (ax), con el tercio final curvo. */
    function raiz(x0, x1, ax, largo) {
        const c = (x0 + x1) / 2, m = (x1 - x0) / 2;
        const p = (t, lado) => c + (ax - c) * t * t + lado * m * (1 - .62 * t ** 1.5);
        return {
            forma: `M${x0} .1C${p(.1, -1)} ${-.18 * largo} ${p(.4, -1)} ${-.5 * largo} ${p(.78, -1)} ${-.8 * largo}` +
                   `C${ax - m * .3} ${-.95 * largo} ${ax - m * .14} ${-largo} ${ax + m * .06} ${-largo}` +
                   `C${ax + m * .28} ${-.99 * largo} ${ax + m * .34} ${-.93 * largo} ${p(.78, 1)} ${-.8 * largo}` +
                   `C${p(.4, 1)} ${-.5 * largo} ${p(.1, 1)} ${-.18 * largo} ${x1} .1Z`,
            conducto: `M${c * .55} .34C${c * .8} .1 ${p(.3, 0)} ${-.3 * largo} ${p(.6, 0)} ${-.6 * largo}` +
                      `S${ax} ${-.84 * largo} ${ax + m * .04} ${-.93 * largo}`,
        };
    }

    /** porDentro: la raíz palatina, que por fuera queda detrás, pasa adelante. */
    function raices(fdi, porDentro) {
        if (porDentro) return raices(fdi).reverse();
        const sup = esSuperior(fdi), n = fdi % 10, t = tipo(fdi);
        if (t === "molar") {
            const abre = esTemporal(fdi) ? 1.25 : n === 8 ? .55 : n === 7 ? .8 : 1;
            return sup
                ? [raiz(-.3, .36, .04, 1), raiz(-.76, -.04, -.52 * abre, .93), raiz(.06, .76, .64 * abre, .88)]
                : [raiz(-.78, .04, -.4 * abre, 1), raiz(-.02, .78, .6 * abre, .95)];
        }
        if (t === "premolar" && sup && n === 4) return [raiz(-.08, .6, .34, .93), raiz(-.62, .2, -.16, 1)];
        return [raiz(-.64, .64, t === "canino" ? .16 : .12, 1)];
    }

    // Relieve de la corona: [x, y, radio x, radio y, intensidad] de cada lóbulo.
    function lobulos(fdi) {
        switch (tipo(fdi)) {
            case "incisivo": return [[-.5, .62, .28, .42, .75], [.02, .56, .24, .46, .55], [.5, .6, .24, .4, .45]];
            case "canino": return [[-.06, .52, .34, .5, .8], [-.58, .46, .2, .3, .35]];
            case "premolar": return [[-.04, .52, .4, .44, .8]];
            default: return [[-.5, .56, .36, .44, .8], [.44, .54, .34, .4, .6]];
        }
    }

    function surcos(fdi) {
        const n = fdi % 10, sup = esSuperior(fdi);
        switch (tipo(fdi)) {
            case "incisivo": return ["M-.25 .93C-.3 .76-.27 .6-.2 .46", "M.27 .92C.31 .76 .28 .6 .22 .46"];
            case "canino": return ["M-.36 .84C-.4 .66-.36 .5-.28 .36", "M.36 .8C.38 .64 .34 .5 .28 .36"];
            case "premolar": return ["M-.46 .86C-.48 .7-.44 .56-.38 .44", "M.46 .84C.48 .7 .44 .56 .38 .44"];
            default: return !sup && (n === 6 || esTemporal(fdi) && n === 5)
                ? ["M-.3 .89C-.27 .72-.31 .56-.28 .4", "M.46 .88C.43 .72 .46 .6 .42 .46"]
                : ["M-.01 .88C.02 .7-.03 .54 0 .36"];
        }
    }

    // ----- Vista desde arriba: contorno, en proporción (y-: vestibular) ----
    function formaArriba(fdi) {
        const sup = esSuperior(fdi), n = fdi % 10;
        switch (tipo(fdi)) {
            case "incisivo": return sup
                ? "M-.96 -.34C-.9 -.78-.5 -.98 0 -.98C.5 -.98 .9 -.78 .96 -.34C.9 .26 .5 .96 0 .98C-.5 .96-.9 .26-.96 -.34Z"
                : "M-.94 -.3C-.84 -.8-.46 -.98 0 -.98C.46 -.98 .84 -.8 .94 -.3C.88 .36 .44 .97 0 .98C-.44 .97-.88 .36-.94 -.3Z";
            case "canino": return "M-.97 -.14C-.84 -.7-.4 -.99-.04 -.99C.38 -.99 .84 -.66 .96 -.1C.9 .44 .46 .97 0 .98C-.46 .97-.92 .44-.97 -.14Z";
            case "premolar": return sup
                ? "M-.92 -.42C-.84 -.84-.44 -.99 0 -.99C.44 -.99 .84 -.84 .92 -.42C.9 -.1 .8 .14 .78 .44C.7 .84 .36 .99 0 .99C-.36 .99-.7 .84-.78 .44C-.8 .14-.9 -.1-.92 -.42Z"
                : "M-.95 -.2C-.92 -.74-.5 -.99 0 -.99C.5 -.99 .92 -.74 .95 -.2C.96 .5 .56 .98 0 .98C-.56 .98-.96 .5-.95 -.2Z";
            default: return sup
                ? "M-.95 -.4C-.95 -.84-.72 -.99-.4 -.98C-.2 -.97-.1 -.9 .02 -.9C.16 -.9 .3 -.96 .48 -.93C.8 -.88 .95 -.64 .92 -.28C.9 0 .98 .3 .93 .58C.86 .92 .56 1 .3 .97C.14 .95 .06 .9-.08 .92C-.3 .97-.62 1-.82 .8C-1 .6-.94 .1-.95 -.4Z"
                : n === 6 || esTemporal(fdi) && n === 5
                    ? "M-.96 -.2C-.98 -.7-.8 -.96-.56 -.96C-.42 -.96-.36 -.9-.26 -.9C-.14 -.92-.02 -.98 .14 -.96C.28 -.94 .36 -.86 .48 -.84C.78 -.8 .97 -.44 .96 0C.96 .5 .86 .9 .52 .95C.3 .98 .14 .9 0 .9C-.16 .92-.34 .99-.58 .96C-.9 .9-.96 .4-.96 -.2Z"
                    : "M-.96 -.1C-.98 -.66-.82 -.94-.5 -.97C-.3 -.98-.14 -.9 0 -.9C.14 -.9 .3 -.97 .5 -.94C.82 -.9 .96 -.58 .95 -.06C.96 .5 .84 .9 .5 .95C.3 .97 .14 .9 0 .9C-.14 .9-.3 .98-.52 .96C-.86 .92-.96 .5-.96 -.1Z";
        }
    }

    function fisuras(fdi) {
        const sup = esSuperior(fdi), n = fdi % 10;
        switch (tipo(fdi)) {
            case "incisivo": return ["M-.74 -.14C-.3 -.22 .3 -.22 .74 -.14"];
            case "canino": return ["M-.72 -.02L-.02 -.2L.72 0", "M0 -.16C.03 .16 .02 .4 0 .6"];
            case "premolar": return ["M-.42 .04C-.16 -.05 .16 -.05 .42 .04", "M-.42 .04L-.54 -.14M-.42 .04L-.54 .2M.42 .04L.54 -.14M.42 .04L.54 .2"];
            default: return sup
                ? ["M-.5 -.1C-.3 -.02-.16 -.06-.04 -.08C.04 -.3 .02 -.46 .02 -.62", "M-.04 -.08C.16 .04 .24 .12 .38 .16C.42 .34 .3 .44 .22 .62", "M-.5 -.1L-.6 -.3M-.5 -.1L-.62 .1M.38 .16L.54 .02"]
                : n === 6 || esTemporal(fdi) && n === 5
                    ? ["M-.56 .02C-.38 -.08-.28 .06-.14 .02C.02 -.04 .2 .1 .32 .02C.42 -.04 .5 .02 .56 .06", "M-.2 .02C-.28 -.2-.26 -.4-.27 -.6", "M.34 .02C.42 -.16 .44 -.32 .46 -.5", "M.04 .02C.06 .24 .02 .42 .02 .6"]
                    : ["M-.56 .02C-.3 -.04-.14 .04 0 0C.2 -.05 .36 .05 .56 .02", "M0 -.6C.03 -.3-.03 .3 0 .6", "M-.56 .02L-.66 -.14M-.56 .02L-.66 .16M.56 .02L.66 -.14M.56 .02L.66 .16"];
        }
    }

    // ----- Armado del SVG ---------------------------------------------------
    const degradado = (id, eje, tonos) =>
        `<linearGradient id="${id}" ${eje === "x" ? 'x2="1" y2="0"' : 'x2="0" y2="1"'}>` + tonos.map(([o, c, a = 1]) =>
            `<stop offset="${o}" stop-color="${c}" stop-opacity="${a}"/>`).join("") + "</linearGradient>";
    const radial = (id, tonos) => `<radialGradient id="${id}">` + tonos.map(([o, c, a = 1]) =>
        `<stop offset="${o}" stop-color="${c}" stop-opacity="${a}"/>`).join("") + "</radialGradient>";

    /** Lo que se define una sola vez por odontograma. */
    function definiciones() {
        return "<defs>" +
            degradado("kdd-esmalte", "y", [[0, "#DDC492"], [.16, "#EBDAB4"], [.42, "#F6ECD6"], [.78, "#FBF6EA"], [1, "#F1F0EA"]]) +
            degradado("kdd-borde", "y", [[.7, "#A9BCC6", 0], [1, "#9DB3C0", .5]]) +
            degradado("kdd-ceramica", "y", [[0, "#E4E8EA"], [.3, "#F7F9FA"], [1, "#FFFFFF"]]) +
            degradado("kdd-raiz", "y", [[0, "#D9BC8A"], [.55, "#E6D0A4"], [1, "#E9D7AF"]]) +
            degradado("kdd-lados", "x", [[0, "#7A5B33", .34], [.13, "#86683D", .12], [.3, "#86683D", 0], [.68, "#86683D", 0], [.87, "#7A5B33", .17], [1, "#664719", .42]]) +
            degradado("kdd-metal", "x", [[0, "#6F7B84"], [.25, "#DCE3E7"], [.45, "#F7F9FA"], [.7, "#A4AFB7"], [1, "#5D6971"]]) +
            degradado("kdd-encia", "y", [[0, "#E7A9A4", 0], [.35, "#E39B97", .5], [.8, "#D98783", .95], [1, "#CF7774", 1]]) +
            degradado("kdd-encia-inf", "y", [[0, "#CF7774", 1], [.2, "#D98783", .95], [.65, "#E39B97", .5], [1, "#E7A9A4", 0]]) +
            radial("kdd-lobulo", [[0, "#FFFFFF", .95], [.55, "#FFFFFF", .4], [1, "#FFFFFF", 0]]) +
            radial("kdd-arriba", [[0, "#F3E6C8"], [.5, "#FAF3E2"], [.8, "#F6ECD6"], [1, "#E2CFA6"]]) +
            radial("kdd-hoyo", [[0, "#8A6431", .5], [1, "#8A6431", 0]]) +
            radial("kdd-caries", [[0, "#2B150A"], [.45, "#54290F"], [.8, "#85502A"], [1, "#A9743F"]]) +
            "</defs>";
    }

    let serie = 0;

    /** Zonas de las cinco caras en la vista desde arriba. */
    function zonas(w, h) {
        const a = w * .5, b = h * .46, W = w * 1.3, H = h * 1.3, k = .1;
        const centro = `M${-a} ${-b}Q0 ${-b * (1 + k)} ${a} ${-b}Q${a * (1 + k)} 0 ${a} ${b}Q0 ${b * (1 + k)} ${-a} ${b}Q${-a * (1 + k)} 0 ${-a} ${-b}Z`;
        return {
            vestibular: `M${-W} ${-H}L${W} ${-H}L${a} ${-b}Q0 ${-b * (1 + k)} ${-a} ${-b}Z`,
            lingual: `M${-W} ${H}L${W} ${H}L${a} ${b}Q0 ${b * (1 + k)} ${-a} ${b}Z`,
            mesial: `M${-W} ${-H}L${-a} ${-b}Q${-a * (1 + k)} 0 ${-a} ${b}L${-W} ${H}Z`,
            distal: `M${W} ${-H}L${a} ${-b}Q${a * (1 + k)} 0 ${a} ${b}L${W} ${H}Z`,
            oclusal: centro,
        };
    }

    const CENTRO_CARA = { vestibular: [0, -.7], lingual: [0, .7], mesial: [-.72, 0], distal: [.72, 0], oclusal: [0, 0] };
    const ROJO = "#D23B3B", AZUL = "#1F6FC4";

    /** Lesión o resina: un contorno irregular alrededor de un punto. */
    function parche(x, y, rx, ry) {
        const p = [1.1, 1.16, 1.02, 1.2, 1.14, 1.04, 1.18, 1.08].map((f, i) => {
            const t = i * Math.PI / 4;
            return [x + Math.cos(t) * rx * f, y + Math.sin(t) * ry * f];
        });
        const medio = (q, r) => [(q[0] + r[0]) / 2, (q[1] + r[1]) / 2];
        let d = "M" + medio(p[7], p[0]).join(" ");
        p.forEach((q, i) => { d += `Q${q.join(" ")} ${medio(q, p[(i + 1) % 8]).join(" ")}`; });
        return d + "Z";
    }

    function marca(estado, x, y, rx, ry, grosor) {
        if (estado === "caries") {
            return `<path d="${parche(x, y, rx * 1.5, ry * 1.5)}" fill="#B9803F" opacity=".35"/>` +
                   `<path d="${parche(x, y, rx, ry)}" fill="url(#kdd-caries)" stroke="${ROJO}" stroke-width="${grosor}"/>`;
        }
        const color = estado === "obturado_mal" ? ROJO : AZUL;
        return `<path d="${parche(x, y, rx * 1.25, ry * 1.25)}" fill="#DCE8F0" stroke="${color}" stroke-width="${grosor * 1.25}"/>` +
               `<path d="${parche(x - rx * .25, y + ry * .2, rx * .6, ry * .5)}" fill="#fff" opacity=".75"/>` +
               (estado === "obturado_mal" ? `<path d="M${x - rx * 1.2} ${y + ry * .5}q${rx * .5} ${-ry * .5} ${rx * .9} 0t${rx * .9} ${-ry * .3}" fill="none" stroke="#5A2E12" stroke-width="${grosor}"/>` : "");
    }

    /**
     * La pieza de frente. d = { estado, caras: {cara: estado}, perno,
     * endodoncia: "hecha" | "pendiente" }. El origen es el centro del cuello.
     * porDentro dibuja la cara palatina o lingual.
     */
    function frente(fdi, d = {}, porDentro = false) {
        const m = medidas(fdi), id = "kdc" + (++serie), w = m.ancho / 2;
        const ausente = d.estado === "ausente", resto = d.estado === "remanente_radicular", implante = d.estado === "implante";
        const corona = d.estado === "corona_buena" || d.estado === "corona_mala";
        const forma = formaCorona(fdi), caras = d.caras || {};
        const S = `scale(${w} ${m.corona})`, R = `scale(${w} ${m.raiz})`, fijo = 'vector-effect="non-scaling-stroke"';
        let s = "";

        if (d.estado === "sin_salir") {      // la corona espera dentro del hueso
            return `<path d="${forma}" transform="translate(0 ${-m.corona * 1.25}) ${S}" fill="#FBF6EA" fill-opacity=".75" stroke="#8D9AA3" stroke-width="1.2" stroke-dasharray="4 3" ${fijo}/>`;
        }

        if (ausente) {
            const linea = `fill="#F2F5F6" fill-opacity=".6" stroke="#9AA7AF" stroke-width="1" stroke-dasharray="4 3" ${fijo}`;
            return raices(fdi).map(r => `<path d="${r.forma}" transform="${R}" ${linea}/>`).join("") +
                `<path d="${forma}" transform="${S}" ${linea}/>` +
                `<path d="M${-w * .9} ${-m.raiz * .18}L${w * .9} ${m.corona * .98}M${w * .9} ${-m.raiz * .18}L${-w * .9} ${m.corona * .98}" stroke="${AZUL}" stroke-width="7" stroke-linecap="round"/>`;
        }

        if (implante) {
            const l = m.raiz * .86, r0 = Math.min(w * .5, 24), r1 = r0 * .62, vueltas = 9;
            let roscas = "";
            for (let i = 0; i < vueltas; i++) {
                const t = (i + .6) / vueltas, y = -l * t, r = r0 + (r1 - r0) * t + 4;
                roscas += `<path d="M${-r} ${y - 3}L${r} ${y + 4}L${r - 3} ${y - 3}L${-r + 3} ${y - 9}Z" fill="url(#kdd-metal)" stroke="#56626A" stroke-width="1"/>`;
            }
            s += `<path d="M${-r0} 2L${r0} 2L${r1} ${-l + 8}Q0 ${-l - 12} ${-r1} ${-l + 8}Z" fill="url(#kdd-metal)" stroke="#56626A" stroke-width="1.4"/>${roscas}` +
                 `<path d="M${-r0 * 1.15} -4H${r0 * 1.15}L${r0 * .8} 14H${-r0 * .8}Z" fill="url(#kdd-metal)" stroke="#56626A" stroke-width="1.4"/>`;
        } else {
            raices(fdi, porDentro).forEach((r, i) => {
                s += `<clipPath id="${id}r${i}"><path d="${r.forma}"/></clipPath><g transform="${R}">` +
                    `<path d="${r.forma}" fill="url(#kdd-raiz)"/><path d="${r.forma}" fill="url(#kdd-lados)"/>` +
                    `<g clip-path="url(#${id}r${i})"><path d="${r.conducto}" fill="none" stroke="#8B6531" stroke-opacity=".2" stroke-width="7" ${fijo}/></g>` +
                    `<path d="${r.forma}" fill="none" stroke="${resto ? ROJO : "#8D6B38"}" stroke-width="${resto ? 1.6 : .8}" stroke-opacity=".8" ${fijo}/>` +
                    (d.endodoncia ? `<path d="${r.conducto}" fill="none" stroke="#fff" stroke-width="4.4" stroke-linecap="round" ${fijo}/><path d="${r.conducto}" fill="none" stroke="${d.endodoncia === "pendiente" ? ROJO : AZUL}" stroke-width="2.6" stroke-linecap="round" ${fijo}/>` : "") + "</g>";
            });
            if (d.perno) s += `<path d="M-6 ${-m.raiz * .5}L6 ${-m.raiz * .5}L10 ${m.corona * .35}H-10Z" fill="url(#kdd-metal)" stroke="#3E4A52" stroke-width="2"/>`;
        }

        if (resto) {
            const q = w * .78;
            return s + `<path d="M${-q} -4L${-q * .9} 12L${-q * .55} 5L${-q * .3} 20L0 8L${q * .28} 17L${q * .6} 4L${q * .86} 13L${q} -4Z" fill="#8A5A2B" stroke="${ROJO}" stroke-width="3" stroke-linejoin="round"/>`;
        }

        s += `<clipPath id="${id}"><path d="${forma}"/></clipPath><g transform="${S}">` +
            `<path d="${forma}" fill="url(#${corona || implante ? "kdd-ceramica" : "kdd-esmalte"})"/>` +
            `<g clip-path="url(#${id})">` +
            (["incisivo", "canino"].includes(tipo(fdi)) && !corona ? '<rect x="-1.1" y="-.2" width="2.2" height="1.25" fill="url(#kdd-borde)"/>' : "") +
            `<rect x="-1" y="-.2" width="2" height="1.25" fill="url(#kdd-lados)" opacity="${corona || implante ? .45 : .85}"/>` +
            lobulos(fdi).map(([x, y, rx, ry, o]) => `<ellipse cx="${x}" cy="${y}" rx="${rx}" ry="${ry}" fill="url(#kdd-lobulo)" opacity="${o}"/>`).join("") +
            surcos(fdi).map(p => `<path d="${p}" fill="none" stroke="#9B7A45" stroke-opacity=".14" stroke-width="4.5" stroke-linecap="round" ${fijo}/>` +
                `<path d="${p}" fill="none" stroke="#8A6937" stroke-opacity=".38" stroke-width=".9" stroke-linecap="round" ${fijo}/>`).join("") +
            `<ellipse cx="-.42" cy=".52" rx=".17" ry=".32" fill="url(#kdd-lobulo)"/></g>` +
            `<path d="${forma}" fill="none" stroke="#8D7448" stroke-width=".9" stroke-opacity=".85" ${fijo}/></g>`;

        if (corona) {
            const c = d.estado === "corona_mala" ? ROJO : AZUL;
            s += `<path d="${forma}" transform="${S}" fill="none" stroke="${c}" stroke-width="2.4" ${fijo}/>`;
        }

        // Cada cara marcada se refleja donde se vería desde el frente.
        const lugar = { vestibular: [.04, .42, .24, .15], oclusal: [0, .84, .3, .1], mesial: [-.78, .6, .17, .17], distal: [.78, .56, .17, .17] };
        let marcas = "";
        Object.entries(caras).forEach(([cara, estado]) => {
            const l = lugar[cara];
            if (l && estado !== "sano") marcas += marca(estado, l[0] * w, l[1] * m.corona, l[2] * w, l[3] * m.corona, 2.2);
        });
        return s + (marcas ? `<clipPath id="${id}m"><path d="${forma}" transform="${S}"/></clipPath><g clip-path="url(#${id}m)">${marcas}</g>` : "");
    }

    /** La pieza desde arriba, con sus cinco caras. Vestibular hacia y negativo. */
    function arriba(fdi, d = {}) {
        const m = medidas(fdi), id = "kda" + (++serie), w = m.ancho / 2, h = m.fondo / 2;
        const forma = formaArriba(fdi), S = `scale(${w} ${h})`, fijo = 'vector-effect="non-scaling-stroke"', z = zonas(w, h);
        const ausente = d.estado === "ausente", resto = d.estado === "remanente_radicular", implante = d.estado === "implante";
        const corona = d.estado === "corona_buena" || d.estado === "corona_mala";
        if (d.estado === "sin_salir") {
            return `<path d="${forma}" transform="${S}" fill="#F7FAFB" stroke="#9AA7AF" stroke-width="1" stroke-dasharray="4 3" ${fijo}/>`;
        }
        if (ausente) {
            return `<path d="${forma}" transform="${S}" fill="#F2F5F6" fill-opacity=".6" stroke="#9AA7AF" stroke-width="1" stroke-dasharray="4 3" ${fijo}/>` +
                `<path d="M${-w * .6} ${-h * .6}L${w * .6} ${h * .6}M${w * .6} ${-h * .6}L${-w * .6} ${h * .6}" stroke="${AZUL}" stroke-width="7" stroke-linecap="round"/>`;
        }
        let s = `<clipPath id="${id}"><path d="${forma}" transform="${S}"/></clipPath>` +
            `<path d="${forma}" transform="${S}" fill="url(#${corona || implante ? "kdd-ceramica" : resto ? "kdd-raiz" : "kdd-arriba"})"/><g clip-path="url(#${id})">`;
        if (tipo(fdi) === "molar" || tipo(fdi) === "premolar") {
            const cus = tipo(fdi) === "premolar" ? [[0, -.52, .5, .36], [0, .52, .46, .34]]
                : [[-.44, -.5, .36, .34], [.42, -.5, .34, .32], [-.46, .5, .38, .34], [.46, .52, .34, .32]];
            s += cus.map(([x, y, a, b]) => `<ellipse cx="${x * w}" cy="${y * h}" rx="${a * w}" ry="${b * h}" fill="url(#kdd-lobulo)" opacity=".95"/>`).join("") +
                `<ellipse rx="${w * .55}" ry="${h * .28}" fill="url(#kdd-hoyo)" opacity=".5"/>`;
        } else {
            s += `<ellipse cy="${-h * .2}" rx="${w * .8}" ry="${h * .22}" fill="url(#kdd-lobulo)"/><ellipse cy="${h * .28}" rx="${w * .5}" ry="${h * .34}" fill="url(#kdd-hoyo)" opacity=".45"/>`;
        }
        s += fisuras(fdi).map(p => `<path d="${p}" transform="${S}" fill="none" stroke="#7D5A28" stroke-opacity=".2" stroke-width="3.2" stroke-linecap="round" ${fijo}/>` +
            `<path d="${p}" transform="${S}" fill="none" stroke="#6E4D20" stroke-opacity=".6" stroke-width=".9" stroke-linecap="round" ${fijo}/>`).join("");
        Object.entries(z).forEach(([cara, p]) => {
            s += `<path class="cara-diente" data-cara="${cara}" d="${p}" fill="transparent" stroke="#4F7183" stroke-opacity=".42" stroke-width=".8" ${fijo}/>`;
        });
        Object.entries(d.caras || {}).forEach(([cara, estado]) => {
            if (estado === "sano") return;
            const [x, y] = CENTRO_CARA[cara], largo = cara === "vestibular" || cara === "lingual";
            s += marca(estado, x * w, y * h, w * (cara === "oclusal" ? .36 : largo ? .4 : .16), h * (cara === "oclusal" ? .3 : largo ? .16 : .36), 2.2);
        });
        const borde = corona ? (d.estado === "corona_mala" ? ROJO : AZUL) : resto ? ROJO : "#8D7448";
        return s + `</g><path d="${forma}" transform="${S}" fill="none" stroke="${borde}" stroke-width="${corona || resto ? 2.4 : 1}" ${fijo}/>` +
            (implante ? `<circle r="${Math.min(w, h) * .3}" fill="url(#kdd-metal)" stroke="#56626A" stroke-width="2"/><path d="M-7 0H7M0 -7V7" stroke="#3E4A52" stroke-width="3"/>` : "") +
            (d.endodoncia && !corona && !implante && !resto ? `<circle r="6" fill="${d.endodoncia === "pendiente" ? ROJO : AZUL}"/>` : "");
    }

    return { medidas, tipo, esSuperior, mesialALaDerecha, definiciones, frente, arriba, zonas, formaArriba };
})();
