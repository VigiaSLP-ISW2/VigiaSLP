// Cliente API E02 — Avance 2 §7 OpenAPI. En Avance 3 apunta al mock que replica
// el contrato; en staging se cambia VITE_API_URL a la URL de E1 sin tocar el resto.
// Endpoints: POST /reportes, GET /catalogos/delitos, GET /reportes/{folio}
import { CATALOGO_DELITOS } from './catalog.js';
import { validarReporte, validarFolio } from './validation.js';
import { generarFolio } from './folio.js';

// Mock en memoria que replica el contrato (para demo / pruebas sin staging de E1).
export function crearMockApi() {
  const reportes = new Map();
  // Semilla: un folio de ejemplo para la demo de consulta.
  reportes.set('VIG-2026-1842', { folio: 'VIG-2026-1842', estado: 'En revisión', tipo_delito: 'RTR' });
  return {
    async getCatalogo() {
      return { delitos: CATALOGO_DELITOS };
    },
    async crearReporte(draft) {
      const v = validarReporte(draft);
      if (!v.valido) {
        const e = new Error('Validación del servidor');
        e.status = 400; e.errores = v.errores; throw e;
      }
      const folio = generarFolio();
      const reporte = { folio, estado: 'Recibido', ...draft };
      reportes.set(folio, reporte);
      return { folio, estado: 'Recibido' };
    },
    async consultarFolio(folio) {
      const v = validarFolio(folio);
      if (!v.valido) { const e = new Error(v.error); e.status = 400; throw e; }
      const r = reportes.get(folio.trim().toUpperCase());
      if (!r) { const e = new Error('No se encontró ningún reporte asociado al folio ingresado.'); e.status = 404; throw e; }
      return { folio: r.folio, estado: r.estado, tipo_delito: r.tipo_delito };
    },
    _reportes: reportes,
  };
}
export function construirPayloadReporte(draft) {
  // Contrato POST /reportes — Avance 2 §7 (nombres exactos).
  return {
    tipo_delito: draft.tipo_delito,
    latitud: draft.latitud,
    longitud: draft.longitud,
    fecha_hora: draft.fecha_hora,
    descripcion: draft.descripcion.trim(),
    modalidad: draft.modalidad || 'anonimo',
    correo_verificado: draft.modalidad === 'identificado' ? draft.correo_verificado || null : null,
    evidencias: draft.evidencias || [],
  };
}

function formatearFechaHechoE01(fechaHora) {
  const s = String(fechaHora || '').trim();
  if (/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(s)) return s;
  const d = new Date(s);
  if (Number.isNaN(d.getTime())) return s.slice(0, 19).replace('T', ' ');
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

/**
 * Cliente HTTP real integrado contra la API central VigíaSLP (E01 + E09 + E08 + E05).
 */
export function crearApiReal(baseUrl = 'api/v1') {
  const base = String(baseUrl).replace(/\/+$/, '');

  async function pedir(ruta, opciones = {}) {
    const resp = await fetch(`${base}${ruta}`, {
      headers: { Accept: 'application/json', 'Content-Type': 'application/json', ...(opciones.headers || {}) },
      ...opciones,
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      const msg = data?.error?.mensaje || `Error HTTP ${resp.status}`;
      const err = new Error(msg);
      err.status = resp.status;
      err.codigo = data?.error?.codigo || 'error_api';
      throw err;
    }
    return data;
  }

  return {
    base,
    async health() {
      return pedir('/health');
    },
    async getCatalogo() {
      const data = await pedir('/catalogos/tipos-delito?por_pagina=100');
      const delitos = (data.datos || []).map((d) => ({
        clave: d.clave,
        nombre: d.nombre,
        publicacion: d.publicacion,
        publicable:
          d.publicacion === 'no' ? false : d.publicacion === 'colonia' ? 'por_colonia' : d.publicacion === 'aproximado' ? 'aproximado' : true,
      }));
      return { delitos: delitos.length ? delitos : CATALOGO_DELITOS };
    },
    async crearReporte(draft) {
      if (draft?.tipo_delito === 'VFS') {
        return pedir('/reportes', {
          method: 'POST',
          body: JSON.stringify({ tipo: 'VFS' }),
        });
      }
      const v = validarReporte(draft);
      if (!v.valido) {
        const e = new Error('Revisa los campos marcados antes de enviar.');
        e.status = 400;
        e.errores = v.errores;
        throw e;
      }
      const cuerpoE01 = {
        tipo: String(draft.tipo_delito).toUpperCase(),
        lat: Number(Number(draft.latitud).toFixed(6)),
        lon: Number(Number(draft.longitud).toFixed(6)),
        fecha_hecho: formatearFechaHechoE01(draft.fecha_hora),
        descripcion: String(draft.descripcion).trim().slice(0, 1000),
        canal: 'web',
      };
      return pedir('/reportes', {
        method: 'POST',
        body: JSON.stringify(cuerpoE01),
      });
    },
    async consultarFolio(folio) {
      const limpio = String(folio || '').trim().toUpperCase();
      return pedir(`/reportes/${encodeURIComponent(limpio)}/estado`);
    },
    async geoInversa(lat, lon) {
      const qs = new URLSearchParams({ lat: Number(lat).toFixed(6), lon: Number(lon).toFixed(6) });
      return pedir(`/geo/inversa?${qs}`);
    },
    async reportesRadio(lat, lon, metros = 1000) {
      const qs = new URLSearchParams({
        lat: Number(lat).toFixed(6),
        lon: Number(lon).toFixed(6),
        metros: String(metros),
        por_pagina: '10',
      });
      return pedir(`/reportes/radio?${qs}`);
    },
    async reportesPublicos(porPagina = 1) {
      return pedir(`/reportes?por_pagina=${porPagina}`);
    },
    async incidenciaResumen() {
      return pedir('/incidencia/resumen');
    },
    async fuentesOficiales() {
      return pedir('/fuentes');
    },
  };
}
