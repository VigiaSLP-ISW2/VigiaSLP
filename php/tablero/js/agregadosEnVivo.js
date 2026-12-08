/* Agregados de incidentes por colonia, calculados en vivo con los reportes de la API de E01.
Lo usa E03 desde React: no necesita servidor propio ni Docker.
Vive en modulos/e04-tablero-analitico/js junto a calculos.js; E03 lo importa desde el repo, sin copiarlo.
Los polígonos están en modulos/e04-tablero-analitico/datos/colonias_e05.geojson. */
import "./calculos.js";

const Calculos = window.Calculos;
const API_BASE_DEFECTO = "http://localhost:8000/api/v1";
const COLONIAS_DEFECTO = "/colonias_e05.geojson"; // en React: copiar el GeoJSON a public/ o pasar coloniasUrl

const aISO = (d) =>
    `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

async function pedirJSON(url) {
    const r = await fetch(url);
    if (!r.ok) throw new Error(`Respuesta ${r.status} de ${url}`);
    return r.json();
}

// Trae todas las páginas de GET /reportes (máximo 100 por página).
async function reportesDeE01(apiBase, desde, hasta) {
    const todos = [];
    for (let pagina = 1; ; pagina++) {
        const q = new URLSearchParams({ desde, hasta, orden: "fecha", pagina, por_pagina: 100 });
        const cuerpo = await pedirJSON(`${apiBase}/reportes?${q}`);
        if (!Array.isArray(cuerpo.datos) || !cuerpo.meta) throw new Error("Formato inesperado en /reportes");
        todos.push(...cuerpo.datos);
        if (cuerpo.datos.length === 0 || todos.length >= cuerpo.meta.total) return todos;
    }
}

/* Devuelve:
    { periodo:{desde,hasta}, sinteticos, fuente, leyenda, minimo_por_celda, generado,
    colonias:[{colonia_id, colonia, total}] }
   `colonia_id` es la clave `clave` del GeoJSON de E05 (feature.properties.clave). */
export async function agregadosEnVivo({
    apiBase = API_BASE_DEFECTO,
    coloniasUrl = COLONIAS_DEFECTO,
    desde,                // "AAAA-MM-DD"; si falta, se usan los últimos `dias`
    hasta,                // "AAAA-MM-DD"; si falta, hoy
    dias = 180,
    sinteticos = true,
} = {}) {
    const fin = new Date();
    const inicio = new Date(fin);
    inicio.setDate(inicio.getDate() - dias);
    hasta = hasta || aISO(fin);
    desde = desde || aISO(inicio);

    const [reportes, geojson] = await Promise.all([
        reportesDeE01(apiBase, desde, hasta),
        pedirJSON(coloniasUrl),
    ]);
    const colonias = Calculos.coloniasDeGeoJSON(geojson);
    const publicables = Calculos.filtrarPublicables(reportes, desde, hasta);
    return Calculos.agregadosJSON(publicables, colonias, desde, hasta, sinteticos, "API de E01");
}