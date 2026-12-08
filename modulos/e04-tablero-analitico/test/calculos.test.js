// Pruebas con conjuntos pequeños cuyo resultado se calcula a mano. Ejecutar: node --test test/
const test = require("node:test");
const assert = require("node:assert/strict");
const C = require("../js/calculos.js");
const fs = require("fs");
const path = require("path");

// Dos colonias cuadradas: A en lon 0..1 y B en lon 1..2 (lat 0..1)
const A = { id: 1, nombre: "A", poligono: [[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]] };
const B = { id: 2, nombre: "B", poligono: [[1, 0], [2, 0], [2, 1], [1, 1], [1, 0]] };
const COLONIAS = [A, B];

let n = 0;
const rep = (tipo, fecha, lat = 0.5, lon = 0.5, estado = "pendiente") =>
  ({ folio: "F" + ++n, tipo, fecha_hecho: fecha, estado, lat, lon });
const varios = (k, ...args) => Array.from({ length: k }, () => rep(...args));

test("punto dentro y fuera de un polígono", () => {
  assert.equal(C.puntoEnPoligono(0.5, 0.5, A.poligono), true);
  assert.equal(C.puntoEnPoligono(1.5, 0.5, A.poligono), false);
});

test("asigna la colonia correcta, sin coordenadas o fuera de toda colonia", () => {
  assert.equal(C.coloniaDe(0.5, 0.2, COLONIAS).nombre, "A");   // lat, lon
  assert.equal(C.coloniaDe(0.5, 1.7, COLONIAS).nombre, "B");
  assert.equal(C.coloniaDe(null, null, COLONIAS), null);
  assert.equal(C.coloniaDe(5, 5, COLONIAS), null);
});

test("el conteo oculta celdas con menos de 3 reportes", () => {
  const rs = [...varios(3, "RTR", "2026-10-01 10:00:00"), ...varios(2, "RCV", "2026-10-02 10:00:00")];
  assert.deepEqual(C.conteoPorColoniaTipo(rs, COLONIAS), [{ colonia_id: 1, colonia: "A", tipo: "RTR", total: 3 }]);
});

test("el conteo separa colonias", () => {
  const rs = [...varios(3, "RTR", "2026-10-01 10:00:00", 0.5, 0.5), ...varios(4, "RTR", "2026-10-01 10:00:00", 0.5, 1.5)];
  const filas = C.conteoPorColoniaTipo(rs, COLONIAS);
  assert.deepEqual(filas.map((f) => [f.colonia, f.total]), [["A", 3], ["B", 4]]);
});

test("VFS y rechazados no cuentan", () => {
  const a = rep("VFS", "2026-10-01 10:00:00");
  const b = rep("RTR", "2026-10-01 10:00:00", 0.5, 0.5, "rechazado");
  const c = rep("RTR", "2026-10-01 10:00:00");
  assert.deepEqual(C.filtrarPublicables([a, b, c]).map((r) => r.folio), [c.folio]);
});

test("el periodo incluye los extremos", () => {
  const a = rep("RTR", "2026-10-01 00:00:00"), b = rep("RTR", "2026-10-31 23:59:59"), c = rep("RTR", "2026-11-01 00:00:00");
  assert.deepEqual(C.filtrarPublicables([a, b, c], "2026-10-01", "2026-10-31").map((r) => r.folio), [a.folio, b.folio]);
});

test("el filtro por tipo deja solo ese tipo", () => {
  const rs = [rep("RTR", "2026-10-01 10:00:00"), rep("RCV", "2026-10-01 10:00:00")];
  assert.deepEqual(C.filtrarPublicables(rs, null, null, "RCV").map((r) => r.tipo), ["RCV"]);
});

test("el Top ordena, desempata por nombre y oculta tipos con menos de 3", () => {
  const rs = [
    ...varios(5, "RTR", "2026-10-01 10:00:00", 0.5, 1.5),   // B: 5
    ...varios(3, "RTR", "2026-10-01 10:00:00", 0.5, 0.5),   // A: 3
    ...varios(2, "RCV", "2026-10-01 10:00:00", 0.5, 0.5),   // A: +2 = 5
  ];
  const top = C.topColonias(rs, COLONIAS);
  assert.deepEqual(top.map((c) => [c.posicion, c.colonia, c.total]), [[1, "A", 5], [2, "B", 5]]);
  assert.deepEqual(top[0].por_tipo, { RTR: 3 });
});

test("el Top respeta el límite", () => {
  const rs = [...varios(3, "RTR", "2026-10-01 10:00:00", 0.5, 0.5), ...varios(4, "RTR", "2026-10-01 10:00:00", 0.5, 1.5)];
  assert.equal(C.topColonias(rs, COLONIAS, 1).length, 1);
});

test("tendencia: meses vacíos y variación no definida tras un mes con 0", () => {
  const rs = [...varios(4, "RTR", "2026-08-05 10:00:00"), ...varios(6, "RTR", "2026-10-05 10:00:00")];
  assert.deepEqual(C.tendenciaMensual(rs), [
    { mes: "2026-08", total: 4, variacion_pct: null },
    { mes: "2026-09", total: 0, variacion_pct: -100 },
    { mes: "2026-10", total: 6, variacion_pct: null },
  ]);
});

test("tendencia: variación positiva y cambio de año", () => {
  const rs = [...varios(4, "RTR", "2026-12-05 10:00:00"), ...varios(5, "RTR", "2027-01-05 10:00:00")];
  assert.deepEqual(C.tendenciaMensual(rs)[1], { mes: "2027-01", total: 5, variacion_pct: 25 });
});

test("tendencia sin datos", () => assert.deepEqual(C.tendenciaMensual([]), []));

test("FRA sin coordenadas cuenta en totales por tipo, pero no en ninguna colonia", () => {
  const rs = varios(4, "FRA", "2026-10-01 10:00:00", null, null);
  assert.deepEqual(C.totalesPorTipo(rs), [{ tipo: "FRA", total: 4 }]);
  assert.deepEqual(C.conteoPorColoniaTipo(rs, COLONIAS), []);
  assert.deepEqual(C.agregadosPorColonia(rs, COLONIAS), []);
});

test("agregados por colonia", () => {
  const rs = [...varios(3, "RTR", "2026-10-01 10:00:00", 0.5, 0.5), ...varios(2, "RCV", "2026-10-01 10:00:00", 0.5, 1.5)];
  assert.deepEqual(C.agregadosPorColonia(rs, COLONIAS), [{ colonia_id: 1, colonia: "A", total: 3 }]);
});

test("el CSV trae periodo, muestra, leyenda y los mismos valores que el conteo", () => {
  const rs = [...varios(3, "RTR", "2026-10-05 10:00:00"), ...varios(2, "RCV", "2026-10-05 10:00:00")];
  const lineas = C.aCSV(C.conteoPorColoniaTipo(rs, COLONIAS), "2026-10-01", "2026-10-31", 5).replace("\uFEFF", "").trim().split("\r\n");
  assert.equal(lineas[0], "Periodo,2026-10-01 a 2026-10-31");
  assert.equal(lineas[1], "Muestra,5");
  assert.match(lineas[2], /no constituyen una cifra oficial/);
  assert.deepEqual(lineas.slice(4), ["Colonia,Tipo,Total", "A,RTR,3"]);
});

test("con los datos de demostración, PROV-08 y PROV-21 encabezan el Top", () => {
  const demo = JSON.parse(fs.readFileSync(path.join(__dirname, "../datos/reportes_demo.json"), "utf8"));
  const colonias = C.coloniasDeGeoJSON(JSON.parse(fs.readFileSync(path.join(__dirname, "../datos/colonias_provisionales.geojson"), "utf8")));
  const rs = C.filtrarPublicables(demo.reportes.datos, "2026-06-01", "2026-12-31");
  const top = C.topColonias(rs, colonias);
  assert.deepEqual(top.slice(0, 2).map((c) => c.colonia), ["PROV-08", "PROV-21"]);
});

test("variación contra el periodo anterior: positiva, negativa y no definida", () => {
  assert.equal(C.variacionPeriodo(12, 10), 20);
  assert.equal(C.variacionPeriodo(5, 10), -50);
  assert.equal(C.variacionPeriodo(7, 0), null);
});

test("colonias de E05: el id sale de 'clave', los nombres repetidos se distinguen y los huecos no cuentan", () => {
  const cuadro = (x0, y0, x1, y1) => [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]];
  const gj = {
    features: [
      { properties: { clave: "K-1", nombre: "CENTRO", codigo_postal: "78000" }, geometry: { coordinates: [cuadro(0, 0, 10, 10), cuadro(4, 4, 6, 6)] } },
      { properties: { clave: "K-2", nombre: "CENTRO", codigo_postal: "78100" }, geometry: { coordinates: [cuadro(20, 0, 30, 10)] } },
      { properties: { clave: "K-3", nombre: "UNICA", codigo_postal: null }, geometry: { coordinates: [cuadro(40, 0, 50, 10)] } },
    ]
  };
  const cs = C.coloniasDeGeoJSON(gj);
  assert.deepEqual(cs.map((c) => c.id), ["K-1", "K-2", "K-3"]);
  assert.deepEqual(cs.map((c) => c.nombre), ["CENTRO (CP 78000)", "CENTRO (CP 78100)", "UNICA"]);
  assert.equal(C.coloniaDe(2, 2, cs).id, "K-1");          // dentro de la colonia
  assert.equal(C.coloniaDe(5, 5, cs), null);              // dentro del hueco
  assert.equal(C.coloniaDe(5, 25, cs).id, "K-2");         // lat 5, lon 25
});

test("con los polígonos reales de E05, un punto del centro de San Luis cae en una colonia", () => {
  const gj = JSON.parse(fs.readFileSync(path.join(__dirname, "../datos/colonias_e05.geojson"), "utf8"));
  const cs = C.coloniasDeGeoJSON(gj);
  assert.equal(cs.length, 647);
  assert.ok(new Set(cs.map((c) => c.id)).size === 647);
  assert.ok(C.coloniaDe(22.1517, -100.9760, cs));         // Centro Histórico, aprox.
});

test("agregadosJSON incluye periodo, bandera de sintéticos y respeta el mínimo de 3", () => {
  const colonias = [{ id: "A", nombre: "Uno", poligono: [[0, 0], [0, 10], [10, 10], [10, 0]] }];
  const r = (id) => ({ id, lat: 5, lon: 5, tipo: "ROB", estado: "verificado", fecha: "2026-11-10" });
  const j = C.agregadosJSON([r(1), r(2), r(3)], colonias, "2026-06-01", "2026-12-01", true, "demo");
  assert.equal(j.sinteticos, true);
  assert.deepEqual(j.periodo, { desde: "2026-06-01", hasta: "2026-12-01" });
  assert.equal(j.colonias.length, 1);
  assert.equal(j.colonias[0].total, 3);
  const k = C.agregadosJSON([r(1), r(2)], colonias, "2026-06-01", "2026-12-01", false, "api");
  assert.equal(k.colonias.length, 0);
});

test("distribución día × franja: totales a mano y celdas con menos de 3 ocultas", () => {
  // 2026-12-07 es lunes; 2026-12-12 es sábado
  const rs = [
    ...varios(4, "ROB", "2026-12-07 08:00:00"),     // lunes, mañana: 4
    ...varios(3, "ROB", "2026-12-07 23:00:00"),     // lunes, noche: 3
    ...varios(2, "ROB", "2026-12-12 14:00:00"),     // sábado, tarde: 2 (se oculta)
    ...varios(3, "ROB", "2026-12-12 00:30:00"),     // sábado, madrugada: 3
    rep("ROB", "2026-12-07"),                       // sin hora: no entra
  ];
  const d = C.distribucionDiaHora(rs);
  assert.equal(d.dias[0], "Lunes");
  assert.equal(d.matriz[0][1], 4);
  assert.equal(d.matriz[0][3], 3);
  assert.equal(d.matriz[5][2], null);
  assert.equal(d.matriz[5][0], 3);
  assert.equal(d.matriz[1][0], null);
});

test("distribución día × franja: los límites de hora caen en la franja correcta", () => {
  const rs = [
    ...varios(3, "ROB", "2026-12-08 05:59:00"),   // martes, madrugada
    ...varios(3, "ROB", "2026-12-08 06:00:00"),   // martes, mañana
    ...varios(3, "ROB", "2026-12-08 18:00:00"),   // martes, noche
  ];
  const d = C.distribucionDiaHora(rs);
  assert.deepEqual(d.matriz[1], [3, 3, null, 3]);
});