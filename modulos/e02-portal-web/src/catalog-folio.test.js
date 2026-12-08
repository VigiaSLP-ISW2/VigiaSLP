import { describe, it, expect } from 'vitest';
import { CATALOGO_DELITOS, buscarDelito, esPublicable, requiereOrientacion } from './catalog.js';
import { generarFolio } from './folio.js';

describe('RF-02.9 catálogo central', () => {
  it('tiene 12 tipos', () => { expect(CATALOGO_DELITOS).toHaveLength(12); });
  it('encuentra RTR', () => { expect(buscarDelito('RTR')?.nombre).toContain('transeúnte'); });
});
describe('RF-02.10 VFS no publicable', () => {
  it('VFS requiere orientación y no es publicable', () => { expect(requiereOrientacion('VFS')).toBe(true); expect(esPublicable('VFS')).toBe(false); });
  it('RTR sí es publicable', () => { expect(esPublicable('RTR')).toBe(true); });
});
describe('RF-02.6 folio no consecutivo', () => {
  it('formato VIG-XXXX-XXXX y dos folios distintos', () => {
    const a = generarFolio(); const b = generarFolio();
    expect(a).toMatch(/^VIG-[A-Z0-9]{4}-[A-Z0-9]{4}$/);
    expect(a).not.toBe(b);
  });
});
