import { describe, it, expect } from 'vitest';
import { validarDescripcion, validarFechaHora, validarUbicacion, validarFolio, validarEvidencia, validarReporte } from './validation.js';

describe('RF-02.7 descripción 20-500', () => {
  it('rechaza menos de 20', () => { expect(validarDescripcion('corto').valido).toBe(false); });
  it('acepta 20-500', () => { expect(validarDescripcion('Robo de celular en la esquina, eran dos personas.').valido).toBe(true); });
  it('rechaza más de 500', () => { expect(validarDescripcion('x'.repeat(501)).valido).toBe(false); });
});
describe('RF-02.7 fecha no futura', () => {
  it('rechaza fecha futura', () => { expect(validarFechaHora('2030-01-01T10:00:00-06:00', new Date('2026-11-23T10:00:00-06:00')).valido).toBe(false); });
  it('acepta fecha pasada', () => { expect(validarFechaHora('2026-11-10T18:30:00-06:00', new Date('2026-11-23T10:00:00-06:00')).valido).toBe(true); });
});
describe('RF-02.7 ubicación dentro de SLP', () => {
  it('acepta Centro SLP 22.156,-100.985', () => { expect(validarUbicacion(22.156, -100.985).valido).toBe(true); });
  it('rechaza fuera de cobertura', () => { expect(validarUbicacion(19.43, -99.13).valido).toBe(false); });
});
describe('RF-02.6 folio', () => {
  it('acepta formato VIG-XXXX-XXXX', () => { expect(validarFolio('VIG-7K4Q-9M2X').valido).toBe(true); });
  it('rechaza formato inválido sin consultar API', () => { expect(validarFolio('hola').valido).toBe(false); });
});
describe('RF-02.5 evidencia', () => {
  it('rechaza más de 2 fotos', () => { expect(validarEvidencia([{type:'image/jpeg',size:100},{type:'image/jpeg',size:100},{type:'image/jpeg',size:100}]).valido).toBe(false); });
  it('rechaza más de 5 MB', () => { expect(validarEvidencia([{type:'image/jpeg',size:6*1024*1024}]).valido).toBe(false); });
  it('acepta 2 JPG ≤5 MB', () => { expect(validarEvidencia([{type:'image/jpeg',size:1024},{type:'image/png',size:2048}]).valido).toBe(true); });
});
describe('validarReporte completo', () => {
  const base = { tipo_delito:'RTR', latitud:22.156, longitud:-100.985, fecha_hora:'2026-11-10T18:30:00-06:00', descripcion:'Robo de celular en la esquina, eran dos personas.', modalidad:'anonimo' };
  it('acepta reporte válido', () => { expect(validarReporte(base).valido).toBe(true); });
  it('marca errores por campo', () => { const r = validarReporte({...base, descripcion:'corta'}); expect(r.valido).toBe(false); expect(r.errores.descripcion).toBeTruthy(); });
});
