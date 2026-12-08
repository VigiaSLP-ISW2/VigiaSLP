/* Cálculo de los indicadores de E04. Funciones puras: no tocan la página ni la red.
   Se usa en el navegador (variable global Calculos) y en las pruebas con Node. */
(function (raiz) {
  "use strict";

  const MIN_CELDA = 3;            // no se muestra una celda con menos de 3 reportes
  const TIPO_EXCLUIDO = "VFS";    // violencia familiar o sexual: nunca se calcula
  const LEYENDA = "Datos de reportes ciudadanos; no constituyen una cifra oficial.";

  // Un reporte es {folio, tipo, fecha_hecho: "AAAA-MM-DD HH:MM:SS", estado, lat, lon}.
  // La fecha se lee como texto para evitar problemas de zona horaria.
  const fechaDe = (r) => String(r.fecha_hecho).slice(0, 10);
  const mesDe = (r) => String(r.fecha_hecho).slice(0, 7);

  /* ---------- Colonias ---------- */

  // Trazado de rayos. poligono = [[lon, lat], ...]
  function puntoEnPoligono(lon, lat, poligono) {
    let dentro = false;
    for (let i = 0, j = poligono.length - 1; i < poligono.length; j = i++) {
      const [xi, yi] = poligono[i];
      const [xj, yj] = poligono[j];
      if ((yi > lat) !== (yj > lat)) {
        const xCruce = ((xj - xi) * (lat - yi)) / (yj - yi) + xi;
        if (lon < xCruce) dentro = !dentro;
      }
    }
    return dentro;
  }

  // colonias = [{id, nombre, poligono, huecos?, caja?}]. Devuelve la colonia o null.
  // Un punto dentro de un hueco del polígono no pertenece a esa colonia.
  function coloniaDe(lat, lon, colonias) {
    if (lat == null || lon == null) return null;
    for (const c of colonias) {
      if (c.caja && (lon < c.caja[0] || lon > c.caja[2] || lat < c.caja[1] || lat > c.caja[3])) continue;
      if (!puntoEnPoligono(lon, lat, c.poligono)) continue;
      if (c.huecos && c.huecos.some((h) => puntoEnPoligono(lon, lat, h))) continue;
      return c;
    }
    return null;
  }

  // Convierte un GeoJSON de polígonos en colonias. El id es properties.id o, si no existe, properties.clave
  // (el formato de E05). Los nombres repetidos se distinguen con el código postal.
  function coloniasDeGeoJSON(geojson) {
    const colonias = geojson.features.map((f) => {
      const p = f.properties;
      const [exterior, ...huecos] = f.geometry.coordinates;
      const lons = exterior.map((c) => c[0]);
      const lats = exterior.map((c) => c[1]);
      return {
        id: p.id !== undefined ? p.id : p.clave,
        nombre: p.nombre,
        cp: p.codigo_postal || null,
        poligono: exterior,
        huecos,
        caja: [Math.min(...lons), Math.min(...lats), Math.max(...lons), Math.max(...lats)],
      };
    });
    const veces = {};
    for (const c of colonias) veces[c.nombre] = (veces[c.nombre] || 0) + 1;
    for (const c of colonias) if (veces[c.nombre] > 1 && c.cp) c.nombre = `${c.nombre} (CP ${c.cp})`;
    const veces2 = {};
    for (const c of colonias) veces2[c.nombre] = (veces2[c.nombre] || 0) + 1;
    for (const c of colonias) if (veces2[c.nombre] > 1) c.nombre = `${c.nombre} [${c.id}]`;
    return colonias;
  }

  /* ---------- Filtros ---------- */

  // Reportes que cuentan: no rechazados, sin VFS, dentro del periodo (extremos incluidos).
  function filtrarPublicables(reportes, desde, hasta, tipo) {
    return reportes.filter((r) => {
      if (String(r.estado).toLowerCase() === "rechazado" || r.tipo === TIPO_EXCLUIDO) return false;
      const f = fechaDe(r);
      if (desde && f < desde) return false;
      if (hasta && f > hasta) return false;
      if (tipo && r.tipo !== tipo) return false;
      return true;
    });
  }

  function agruparPorColonia(reportes, colonias) {
    const grupos = new Map();
    for (const r of reportes) {
      const c = coloniaDe(r.lat, r.lon, colonias);
      if (!c) continue;
      if (!grupos.has(c.id)) grupos.set(c.id, { colonia: c, reportes: [] });
      grupos.get(c.id).reportes.push(r);
    }
    return grupos;
  }

  function contarPorTipo(reportes) {
    const cuenta = {};
    for (const r of reportes) cuenta[r.tipo] = (cuenta[r.tipo] || 0) + 1;
    return cuenta;
  }

  const porNombre = (a, b) => (a < b ? -1 : a > b ? 1 : 0);

  /* ---------- Indicadores ---------- */

  // RF-04.1: total por colonia y tipo, sin celdas con menos de 3 reportes.
  function conteoPorColoniaTipo(reportes, colonias) {
    const filas = [];
    for (const { colonia, reportes: rs } of agruparPorColonia(reportes, colonias).values()) {
      for (const [tipo, total] of Object.entries(contarPorTipo(rs))) {
        if (total >= MIN_CELDA) filas.push({ colonia_id: colonia.id, colonia: colonia.nombre, tipo, total });
      }
    }
    filas.sort((a, b) => porNombre(a.colonia, b.colonia) || porNombre(a.tipo, b.tipo));
    return filas;
  }

  // RF-04.2: colonias con más reportes; el empate se resuelve por nombre.
  function topColonias(reportes, colonias, limite = 10) {
    const candidatas = [];
    for (const { colonia, reportes: rs } of agruparPorColonia(reportes, colonias).values()) {
      if (rs.length < MIN_CELDA) continue;
      const por_tipo = {};
      for (const [t, n] of Object.entries(contarPorTipo(rs)).sort((a, b) => porNombre(a[0], b[0]))) {
        if (n >= MIN_CELDA) por_tipo[t] = n;
      }
      candidatas.push({ colonia_id: colonia.id, colonia: colonia.nombre, total: rs.length, por_tipo });
    }
    candidatas.sort((a, b) => b.total - a.total || porNombre(a.colonia, b.colonia));
    return candidatas.slice(0, limite).map((c, i) => ({ posicion: i + 1, ...c }));
  }

  function siguienteMes(mes) {
    let [a, m] = mes.split("-").map(Number);
    m += 1;
    if (m === 13) { a += 1; m = 1; }
    return `${String(a).padStart(4, "0")}-${String(m).padStart(2, "0")}`;
  }

  // RF-04.3: total por mes de toda la ciudad y variación % contra el mes anterior.
  // Los meses sin reportes aparecen con 0. La variación es null en el primer mes
  // y cuando el mes anterior tiene 0 reportes.
  function tendenciaMensual(reportes) {
    const porMes = {};
    for (const r of reportes) porMes[mesDe(r)] = (porMes[mesDe(r)] || 0) + 1;
    const meses = Object.keys(porMes).sort();
    if (meses.length === 0) return [];
    const filas = [];
    let anterior = null;
    for (let mes = meses[0]; mes <= meses[meses.length - 1]; mes = siguienteMes(mes)) {
      const total = porMes[mes] || 0;
      const variacion_pct = anterior ? Math.round(((total - anterior) / anterior) * 1000) / 10 : null;
      filas.push({ mes, total, variacion_pct });
      anterior = total;
    }
    return filas;
  }

  // Cambio relativo del periodo actual contra el anterior. Sin variación si el anterior es 0.
  function variacionPeriodo(actual, anterior) {
    if (!anterior) return null;
    return Math.round(((actual - anterior) / anterior) * 1000) / 10;
  }

  // Total por tipo de toda la ciudad (incluye los tipos sin coordenadas, como FRA).
  function totalesPorTipo(reportes) {
    return Object.entries(contarPorTipo(reportes))
      .filter(([, n]) => n >= MIN_CELDA)
      .map(([tipo, total]) => ({ tipo, total }))
      .sort((a, b) => b.total - a.total || porNombre(a.tipo, b.tipo));
  }

  // RF-04.4: distribución por día de la semana y franja horaria de toda la ciudad.
  // Cada celda con menos de MIN_CELDA reportes se devuelve como null (no se muestra).
  // Los reportes sin hora en fecha_hecho no entran a la matriz.
  const DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"];
  const FRANJAS = ["Madrugada (00-05)", "Mañana (06-11)", "Tarde (12-17)", "Noche (18-23)"];

  function distribucionDiaHora(reportes) {
    const cuenta = DIAS.map(() => FRANJAS.map(() => 0));
    for (const r of reportes) {
      const texto = String(r.fecha_hecho);
      if (texto.length < 13) continue;
      const [a, m, d] = texto.slice(0, 10).split("-").map(Number);
      const hora = Number(texto.slice(11, 13));
      if (!a || !m || !d || !(hora >= 0 && hora <= 23)) continue;
      const dia = (new Date(Date.UTC(a, m - 1, d)).getUTCDay() + 6) % 7;   // 0 = lunes
      cuenta[dia][Math.floor(hora / 6)] += 1;
    }
    return {
      dias: DIAS,
      franjas: FRANJAS,
      matriz: cuenta.map((fila) => fila.map((n) => (n >= MIN_CELDA ? n : null))),
    };
  }

  // RF-04.9: total por colonia (la misma regla de privacidad).
  function agregadosPorColonia(reportes, colonias) {
    const filas = [];
    for (const { colonia, reportes: rs } of agruparPorColonia(reportes, colonias).values()) {
      if (rs.length >= MIN_CELDA) filas.push({ colonia_id: colonia.id, colonia: colonia.nombre, total: rs.length });
    }
    return filas.sort((a, b) => b.total - a.total || porNombre(a.colonia, b.colonia));
  }

  // RF-04.9: objeto JSON para E03 (agregados por colonia; celdas con menos de MIN_CELDA no se incluyen).
  function agregadosJSON(reportes, colonias, desde, hasta, sintetico, fuente) {
    return {
      periodo: { desde, hasta },
      sinteticos: !!sintetico,
      fuente,
      leyenda: LEYENDA,
      minimo_por_celda: MIN_CELDA,
      generado: new Date().toISOString(),
      colonias: agregadosPorColonia(reportes, colonias),
    };
  }

  // RF-04.8: texto CSV con periodo, muestra, leyenda y el conteo por colonia y tipo.
  function aCSV(filas, desde, hasta, muestra) {
    const esc = (v) => {
      const s = String(v);
      return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
    };
    const lineas = [
      ["Periodo", `${desde} a ${hasta}`],
      ["Muestra", muestra],
      ["Leyenda", LEYENDA],
      [],
      ["Colonia", "Tipo", "Total"],
      ...filas.map((f) => [f.colonia, f.tipo, f.total]),
    ];
    return "\uFEFF" + lineas.map((l) => l.map(esc).join(",")).join("\r\n") + "\r\n";
  }

  const api = {
    MIN_CELDA, TIPO_EXCLUIDO, LEYENDA,
    puntoEnPoligono, coloniaDe, coloniasDeGeoJSON, filtrarPublicables,
    conteoPorColoniaTipo, topColonias, tendenciaMensual, variacionPeriodo, totalesPorTipo, distribucionDiaHora,
    agregadosPorColonia, agregadosJSON, aCSV,
  };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else raiz.Calculos = api;
})(typeof window !== "undefined" ? window : globalThis);