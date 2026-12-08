import { describe, it, expect } from 'vitest';
import { crearMockApi, construirPayloadReporte } from './api.js';

const base = { tipo_delito:'RTR', latitud:22.156, longitud:-100.985, fecha_hora:'2026-11-10T18:30:00-06:00', descripcion:'Robo de celular en la esquina, eran dos personas.', modalidad:'anonimo', evidencias: [] };

describe('Mock API según OpenAPI Avance 2', () => {
  it('GET /catalogos/delitos devuelve 12', async () => { const api = crearMockApi(); const r = await api.getCatalogo(); expect(r.delitos).toHaveLength(12); });
  it('POST /reportes 201 con folio y estado Recibido', async () => { const api = crearMockApi(); const r = await api.crearReporte(base); expect(r.folio).toMatch(/^VIG-/); expect(r.estado).toBe('Recibido'); });
  it('POST /reportes 400 si descripción corta', async () => { const api = crearMockApi(); await expect(api.crearReporte({...base, descripcion:'corta'})).rejects.toMatchObject({ status: 400 }); });
  it('GET /reportes/{folio} 404 si no existe', async () => { const api = crearMockApi(); await expect(api.consultarFolio('VIG-AAAA-1111')).rejects.toMatchObject({ status: 404 }); });
  it('GET folio semilla VIG-2026-1842 devuelve En revisión', async () => { const api = crearMockApi(); const r = await api.consultarFolio('VIG-2026-1842'); expect(r.estado).toBe('En revisión'); });
  it('conservar datos: payload no incluye correo en anónimo', () => { const p = construirPayloadReporte(base); expect(p.correo_verificado).toBeNull(); expect(p.tipo_delito).toBe('RTR'); });
});
