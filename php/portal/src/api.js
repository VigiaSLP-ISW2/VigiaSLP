// Cliente HTTP del Portal Ciudadano VigíaSLP conectado a la API Central E01 + E09 + E08 + E05.
import { CATALOGO_DELITOS } from './catalog.js';
import { validarReporte } from './validation.js';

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
    const esFormData = typeof FormData !== 'undefined' && opciones.body instanceof FormData;
    const headersBase = esFormData
      ? { Accept: 'application/json' }
      : { Accept: 'application/json', 'Content-Type': 'application/json' };
    const resp = await fetch(`${base}${ruta}`, {
      ...opciones,
      headers: { ...headersBase, ...(opciones.headers || {}) },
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
      const modalidad = draft.modalidad === 'identificado' ? 'identificado' : 'anonimo';
      const correoContacto = modalidad === 'identificado' ? String(draft.correo_verificado || '').trim() : '';
      const archivos = Array.isArray(draft.evidencias)
        ? draft.evidencias.filter((f) => typeof Blob !== 'undefined' && f instanceof Blob)
        : [];

      const campos = {
        tipo: String(draft.tipo_delito).toUpperCase(),
        lat: Number(Number(draft.latitud).toFixed(6)),
        lon: Number(Number(draft.longitud).toFixed(6)),
        fecha_hecho: formatearFechaHechoE01(draft.fecha_hora),
        descripcion: String(draft.descripcion).trim().slice(0, 1000),
        canal: 'web',
        modalidad,
        ...(correoContacto ? { correo_contacto: correoContacto } : {}),
      };

      if (archivos.length > 0 && typeof FormData !== 'undefined') {
        const fd = new FormData();
        for (const [k, val] of Object.entries(campos)) {
          fd.append(k, String(val));
        }
        for (const archivo of archivos) {
          fd.append('evidencias[]', archivo, archivo.name || 'evidencia.jpg');
        }
        return pedir('/reportes', {
          method: 'POST',
          body: fd,
        });
      }

      return pedir('/reportes', {
        method: 'POST',
        body: JSON.stringify(campos),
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
    async reportesTodos({ desde = '', hasta = '', tipo = '' } = {}) {
      const acumulados = [];
      for (let pagina = 1; ; pagina += 1) {
        const qs = new URLSearchParams({ orden: '-fecha', pagina: String(pagina), por_pagina: '100' });
        if (desde) qs.set('desde', desde);
        if (hasta) qs.set('hasta', hasta);
        if (tipo) qs.set('tipo', tipo);
        const res = await pedir(`/reportes?${qs}`);
        const lote = Array.isArray(res?.datos) ? res.datos : [];
        acumulados.push(...lote);
        const total = Number(res?.meta?.total ?? acumulados.length);
        if (!lote.length || acumulados.length >= total || pagina >= 50) {
          return { datos: acumulados, total };
        }
      }
    },
    async geoMunicipio() {
      return pedir('/geo/municipio');
    },
    async incidenciaResumen() {
      return pedir('/incidencia/resumen');
    },
    async fuentesOficiales() {
      return pedir('/fuentes');
    },
  };
}
