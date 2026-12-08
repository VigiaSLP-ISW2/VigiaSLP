import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {normalizarReportes,vincularAgregados,crearMapa} from '../src/mapa-e03.js';
const base=new URL('../datos/',import.meta.url);
const leido=(x)=>JSON.parse(fs.readFileSync(new URL(x,base),'utf8'));

test('E01: acepta puntos PUBLICADOS',()=>{
 const list=normalizarReportes([{lat:22.15,lon:-100.97,tipo:'RTR',estado:'publicado'}]);
 assert.equal(list.length,1);assert.equal(list[0].tipo,'RTR');
});
test('E01: excluye pendientes y rechazados',()=>{
 assert.equal(normalizarReportes([{lat:22.1,lon:-100.9,tipo:'RTR',estado:'pendiente'},{lat:22.1,lon:-100.9,tipo:'RTR',estado:'rechazado'}]).length,0);
});
test('E01: no dibuja violencia familiar o sexual (VFS)',()=>{
 assert.equal(normalizarReportes([{lat:22.1,lon:-100.9,tipo:'VFS',estado:'publicado'}]).length,0);
});
test('E01: no dibuja fraudes sin coordenadas ni incluso con ellas',()=>{
 assert.equal(normalizarReportes([{lat:null,lon:null,tipo:'FRA',estado:'publicado'},{lat:22.15,lon:-100.97,tipo:'FRA',estado:'publicado'}]).length,0);
});
test('E01: rechaza valores fuera de rangos y no interpreta null como cero',()=>{
 assert.equal(normalizarReportes([{lat:null,lon:null,tipo:'RTR'},{lat:122,lon:-100,tipo:'SOS'}]).length,0);
});
test('E01: acepta formato de frontend y estado sin datos explícitos del portal',()=>{
 const d=normalizarReportes([{lat_publica:22.152,lon_publica:-100.99,tipo_clave:'RCH',fecha_aproximada:'2026-12-02'}]);
 assert.equal(d.length,1);assert.equal(d[0].fecha,'2026-12-02');
});
test('E05: tiene 647 colonias GeoJSON con clave única',()=>{
 const data=leido('colonias_finales.geojson');assert.equal(data.features.length,647);
 const ids=data.features.map(f=>f.properties.clave);assert.equal(new Set(ids).size,647);
 assert.ok(ids.includes('RMGIR2020-72716'));
});
test('E05: límite municipal presente',()=>{
 const d=leido('municipio_procesado.geojson');assert.equal(d.features.length,1);
 assert.equal(d.features[0].properties.clave,'24028');
});
test('E04-E05: agrega por clave y respeta celdas de 3 o más',()=>{
 const f={features:[{properties:{clave:'RMGIR2020-72716',nombre:'A'}},{properties:{clave:'X',nombre:'B'}}]};
 const a={minimo_por_celda:3,colonias:[{colonia_id:'RMGIR2020-72716',total:7},{colonia_id:'X',total:2}]};
 const r=vincularAgregados(f,a);assert.equal(r[0].total,7);assert.equal(r[1].total,null);
});
test('E03: exporta función de contrato',()=>assert.equal(typeof crearMapa,'function'));
test('E03: aplicación funciona sin llamadas directas API (lectura estática)',()=>{
 const js=fs.readFileSync(new URL('../src/mapa-e03.js',import.meta.url),'utf8');
 assert.ok(!/\bfetch\s*\(/.test(js)); assert.ok(!/api\/v1/.test(js));
});

import {test as pruebaE02} from 'node:test';
pruebaE02('E02 entrega puntos con codigo, latitud y longitud', () => {
  const puntos = normalizarReportes([{id:'VS-1',latitud:22.154,longitud:-100.989,titulo:'Robo a transeúnte',codigo:'RTR',fecha:'2026-12-04',colonia:'Centro'}]);
  assert.equal(puntos.length,1);
  assert.equal(puntos[0].tipo,'RTR');
  assert.equal(puntos[0].folio,'VS-1');
  assert.equal(puntos[0].lat,22.154);
});
