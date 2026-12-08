// Validaciones RF-02.7 — Avance 1 §3.6 / Avance 2 §6. Mismas reglas en cliente y servidor.
// Municipio SLP: bbox aproximado usado en el portal (validación cliente; E1 valida con PostGIS).
export const SLP_BBOX = { latMin: 22.00, latMax: 22.30, lonMin: -101.15, lonMax: -100.80 };
export const FOLIO_RE = /^VIG-[A-Z0-9]{4}-[A-Z0-9]{4}$/;
export const FOLIO_UNIFICADO_RE = /^(VS-[0-9A-F]{10}|VSLP-TG-\d{4,}|E08-DEMO-\d{3}|VIG-[A-Z0-9]{4}-[A-Z0-9]{4})$/;

export function validarDescripcion(texto) {
  if (typeof texto !== 'string') return { valido: false, error: 'La descripción es obligatoria.' };
  const t = texto.trim();
  if (t.length < 20) return { valido: false, error: 'La descripción debe tener al menos 20 caracteres.' };
  if (t.length > 500) return { valido: false, error: 'La descripción debe tener máximo 500 caracteres.' };
  return { valido: true, error: null };
}
export function validarFechaHora(fechaHoraISO, ahora = new Date()) {
  const f = new Date(fechaHoraISO);
  if (Number.isNaN(f.getTime())) return { valido: false, error: 'La fecha y hora no son válidas.' };
  if (f > ahora) return { valido: false, error: 'La fecha no puede ser futura.' };
  return { valido: true, error: null };
}
export function validarUbicacion(lat, lon) {
  const la = Number(lat); const lo = Number(lon);
  if (!Number.isFinite(la) || !Number.isFinite(lo)) return { valido: false, error: 'Ubicación no válida.' };
  if (la < SLP_BBOX.latMin || la > SLP_BBOX.latMax || lo < SLP_BBOX.lonMin || lo > SLP_BBOX.lonMax) {
    return { valido: false, error: 'Ubicación fuera de cobertura municipal.' };
  }
  return { valido: true, error: null };
}
export function validarFolio(folio) {
  if (typeof folio !== 'string' || !FOLIO_RE.test(folio.trim().toUpperCase())) {
    return { valido: false, error: 'Revisa el formato del folio.' };
  }
  return { valido: true, error: null };
}
export function validarFolioUnificado(folio) {
  if (typeof folio !== 'string' || !FOLIO_UNIFICADO_RE.test(folio.trim().toUpperCase())) {
    return {
      valido: false,
      error: 'Formato inválido. Usa VS-XXXXXXXXXX, VSLP-TG-XXXX, E08-DEMO-XXX o VIG-XXXX-XXXX.',
    };
  }
  return { valido: true, error: null };
}
export function validarEvidencia(archivos) {
  // RF-02.5: hasta 2, JPG/PNG, ≤5 MB c/u.
  if (!Array.isArray(archivos)) return { valido: false, error: 'Evidencia no válida.' };
  if (archivos.length > 2) return { valido: false, error: 'Solo puedes adjuntar hasta 2 fotos.' };
  for (const a of archivos) {
    if (!['image/jpeg', 'image/png', 'image/jpg'].includes(a.type)) return { valido: false, error: 'Solo se permiten JPG o PNG.' };
    if (a.size > 5 * 1024 * 1024) return { valido: false, error: 'Cada foto debe pesar máximo 5 MB.' };
  }
  return { valido: true, error: null };
}
export function validarReporte(d) {
  const errores = {};
  if (!d || !d.tipo_delito) errores.tipo_delito = 'Elige el tipo de delito.';
  const u = validarUbicacion(d?.latitud, d?.longitud); if (!u.valido) errores.ubicacion = u.error;
  const f = validarFechaHora(d?.fecha_hora); if (!f.valido) errores.fecha_hora = f.error;
  const de = validarDescripcion(d?.descripcion); if (!de.valido) errores.descripcion = de.error;
  if (d?.evidencias) { const e = validarEvidencia(d.evidencias); if (!e.valido) errores.evidencias = e.error; }
  if (d?.modalidad === 'identificado' && !d?.correo_verificado) errores.correo = 'Verifica tu correo antes de enviar.';
  return { valido: Object.keys(errores).length === 0, errores };
}
