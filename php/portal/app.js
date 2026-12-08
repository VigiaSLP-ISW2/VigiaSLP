/**
 * Lógica principal del Portal Web Ciudadano Integrado VigíaSLP (E02 + E03 + E04 + E05 + E08 + E06/E07).
 */

import { crearApiReal } from './src/api.js';
import { CATALOGO_DELITOS, requiereOrientacion } from './src/catalog.js';
import { crearMapa, normalizarReportes } from './src/mapa/index.js';
import {
  validarDescripcion,
  validarEvidencia,
  validarFechaHora,
  validarFolioUnificado,
  validarUbicacion,
} from './src/validation.js';
import { iniciarChatbot } from './chatbot.js';
import { iniciarConsolaModeracion } from './moderacion.js';

const api = crearApiReal('api/v1');

const TILES_OSM = 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png';

const estadoWizard = {
  paso: 1,
  tipo_delito: '',
  tipo_nombre: '',
  latitud: 22.1515,
  longitud: -100.9763,
  colonia_geo: 'Pendiente de verificar',
  ageb_geo: '',
  fecha_hora: '',
  descripcion: '',
  modalidad: 'anonimo',
  correo_verificado: '',
  evidencias: [],
};

let catalogoActivo = [...CATALOGO_DELITOS];
let oficialesCargados = false;
let cacheCartografia = null;
let visorPrincipal = null;
let visorSelector = null;
let mapaInicializado = false;
let timerGeoSelector = null;
let consolaModeracion = null;
let enviandoReporte = false;

const $ = (id) => document.getElementById(id);

function fechaLocalInput(d = new Date()) {
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/* ---------- Navegación entre apartados del sitio ---------- */
function mostrarVista(nombre) {
  const vistas = ['inicio', 'mapa', 'reportar', 'consultar', 'tablero', 'oficiales', 'moderacion'];
  const objetivo = vistas.includes(nombre) ? nombre : 'inicio';

  for (const v of vistas) {
    const el = $(`vista-${v}`);
    if (el) el.hidden = v !== objetivo;
  }

  document.querySelectorAll('.nav-btn').forEach((btn) => {
    btn.classList.toggle('activo', btn.dataset.vista === objetivo);
  });

  if (location.hash !== `#${objetivo}`) {
    history.replaceState(null, '', `#${objetivo}`);
  }

  if (objetivo === 'mapa') {
    iniciarYRefrescarMapaPrincipal();
  }
  if (objetivo === 'reportar' && estadoWizard.paso === 2) {
    inicializarMapaSelector();
  }
  if (objetivo === 'oficiales' && !oficialesCargados) {
    cargarDatosOficialesE05();
  }
  if (objetivo === 'moderacion') {
    consolaModeracion?.refrescarAhora();
  }
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

/* ---------- Carga inicial de estado e indicadores ---------- */
async function cargarResumenInicial() {
  const dot = $('estado-api-dot');
  const txt = $('estado-api-texto');
  try {
    await api.health();
    if (dot) dot.classList.add('ok');
    if (txt) txt.textContent = 'API Central E01 · E09 · E08 · E05 operativa';
  } catch {
    if (dot) dot.classList.remove('ok');
    if (txt) txt.textContent = 'API Central sin conexión (verifica XAMPP)';
  }

  try {
    const { delitos } = await api.getCatalogo();
    catalogoActivo = delitos;
  } catch {
    catalogoActivo = [...CATALOGO_DELITOS];
  }
  renderizarGridDelitos();
  poblarFiltroTiposMapa();

  try {
    const pub = await api.reportesPublicos(1);
    $('kpi-validados').textContent = String(pub?.meta?.total ?? '—');
  } catch {
    $('kpi-validados').textContent = 'Sin conexión';
  }

  try {
    const res = await api.incidenciaResumen();
    const total = res?.resumen?.incidencia_total;
    $('kpi-sesnsp').textContent = typeof total === 'number' ? total.toLocaleString('es-MX') : '—';
  } catch {
    $('kpi-sesnsp').textContent = 'Sin datos';
  }
}

/* ---------- Mapa Interactivo Ciudadano E03 (E01 + E04 + E05) ---------- */
function poblarFiltroTiposMapa() {
  const sel = $('mapa-filtro-tipo');
  if (!sel) return;
  const actual = sel.value;
  sel.replaceChildren();
  const def = document.createElement('option');
  def.value = '';
  def.textContent = 'Todos los publicables';
  sel.append(def);
  for (const d of catalogoActivo) {
    if (d.clave === 'VFS') continue;
    const opt = document.createElement('option');
    opt.value = d.clave;
    opt.textContent = d.clave === 'FRA'
      ? `${d.clave} · ${d.nombre} (solo tabulado)`
      : `${d.clave} · ${d.nombre}`;
    sel.append(opt);
  }
  sel.value = actual;
}

async function obtenerCartografiaE05() {
  if (cacheCartografia) return cacheCartografia;

  const fetchJson = async (url) => {
    const r = await fetch(url);
    if (!r.ok) throw new Error(`HTTP ${r.status} en ${url}`);
    return r.json();
  };

  const [geoColonias, geoMunicipio] = await Promise.all([
    fetchJson('tablero/datos/colonias_e05.geojson').catch(() => null),
    api.geoMunicipio().catch(() => fetchJson('portal/vendor/e03-mapa/municipio_procesado.geojson').catch(() => null)),
  ]);

  const coloniasIndex = geoColonias && window.Calculos
    ? window.Calculos.coloniasDeGeoJSON(geoColonias)
    : [];

  cacheCartografia = { geoColonias, geoMunicipio, coloniasIndex };
  return cacheCartografia;
}

function crearMapaPrincipalSiFalta() {
  if (visorPrincipal) return visorPrincipal;
  const host = $('mapa-e03-principal');
  if (!host) return null;

  visorPrincipal = crearMapa(host, {
    centro: [22.1565, -100.9855],
    zoom: 12,
    tilesUrl: TILES_OSM,
    tilesOpciones: {
      attribution: '&copy; colaboradores de OpenStreetMap',
    },
  });

  visorPrincipal.alCambiarArea((bbox) => {
    const el = $('mapa-kpi-bbox');
    if (el && Array.isArray(bbox)) {
      el.textContent = bbox.map((v) => v.toFixed(3)).join(', ');
    }
  });

  return visorPrincipal;
}

async function cargarCapaMapaPrincipal() {
  const alerta = $('mapa-alerta');
  if (alerta) {
    alerta.hidden = true;
    alerta.textContent = '';
  }

  const visor = crearMapaPrincipalSiFalta();
  if (!visor) return;

  const tipo = $('mapa-filtro-tipo')?.value || '';
  const desde = $('mapa-filtro-desde')?.value || '';
  const hasta = $('mapa-filtro-hasta')?.value || '';

  try {
    const [carto, resp] = await Promise.all([
      obtenerCartografiaE05(),
      api.reportesTodos({ desde, hasta, tipo }),
    ]);

    const reportes = resp.datos || [];
    const visibles = normalizarReportes(reportes);

    if (carto.geoMunicipio) {
      visor.mostrarLimiteMunicipal(carto.geoMunicipio);
    }

    let agregados = null;
    if (carto.geoColonias && window.Calculos && carto.coloniasIndex.length) {
      const publicables = window.Calculos.filtrarPublicables(reportes, desde || null, hasta || null, tipo || null);
      agregados = window.Calculos.agregadosJSON(
        publicables,
        carto.coloniasIndex,
        desde || 'histórico',
        hasta || 'actual',
        false,
        'API Central E01'
      );
      visor.mostrarColonias(carto.geoColonias, agregados);
    } else if (carto.geoColonias) {
      visor.mostrarColonias(carto.geoColonias, null);
    }

    visor.mostrarReportes(reportes);

    if ($('mapa-kpi-reportes')) {
      $('mapa-kpi-reportes').textContent = String(visibles.length);
    }
    if ($('mapa-kpi-colonias')) {
      $('mapa-kpi-colonias').textContent = agregados ? String(agregados.colonias.length) : '0';
    }
    const bboxActual = visor.area();
    if ($('mapa-kpi-bbox') && Array.isArray(bboxActual)) {
      $('mapa-kpi-bbox').textContent = bboxActual.map((v) => v.toFixed(3)).join(', ');
    }
  } catch (e) {
    if (alerta) {
      alerta.textContent = `No se pudieron cargar los datos en el mapa: ${e.message}`;
      alerta.hidden = false;
    }
  } finally {
    requestAnimationFrame(() => visor.obtenerMapaLeaflet()?.invalidateSize());
  }
}

async function iniciarYRefrescarMapaPrincipal() {
  if (!mapaInicializado) {
    mapaInicializado = true;
    crearMapaPrincipalSiFalta();
    await cargarCapaMapaPrincipal();
    return;
  }
  requestAnimationFrame(() => visorPrincipal?.obtenerMapaLeaflet()?.invalidateSize());
}

/* ---------- Selector interactivo de pin en Paso 2 (E02 + E03) ---------- */
function sincronizarPinSelector(lat, lon, centrar = false) {
  if (!visorSelector) return;
  const val = validarUbicacion(lat, lon);
  if (!val.valido) return;
  visorSelector.marcarSeleccion(lat, lon);
  if (centrar) {
    visorSelector.obtenerMapaLeaflet()?.panTo([lat, lon]);
  }
}

async function inicializarMapaSelector() {
  const host = $('mapa-e02-selector');
  if (!host) return;

  const latInit = Number($('inp-lat')?.value) || 22.1515;
  const lonInit = Number($('inp-lon')?.value) || -100.9763;

  if (!visorSelector) {
    visorSelector = crearMapa(host, {
      seleccion: true,
      centro: [latInit, lonInit],
      zoom: 13,
      tilesUrl: TILES_OSM,
      tilesOpciones: {
        attribution: '&copy; colaboradores de OpenStreetMap',
      },
    });

    visorSelector.alSeleccionar(({ latitud, longitud }) => {
      $('inp-lat').value = latitud.toFixed(6);
      $('inp-lon').value = longitud.toFixed(6);
      if ($('sel-colonia-rapida')) $('sel-colonia-rapida').value = '';
      if (timerGeoSelector) clearTimeout(timerGeoSelector);
      timerGeoSelector = setTimeout(() => verificarGeocodificacionInversa(), 180);
    });

    obtenerCartografiaE05().then((carto) => {
      if (!visorSelector) return;
      if (carto.geoColonias) visorSelector.mostrarColonias(carto.geoColonias, null);
      if (carto.geoMunicipio) visorSelector.mostrarLimiteMunicipal(carto.geoMunicipio);
    }).catch(() => {});
  }

  visorSelector.marcarSeleccion(latInit, lonInit);
  requestAnimationFrame(() => {
    visorSelector?.obtenerMapaLeaflet()?.invalidateSize();
  });
}

/* ---------- Asistente de Reporte E02 (4 pasos) ---------- */
function mostrarAlertaWizard(msg = '') {
  const box = $('wizard-alerta');
  if (!msg) {
    box.hidden = true;
    box.textContent = '';
  } else {
    box.textContent = msg;
    box.hidden = false;
  }
}

function irAPaso(num) {
  estadoWizard.paso = num;
  mostrarAlertaWizard('');
  [1, 2, 3, 4].forEach((p) => {
    const panel = $(`panel-paso-${p}`);
    if (panel) panel.hidden = p !== num;
  });
  $('panel-exito').hidden = true;

  document.querySelectorAll('#wizard-pasos .paso-item').forEach((li) => {
    const p = Number(li.dataset.paso);
    li.classList.toggle('activo', p === num);
    li.classList.toggle('completado', p < num);
  });

  if (num === 2) {
    inicializarMapaSelector();
    verificarGeocodificacionInversa();
  }
  if (num === 4) pintarResumen();
}

function renderizarGridDelitos() {
  const grid = $('grid-delitos');
  grid.replaceChildren();

  for (const d of catalogoActivo) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `delito-btn${d.clave === 'VFS' ? ' vfs' : ''}${estadoWizard.tipo_delito === d.clave ? ' seleccionado' : ''}`;
    btn.dataset.clave = d.clave;

    const tag = d.clave === 'VFS'
      ? 'Confidencial · Orientación 911/089'
      : d.publicable === 'por_colonia'
        ? 'Publicación por colonia'
        : d.publicable === 'aproximado'
          ? 'Ubicación aproximada'
          : 'Publicable en mapa (~110 m)';

    btn.innerHTML = `<span class="clave">${d.clave}</span><strong>${d.nombre}</strong><small>${tag}</small>`;
    btn.addEventListener('click', () => seleccionarDelito(d.clave, d.nombre));
    grid.append(btn);
  }
}

function seleccionarDelito(clave, nombre) {
  estadoWizard.tipo_delito = clave;
  estadoWizard.tipo_nombre = nombre || (catalogoActivo.find((x) => x.clave === clave)?.nombre || clave);
  mostrarAlertaWizard('');

  document.querySelectorAll('.delito-btn').forEach((b) => {
    b.classList.toggle('seleccionado', b.dataset.clave === clave);
  });

  const esVfs = requiereOrientacion(clave);
  $('panel-vfs').hidden = !esVfs;
  $('btn-p1-sig').disabled = esVfs || !clave;
}

async function verificarGeocodificacionInversa() {
  const lat = Number($('inp-lat').value);
  const lon = Number($('inp-lon').value);
  const txt = $('geo-inversa-texto');

  const val = validarUbicacion(lat, lon);
  if (!val.valido) {
    txt.textContent = `Error: ${val.error}`;
    estadoWizard.colonia_geo = 'Fuera de cobertura';
    estadoWizard.ageb_geo = '';
    return;
  }

  txt.textContent = 'Consultando polígonos reales E05…';
  try {
    const res = await api.geoInversa(lat, lon);
    const col = res?.colonia?.nombre || 'San Luis Potosí Capital';
    const ageb = res?.ageb?.clave || 'N/D';
    estadoWizard.colonia_geo = col;
    estadoWizard.ageb_geo = ageb;
    txt.textContent = `Colonia: ${col} · AGEB INEGI: ${ageb}`;
  } catch {
    estadoWizard.colonia_geo = 'San Luis Potosí Capital';
    estadoWizard.ageb_geo = '';
    txt.textContent = 'Coordenada válida dentro del municipio de SLP.';
  }
}

function pintarResumen() {
  const dl = $('resumen-reporte');
  const pares = [
    ['Categoría', `${estadoWizard.tipo_nombre} (${estadoWizard.tipo_delito})`],
    ['Ubicación', `${estadoWizard.latitud.toFixed(5)}, ${estadoWizard.longitud.toFixed(5)} · ${estadoWizard.colonia_geo}`],
    ['Fecha del hecho', estadoWizard.fecha_hora.replace('T', ' ')],
    ['Modalidad', estadoWizard.modalidad === 'identificado' ? `Identificado (${estadoWizard.correo_verificado})` : 'Anónimo'],
    ['Descripción', estadoWizard.descripcion],
    ['Evidencias validadas', estadoWizard.evidencias.length ? `${estadoWizard.evidencias.length} archivo(s) JPG/PNG` : 'Ninguna'],
  ];
  dl.replaceChildren();
  for (const [k, v] of pares) {
    const dt = document.createElement('dt');
    dt.textContent = k;
    const dd = document.createElement('dd');
    dd.textContent = v;
    dl.append(dt, dd);
  }
}

function renderizarPreviewEvidencias(archivos) {
  const cont = $('evidencia-preview');
  if (!cont) return;
  cont.querySelectorAll('img[data-blob-url]').forEach((img) => {
    try { URL.revokeObjectURL(img.dataset.blobUrl); } catch { /* noop */ }
  });
  cont.replaceChildren();
  if (!archivos || !archivos.length) {
    cont.hidden = true;
    return;
  }
  cont.hidden = false;
  for (const archivo of archivos) {
    const item = document.createElement('div');
    item.className = 'evidencia-preview-item';
    const url = URL.createObjectURL(archivo);
    const img = document.createElement('img');
    img.src = url;
    img.alt = archivo.name || 'Evidencia seleccionada';
    img.dataset.blobUrl = url;
    const meta = document.createElement('div');
    meta.className = 'evidencia-preview-meta';
    const kb = Math.max(1, Math.round(archivo.size / 1024));
    const stNombre = document.createElement('strong');
    stNombre.className = 'mono';
    stNombre.textContent = archivo.name;
    const smDetalle = document.createElement('small');
    smDetalle.textContent = `${archivo.type || 'imagen'} · ${kb} KB · Se limpiarán metadatos EXIF`;
    meta.append(stNombre, smDetalle);
    item.append(img, meta);
    cont.append(item);
  }
}

function reiniciarWizard() {
  estadoWizard.tipo_delito = '';
  estadoWizard.tipo_nombre = '';
  estadoWizard.descripcion = '';
  estadoWizard.modalidad = 'anonimo';
  estadoWizard.correo_verificado = '';
  estadoWizard.evidencias = [];
  $('inp-descripcion').value = '';
  $('desc-count').textContent = '0';
  $('inp-correo').value = '';
  $('wrap-correo').hidden = true;
  const radAnon = document.querySelector('input[name="modalidad"][value="anonimo"]');
  if (radAnon) radAnon.checked = true;
  $('inp-evidencia').value = '';
  renderizarPreviewEvidencias([]);
  const avisoExtra = $('exito-aviso-extra');
  if (avisoExtra) {
    avisoExtra.hidden = true;
    avisoExtra.textContent = '';
  }
  $('inp-fecha').value = fechaLocalInput();
  $('panel-vfs').hidden = true;
  $('btn-p1-sig').disabled = true;
  renderizarGridDelitos();
  irAPaso(1);
}

/* ---------- Consulta por folio (E02 + E08) ---------- */
async function ejecutarConsultaFolio(folioRaw) {
  const folio = String(folioRaw || '').trim().toUpperCase();
  const errBox = $('consulta-error');
  const card = $('consulta-resultado');
  errBox.hidden = true;
  card.hidden = true;

  const val = validarFolioUnificado(folio);
  if (!val.valido) {
    errBox.textContent = val.error;
    errBox.hidden = false;
    return;
  }

  try {
    const data = await api.consultarFolio(folio);
    const estado = data.estado || 'pendiente';
    const etiqueta = data.estado_etiqueta || estado;

    $('res-folio').textContent = data.folio || folio;
    const badge = $('res-estado-badge');
    badge.textContent = etiqueta;
    badge.className = `badge-estado ${estado}`;

    const pasos = $('res-ciclo-vida').querySelectorAll('li');
    pasos[0].classList.toggle('activo', ['pendiente', 'en_revision', 'validado', 'rechazado', 'duplicado'].includes(estado));
    pasos[1].classList.toggle('activo', ['en_revision', 'validado', 'rechazado', 'duplicado'].includes(estado));
    pasos[2].classList.toggle('activo', ['validado', 'rechazado', 'duplicado'].includes(estado));
    pasos[2].textContent = ['validado', 'rechazado', 'duplicado'].includes(estado)
      ? `3. ${etiqueta}`
      : '3. Resolución final';

    const mensajes = {
      pendiente: 'Tu reporte fue recibido correctamente y espera ser tomado por un moderador (E08).',
      en_revision: 'Un moderador está revisando la coherencia del reporte y posibles duplicados.',
      validado: 'Reporte validado y publicado en la capa ciudadana del mapa y del Tablero Analítico (E04).',
      rechazado: 'Reporte marcado como rechazado durante moderación; no aparece en la vista pública.',
      duplicado: 'Reporte agrupado como duplicado de otro incidente cercano ya registrado.',
    };
    $('res-estado-detalle').textContent = mensajes[estado] || 'Estado obtenido desde la API central VigíaSLP.';
    card.hidden = false;
  } catch (e) {
    errBox.textContent = e.status === 404
      ? `No se encontró ningún reporte registrado con el folio ${folio}.`
      : `Error al consultar la API: ${e.message}`;
    errBox.hidden = false;
  }
}

/* ---------- Datos Oficiales SESNSP (E05) ---------- */
async function cargarDatosOficialesE05() {
  oficialesCargados = true;
  try {
    const [resumen, fuentes] = await Promise.all([api.incidenciaResumen(), api.fuentesOficiales()]);

    const tbodyAnios = $('tbody-sesnsp-anios');
    tbodyAnios.replaceChildren();
    for (const fila of resumen.por_anio || []) {
      const tr = document.createElement('tr');
      tr.innerHTML = `<td><strong>${fila.anio}</strong></td><td>${fila.registros.toLocaleString('es-MX')}</td><td>${fila.incidencia.toLocaleString('es-MX')}</td>`;
      tbodyAnios.append(tr);
    }

    const tbodyTipos = $('tbody-sesnsp-tipos');
    tbodyTipos.replaceChildren();
    for (const fila of (resumen.por_tipo || []).slice(0, 10)) {
      const tr = document.createElement('tr');
      tr.innerHTML = `<td>${fila.tipo_delito_sesnsp}</td><td><strong>${fila.incidencia.toLocaleString('es-MX')}</strong></td>`;
      tbodyTipos.append(tr);
    }

    const contFuentes = $('lista-fuentes-e05');
    contFuentes.replaceChildren();
    for (const f of fuentes.datos || []) {
      const card = document.createElement('div');
      card.className = 'fuente-item';
      card.innerHTML = `<strong>${f.codigo} · ${f.nombre}</strong><div>${f.institucion}${f.version ? ` (${f.version})` : ''}</div><small>Estado: ${f.estado_validacion}</small>`;
      contFuentes.append(card);
    }
  } catch (e) {
    $('tbody-sesnsp-anios').innerHTML = `<tr><td colspan="3">Error al cargar datos E05: ${e.message}</td></tr>`;
  }
}

/* ---------- Eventos del DOM ---------- */
function enlazarEventos() {
  document.querySelectorAll('[data-vista]').forEach((el) => {
    el.addEventListener('click', (ev) => {
      ev.preventDefault();
      mostrarVista(el.dataset.vista);
    });
  });

  // Wizard E02
  $('btn-reiniciar-wizard').addEventListener('click', reiniciarWizard);
  $('btn-cambiar-desde-vfs').addEventListener('click', () => {
    estadoWizard.tipo_delito = '';
    $('panel-vfs').hidden = true;
    $('btn-p1-sig').disabled = true;
    renderizarGridDelitos();
  });
  $('btn-p1-sig').addEventListener('click', () => irAPaso(2));
  $('btn-p2-ant').addEventListener('click', () => irAPaso(1));

  $('sel-colonia-rapida').addEventListener('change', (ev) => {
    if (!ev.target.value) return;
    const [la, lo] = ev.target.value.split(',');
    const lat = Number(la);
    const lon = Number(lo);
    $('inp-lat').value = lat.toFixed(6);
    $('inp-lon').value = lon.toFixed(6);
    sincronizarPinSelector(lat, lon, true);
    verificarGeocodificacionInversa();
  });

  ['inp-lat', 'inp-lon'].forEach((id) => {
    $(id).addEventListener('change', () => {
      const lat = Number($('inp-lat').value);
      const lon = Number($('inp-lon').value);
      sincronizarPinSelector(lat, lon, true);
      verificarGeocodificacionInversa();
    });
  });

  $('btn-verificar-geo').addEventListener('click', () => {
    const lat = Number($('inp-lat').value);
    const lon = Number($('inp-lon').value);
    sincronizarPinSelector(lat, lon, true);
    verificarGeocodificacionInversa();
  });

  $('btn-gps-web').addEventListener('click', () => {
    if (!navigator.geolocation) {
      mostrarAlertaWizard('Tu navegador no soporta geolocalización GPS. Selecciona en el mapa o ingresa coordenadas.');
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const lat = pos.coords.latitude;
        const lon = pos.coords.longitude;
        $('inp-lat').value = lat.toFixed(6);
        $('inp-lon').value = lon.toFixed(6);
        sincronizarPinSelector(lat, lon, true);
        verificarGeocodificacionInversa();
      },
      () => mostrarAlertaWizard('No se obtuvo permiso de ubicación GPS. Haz clic en el mapa o elige una colonia.')
    );
  });

  $('btn-p2-sig').addEventListener('click', () => {
    const lat = Number($('inp-lat').value);
    const lon = Number($('inp-lon').value);
    const val = validarUbicacion(lat, lon);
    if (!val.valido) {
      mostrarAlertaWizard(val.error);
      return;
    }
    estadoWizard.latitud = lat;
    estadoWizard.longitud = lon;
    if (!$('inp-fecha').value) $('inp-fecha').value = fechaLocalInput();
    irAPaso(3);
  });

  $('btn-p3-ant').addEventListener('click', () => irAPaso(2));

  document.querySelectorAll('input[name="modalidad"]').forEach((r) => {
    r.addEventListener('change', () => {
      $('wrap-correo').hidden = r.value !== 'identificado' || !r.checked;
    });
  });

  $('inp-descripcion').addEventListener('input', (ev) => {
    $('desc-count').textContent = String(ev.target.value.trim().length);
  });

  $('inp-evidencia').addEventListener('change', (ev) => {
    const archivos = Array.from(ev.target.files || []);
    if (!archivos.length) {
      mostrarAlertaWizard('');
      renderizarPreviewEvidencias([]);
      return;
    }
    const ve = validarEvidencia(archivos);
    if (!ve.valido) {
      mostrarAlertaWizard(ve.error);
      ev.target.value = '';
      renderizarPreviewEvidencias([]);
      return;
    }
    mostrarAlertaWizard('');
    renderizarPreviewEvidencias(archivos);
  });

  $('btn-p3-sig').addEventListener('click', () => {
    const fechaVal = $('inp-fecha').value;
    const vf = validarFechaHora(fechaVal);
    if (!vf.valido) return mostrarAlertaWizard(vf.error);

    const desc = $('inp-descripcion').value.trim();
    const vd = validarDescripcion(desc);
    if (!vd.valido) return mostrarAlertaWizard(vd.error);

    const mod = document.querySelector('input[name="modalidad"]:checked')?.value || 'anonimo';
    const correo = $('inp-correo').value.trim();
    if (mod === 'identificado' && !correo.includes('@')) {
      return mostrarAlertaWizard('Ingresa un correo electrónico válido para la modalidad identificada.');
    }

    const archivos = Array.from($('inp-evidencia').files || []);
    if (archivos.length) {
      const ve = validarEvidencia(archivos);
      if (!ve.valido) return mostrarAlertaWizard(ve.error);
    }

    estadoWizard.fecha_hora = fechaVal;
    estadoWizard.descripcion = desc;
    estadoWizard.modalidad = mod;
    estadoWizard.correo_verificado = correo;
    estadoWizard.evidencias = archivos;
    irAPaso(4);
  });

  $('btn-p4-ant').addEventListener('click', () => irAPaso(3));

  $('btn-enviar-reporte').addEventListener('click', async () => {
    if (enviandoReporte) return;
    if (!$('chk-aviso').checked) {
      return mostrarAlertaWizard('Debes confirmar el aviso ciudadano antes de enviar.');
    }
    const btn = $('btn-enviar-reporte');
    enviandoReporte = true;
    btn.disabled = true;
    mostrarAlertaWizard('');
    try {
      const res = await api.crearReporte(estadoWizard);
      const folio = res.folio || 'SIN-FOLIO';
      $('folio-resultado').textContent = folio;
      const avisoExtra = $('exito-aviso-extra');
      if (avisoExtra) {
        const notas = [];
        if (Number(res.evidencias_guardadas || 0) > 0) {
          notas.push(
            `Evidencias fotográficas almacenadas de forma privada (sin EXIF): ${res.evidencias_guardadas} archivo(s) disponibles exclusivamente para moderación E08.`
          );
        }
        if (estadoWizard.modalidad === 'identificado') {
          if (res.correo_notificado) {
            notas.push(
              `Confirmación enviada al correo ${estadoWizard.correo_verificado}. También recibirás avisos automáticos en cada cambio de fase (revisión, validación o descarte).`
            );
          } else {
            notas.push(
              `Correo ${estadoWizard.correo_verificado} registrado para seguimiento por fase (el envío automático quedará activo al completarse la verificación del remitente en Resend).`
            );
          }
        }
        avisoExtra.textContent = notas.join(' ');
        avisoExtra.hidden = notas.length === 0;
      }
      $('panel-paso-4').hidden = true;
      $('panel-exito').hidden = false;
      consolaModeracion?.refrescarAhora();
      $('btn-ir-consultar-folio').onclick = () => {
        $('inp-folio-consulta').value = folio;
        mostrarVista('consultar');
        ejecutarConsultaFolio(folio);
      };
    } catch (e) {
      const msg = e.status === 429
        ? 'Límite temporal de envíos alcanzado (seguridad E09: máx. 10 reportes cada 10 minutos). Intenta de nuevo en unos minutos.'
        : `No se pudo registrar el reporte: ${e.message}`;
      mostrarAlertaWizard(msg);
    } finally {
      enviandoReporte = false;
      btn.disabled = false;
    }
  });

  $('btn-copiar-folio').addEventListener('click', async () => {
    const f = $('folio-resultado').textContent;
    try {
      await navigator.clipboard.writeText(f);
      $('btn-copiar-folio').textContent = 'Copiado';
      setTimeout(() => { $('btn-copiar-folio').textContent = 'Copiar folio'; }, 1800);
    } catch { /* sin portapapeles */ }
  });

  $('btn-nuevo-reporte-despues').addEventListener('click', reiniciarWizard);

  // Consulta por folio
  $('form-consultar-folio').addEventListener('submit', (ev) => {
    ev.preventDefault();
    ejecutarConsultaFolio($('inp-folio-consulta').value);
  });

  // Controles del apartado Tablero Analítico E04
  const iframeE04 = $('iframe-tablero-e04');
  $('btn-tablero-recargar').addEventListener('click', () => { iframeE04.contentWindow?.location.reload(); });

  // Controles del Mapa Interactivo E03
  $('form-filtros-mapa').addEventListener('submit', (ev) => {
    ev.preventDefault();
    cargarCapaMapaPrincipal();
  });
  $('btn-mapa-limpiar').addEventListener('click', () => {
    $('mapa-filtro-tipo').value = '';
    $('mapa-filtro-desde').value = '';
    $('mapa-filtro-hasta').value = '';
    cargarCapaMapaPrincipal();
  });
  $('btn-mapa-recargar').addEventListener('click', cargarCapaMapaPrincipal);
  $('btn-mapa-centrar').addEventListener('click', () => {
    visorPrincipal?.obtenerMapaLeaflet()?.setView([22.1565, -100.9855], 12);
  });
  $('btn-mapa-estilo').addEventListener('click', (ev) => {
    const btn = ev.currentTarget;
    const siguiente = btn.dataset.estilo === 'oscuro' ? 'estandar' : 'oscuro';
    btn.dataset.estilo = siguiente;
    btn.textContent = siguiente === 'oscuro' ? 'Mapa base: Oscuro' : 'Mapa base: Estándar';
    $('mapa-e03-principal')?.classList.toggle('mapa-tema-oscuro', siguiente === 'oscuro');
  });
}

/* ---------- Inicialización ---------- */
$('inp-fecha').value = fechaLocalInput();
enlazarEventos();

iniciarChatbot({
  api,
  alIrAReportar: (clavePre = '', descPre = '') => {
    mostrarVista('reportar');
    if (clavePre && clavePre !== 'VFS') {
      seleccionarDelito(clavePre);
      if (descPre && descPre.length >= 20) {
        $('inp-descripcion').value = descPre;
        $('desc-count').textContent = String(descPre.length);
      }
      irAPaso(2);
    } else {
      irAPaso(1);
    }
  },
  alIrATablero: () => mostrarVista('tablero'),
  alIrAMapa: () => mostrarVista('mapa'),
  alIrAConsultar: (folio) => {
    mostrarVista('consultar');
    if (folio) {
      $('inp-folio-consulta').value = folio;
      ejecutarConsultaFolio(folio);
    }
  },
});

consolaModeracion = iniciarConsolaModeracion({
  apiBase: 'api/v1',
  alCambiarDatos: () => {
    cargarResumenInicial();
    if (mapaInicializado) cargarCapaMapaPrincipal();
    const iframe = $('iframe-tablero-e04');
    if (iframe && iframe.contentWindow) iframe.contentWindow.location.reload();
  },
});

poblarFiltroTiposMapa();
cargarResumenInicial();
const hashInicial = (location.hash || '#inicio').replace('#', '');
mostrarVista(hashInicial);
