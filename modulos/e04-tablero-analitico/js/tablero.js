/* Tablero de incidencia de E04. Pide los reportes a la api del E01, calcula con Calculos y dibuja. */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const graficas = {};
  let fuente, colonias, reportesPeriodo = [], periodoCargado = null;
  const cache = new Map();   // "desde|hasta" -> {hora, reportes}

  const hoy = () => new Date();
  const aISO = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

  function elegirFuente() {
    const usarDemo = new URLSearchParams(location.search).get("fuente") === "demo";
    return usarDemo ? window.Fuentes.FuenteDemo : window.Fuentes.FuenteE01;
  }

  async function reportesDelPeriodo(desde, hasta) {
    const clave = desde + "|" + hasta;
    const guardado = cache.get(clave);
    if (guardado && Date.now() - guardado.hora < window.CONFIG.CACHE_SEGUNDOS * 1000) return guardado.reportes;
    const reportes = await fuente.reportes(desde, hasta);
    cache.set(clave, { hora: Date.now(), reportes });
    return reportes;
  }

  function dibujar(id, tipo, etiquetas, valores, opciones = {}) {
    if (graficas[id]) graficas[id].destroy();
    const escalasBase = {
      x: { ticks: { color: "#a1a1aa", font: { size: 11 } }, grid: { color: "rgba(255, 255, 255, 0.06)" } },
      y: { ticks: { color: "#a1a1aa", font: { size: 11 } }, grid: { color: "rgba(255, 255, 255, 0.06)" } },
    };
    const escalas = opciones.scales
      ? {
          x: { ...escalasBase.x, ...(opciones.scales.x || {}), ticks: { ...escalasBase.x.ticks, ...(opciones.scales.x?.ticks || {}) } },
          y: { ...escalasBase.y, ...(opciones.scales.y || {}), ticks: { ...escalasBase.y.ticks, ...(opciones.scales.y?.ticks || {}) } },
        }
      : escalasBase;
    graficas[id] = new Chart($(id), {
      type: tipo,
      data: {
        labels: etiquetas,
        datasets: [{
          label: "Reportes",
          data: valores,
          backgroundColor: tipo === "line" ? "rgba(226, 232, 240, 0.1)" : "rgba(226, 232, 240, 0.82)",
          borderColor: tipo === "line" ? "#e11d48" : "#f8fafc",
          pointBackgroundColor: "#f8fafc",
          pointBorderColor: "#e11d48",
          borderWidth: tipo === "line" ? 2 : 0,
          borderRadius: tipo === "bar" ? 3 : 0,
          fill: tipo === "line",
          tension: 0.28,
        }],
      },
      options: {
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        ...opciones,
        scales: escalas,
      },
    });
  }

  // Se quita la clave [RMGIR...] del nombre que se muestra; el CSV conserva el nombre completo.
  function sinClave(nombre) {
    return nombre.replace(/\s*\[[^\]]*\]$/, "");
  }

  // En el eje de la gráfica además se recortan los nombres largos; el tooltip muestra el nombre completo.
  function etiquetaCorta(valor) {
    const nombre = sinClave(this.getLabelForValue(valor));
    return nombre.length > 24 ? nombre.slice(0, 23) + "…" : nombre;
  }

  // El mes de la fecha final se marca "(en curso)" si todavía no terminó.
  function etiquetaMes(mes, hasta) {
    const fin = new Date(hasta + "T00:00:00");
    const ultimoDia = new Date(fin.getFullYear(), fin.getMonth() + 1, 0).getDate();
    return mes === hasta.slice(0, 7) && fin.getDate() < ultimoDia ? `${mes} (en curso)` : mes;
  }

  function sumarDias(iso, dias) {
    const d = new Date(iso + "T00:00:00");
    d.setDate(d.getDate() + dias);
    return aISO(d);
  }

  // El periodo anterior dura lo mismo que el elegido y termina el día antes de "Desde".
  function leerFiltros() {
    const desde = $("desde").value, hasta = $("hasta").value;
    const dias = Math.round((new Date(hasta + "T00:00:00") - new Date(desde + "T00:00:00")) / 86400000) + 1;
    return {
      desde, hasta, tipo: $("tipo").value || null,
      desdeAnterior: sumarDias(desde, -dias), hastaAnterior: sumarDias(desde, -1)
    };
  }

  // Distribución día × franja: paleta fría monocroma + acento carmesí para noche
  const COLORES_FRANJA = ["#3f3f46", "#71717a", "#cbd5e1", "#e11d48"];

  function dibujarMatriz({ dias, franjas, matriz }) {
    if (graficas.gMatriz) graficas.gMatriz.destroy();
    graficas.gMatriz = new Chart($("gMatriz"), {
      type: "bar",
      data: {
        labels: dias,
        datasets: franjas.map((franja, j) => ({
          label: franja,
          data: matriz.map((fila) => fila[j]),
          backgroundColor: COLORES_FRANJA[j],
          borderRadius: 2,
        })),
      },
      options: {
        maintainAspectRatio: false,
        plugins: { legend: { display: true, position: "bottom", labels: { color: "#a1a1aa", boxWidth: 12 } } },
        scales: {
          x: { ticks: { color: "#a1a1aa", font: { size: 11 } }, grid: { color: "rgba(255, 255, 255, 0.06)" } },
          y: { ticks: { color: "#a1a1aa", font: { size: 11 } }, grid: { color: "rgba(255, 255, 255, 0.06)" } },
        },
      },
    });
  }

  function pintar() {
    const { desde, hasta, tipo, desdeAnterior, hastaAnterior } = leerFiltros();
    const rs = Calculos.filtrarPublicables(reportesPeriodo, desde, hasta, tipo);
    const anterior = Calculos.filtrarPublicables(reportesPeriodo, desdeAnterior, hastaAnterior, tipo);
    const top = Calculos.topColonias(rs, colonias, 10);
    const tendencia = Calculos.tendenciaMensual(rs);
    const porTipo = Calculos.totalesPorTipo(rs);
    const conteo = Calculos.conteoPorColoniaTipo(rs, colonias);

    dibujar("gTop", "bar", top.map((c) => c.colonia), top.map((c) => c.total),
      { indexAxis: "y", scales: { y: { ticks: { autoSkip: false, callback: etiquetaCorta } } } });
    dibujar("gTendencia", "line", tendencia.map((m) => etiquetaMes(m.mes, hasta)), tendencia.map((m) => m.total));
    dibujar("gTipo", "bar", porTipo.map((t) => t.tipo), porTipo.map((t) => t.total));

    dibujarMatriz(Calculos.distribucionDiaHora(rs));

    $("tabla").tBodies[0].replaceChildren(...conteo.slice(0, 50).map((f) => {
      const tr = document.createElement("tr");
      for (const v of [sinClave(f.colonia), f.tipo, f.total]) {
        const td = document.createElement("td");
        td.textContent = v;
        tr.append(td);
      }
      return tr;
    }));
    const variacion = Calculos.variacionPeriodo(rs.length, anterior.length);
    $("kTotal").textContent = rs.length;
    $("kColonia").textContent = top.length ? `${top[0].colonia} (${top[0].total})` : "—";
    $("kVariacion").textContent = variacion === null ? "no definida"
      : `${variacion > 0 ? "+" : ""}${variacion.toFixed(1)} %`;
    $("muestra").textContent = `Muestra: n = ${rs.length} reportes`;
    $("vacio").hidden = rs.length > 0;
    const pie = `Periodo: ${desde} a ${hasta} · n = ${rs.length} · ${Calculos.LEYENDA}`;
    document.querySelectorAll(".pie").forEach((p) => { p.textContent = pie; });
    $("aviso").textContent = `Fuente de reportes: ${fuente.nombre}. Colonias: polígonos de E05 (RMGIR 2020).`;
    pintar.ultimo = { conteo, desde, hasta, muestra: rs.length };
  }

  async function cargarPeriodo() {
    $("error").hidden = true;
    const { desde, hasta, desdeAnterior } = leerFiltros();
    if (desde > hasta) {
      $("error").textContent = "La fecha inicial no puede ser posterior a la final.";
      $("error").hidden = false;
      return;
    }
    try {
      // Una sola descarga cubre el periodo elegido y el anterior.
      if (periodoCargado !== desdeAnterior + "|" + hasta) {
        reportesPeriodo = await reportesDelPeriodo(desdeAnterior, hasta);
        periodoCargado = desdeAnterior + "|" + hasta;
      }
      pintar();
    } catch (e) {
      $("error").textContent = "No se pudieron cargar los datos: " + e.message +
        ". Revisa que la API de E01 esté encendida (o abre la página con ?fuente=demo).";
      $("error").hidden = false;
    }
  }

  function exportarCSV() {
    if (!pintar.ultimo) return;
    const { conteo, desde, hasta, muestra } = pintar.ultimo;
    const blob = new Blob([Calculos.aCSV(conteo, desde, hasta, muestra)], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "incidencia_por_colonia.csv";
    a.click();
    URL.revokeObjectURL(a.href);
  }

  async function iniciar() {
    fuente = elegirFuente();
    const fin = hoy();
    const ini = new Date(fin);
    ini.setDate(ini.getDate() - window.CONFIG.DIAS_PERIODO_DEFECTO);
    $("hasta").value = aISO(fin);
    $("desde").value = aISO(ini);
    try {
      colonias = Calculos.coloniasDeGeoJSON(await window.Fuentes.pedirJSON("datos/colonias_e05.geojson"));
    } catch (e) {
      $("error").textContent = "No se pudo leer el archivo de colonias: " + e.message +
        ". Abre la página desde un servidor (ver README), no con doble clic.";
      $("error").hidden = false;
      return;
    }
    try {
      for (const t of await fuente.tipos()) {
        if (t.clave !== Calculos.TIPO_EXCLUIDO) $("tipo").add(new Option(`${t.clave} · ${t.nombre}`, t.clave));
      }
    } catch (e) { /* el filtro queda solo con "Todos"; el error se muestra al cargar los datos */ }
    $("filtros").addEventListener("submit", (ev) => { ev.preventDefault(); cargarPeriodo(); });
    $("tipo").addEventListener("change", cargarPeriodo);
    $("csv").addEventListener("click", exportarCSV);
    cargarPeriodo();
  }
  iniciar();
})();