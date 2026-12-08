/**
 * VigíaSLP / E03 - componente Leaflet listo para el portal (sin build de React).
 * Contrato real E02: crearMapa(contenedor, {latitud,longitud,zoom,seleccion}) y métodos
 * mostrarReportes, alCambiarArea, area, alSeleccionar, marcarSeleccion y destruir.
 * No consulta APIs de reportes, ni carga GeoJSON por su cuenta.
 * Dependencia externa: Leaflet 1.9.x cargado como window.L, o opciones.Leaflet.
 */

const TIPOS = {
  RTR: { nombre: 'Robo a transeúnte', color: '#0B6E75' },
  RCH: { nombre: 'Robo a casa habitación', color: '#C35A27' },
  RVE: { nombre: 'Robo de vehículo', color: '#6D50A3' },
  RAP: { nombre: 'Robo de autopartes', color: '#B3446C' },
  RNE: { nombre: 'Robo a negocio', color: '#4D6B23' },
  RTP: { nombre: 'Robo en transporte público', color: '#A16A1C' },
  LES: { nombre: 'Lesiones / riña', color: '#C44037' },
  DAN: { nombre: 'Vandalismo / daños', color: '#3369AB' },
  FRA: { nombre: 'Fraude / extorsión', color: '#757575' },
  ACO: { nombre: 'Acoso en vía pública', color: '#985A96' },
  SOS: { nombre: 'Actividad sospechosa', color: '#547F80' },
  VFS: { nombre: 'Violencia familiar o sexual', color: '#757575' }
};
const SIN_DATOS = '#E5E7EB';
const ESTADOS_PUBLICOS = new Set(['publicado', 'publicada', 'validado', 'validada', 'aprobado', 'aprobada', 'public']);
const NO_PUBLICABLE = new Set(['FRA', 'VFS']);
const aviso = 'Datos de reportes ciudadanos; no constituyen cifras oficiales. Emergencias: 911. Denuncia anónima: 089.';

function numero(value) {
  if (value === null || value === undefined || value === '') return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}
function claveTipo(value) {
  return String(value ?? '').trim().toUpperCase();
}
/** Normalizador defensivo: se reciben EXCLUSIVAMENTE reportes públicos del portal. */
export function normalizarReportes(puntos) {
  if (!Array.isArray(puntos)) return [];
  const resultado = [];
  for (const p of puntos) {
    if (!p || typeof p !== 'object') continue;
    const tipo = claveTipo(p.codigo ?? p.tipo ?? p.tipo_clave ?? p.clave_tipo);
    if (NO_PUBLICABLE.has(tipo)) continue;
    const estado = String(p.estado ?? '').trim().toLowerCase();
    // Si llega un estado, filtrar defensivamente; si no, el portal debe garantizar publicación.
    if (estado && !ESTADOS_PUBLICOS.has(estado)) continue;
    const lat = numero(p.lat ?? p.lat_publica ?? p.latitud ?? p.latitude);
    const lon = numero(p.lon ?? p.lon_publica ?? p.lng ?? p.longitud ?? p.longitude);
    if (lat === null || lon === null || Math.abs(lat) > 90 || Math.abs(lon) > 180) continue;
    resultado.push({
      lat, lon, tipo: tipo || 'SOS',
      fecha: p.fecha_aproximada ?? p.fecha_hecho ?? p.fecha ?? '',
      colonia: p.colonia?.nombre ?? p.colonia_nombre ?? (typeof p.colonia === 'string' ? p.colonia : ''),
      estado: estado || 'publicado',
      folio: p.folio ?? p.id ?? p.id_publico ?? '',
      titulo: typeof p.titulo === 'string' ? p.titulo : '',
    });
  }
  return resultado;
}
/** E04 usa clave = feature.properties.clave; nulos y celdas omitidas NO son cero. */
export function vincularAgregados(geojson, datosE04) {
  const mapa = new Map();
  if (datosE04 && Array.isArray(datosE04.colonias)) {
    for (const c of datosE04.colonias) {
      const id = String(c.colonia_id ?? '').trim();
      const total = numero(c.total ?? c.total_incidentes);
      if (id && total !== null && total >= Math.max(3, Number(datosE04.minimo_por_celda) || 3)) {
        mapa.set(id, total);
      }
    }
  }
  return (geojson?.features || []).map(feature => ({
    clave: String(feature?.properties?.clave ?? ''),
    nombre: String(feature?.properties?.nombre ?? 'Colonia sin nombre'),
    total: mapa.has(String(feature?.properties?.clave ?? '')) ? mapa.get(String(feature.properties.clave)) : null
  }));
}
function colorDensidad(total) {
  if (total === null || total === undefined) return SIN_DATOS;
  if (total <= 4) return '#D3E8EA';
  if (total <= 10) return '#7CB5C1';
  if (total <= 25) return '#377C94';
  return '#164E63';
}
function validarCoordenadas(lat, lon) {
  const y = numero(lat), x = numero(lon);
  return (x !== null && y !== null && Math.abs(y) <= 90 && Math.abs(x) <= 180) ? { lat: y, lon: x } : null;
}
function elemento(tag, clase = '', texto = '') {
  const e = document.createElement(tag);
  if (clase) e.className = clase;
  if (texto) e.textContent = texto;
  return e;
}
function normalizarContenedor(contenedor) {
  if (typeof contenedor === 'string') return document.querySelector(contenedor.startsWith('#') ? contenedor : `#${contenedor}`) || document.querySelector(contenedor);
  return contenedor;
}
function estiloColonia(t) {
  return { color: '#6C7E87', weight: 0.8, fillColor: colorDensidad(t), fillOpacity: t === null ? 0.16 : 0.67 };
}

export function crearMapa(contenedor, opciones = {}) {
  const L = opciones.Leaflet || globalThis.L;
  if (!L || typeof L.map !== 'function') throw new Error('E03: Leaflet (window.L) no está cargado.');
  const host = normalizarContenedor(contenedor);
  if (!host) throw new Error('E03: no se encontró el contenedor del mapa.');
  if (!host.hasAttribute('tabindex')) host.setAttribute('tabindex', '0');
  if (!host.hasAttribute('aria-label')) host.setAttribute('aria-label', 'Mapa interactivo VigíaSLP. Use flechas para desplazarse y Enter para seleccionar el centro.');
  const centro = Array.isArray(opciones.centro) ? opciones.centro : [numero(opciones.latitud ?? opciones.lat) ?? 22.1565, numero(opciones.longitud ?? opciones.lon) ?? -100.9855];
  const zoom = numero(opciones.zoom) ?? 12;
  const mapa = L.map(host, { zoomControl: true, keyboard: true, ...opciones.leafletOpciones }).setView(centro, zoom);
  const capaBase = L.tileLayer(opciones.tilesUrl || 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19, attribution: '&copy; colaboradores de OpenStreetMap', ...opciones.tilesOpciones
  }).addTo(mapa);
  const capaMarcadores = L.layerGroup().addTo(mapa);
  const capaDensidad = L.layerGroup();
  let capaColonias = null, capaLimite = null, pin = null, reportes = [], geoColonias = null, datosE04 = null;
  let callbacksArea = [], callbacksSeleccion = [], destruido = false;
  let modoDensidad = false, mostrarPoligonos = true;
  let refrescoPendiente = null;
  const clases = { control: 'e03-control', boton: 'e03-boton', leyenda: 'e03-leyenda' };

  // Botones y leyenda se crean con APIs DOM; el contenido externo nunca se interpola en HTML.
  const controles = L.control({ position: 'topright' });
  controles.onAdd = () => {
    const box = elemento('div', clases.control);
    box.setAttribute('role', 'group'); box.setAttribute('aria-label', 'Capas del mapa');
    const bMarcadores = elemento('button', clases.boton, 'Marcadores');
    bMarcadores.type = 'button'; bMarcadores.title = 'Mostrar marcadores y agrupaciones';
    bMarcadores.setAttribute('aria-pressed', 'true');
    const bDensidad = elemento('button', clases.boton, 'Densidad');
    bDensidad.type = 'button'; bDensidad.title = 'Mostrar densidad de incidentes';
    bDensidad.setAttribute('aria-pressed', 'false');
    const bColonias = elemento('button', clases.boton, 'Colonias');
    bColonias.type = 'button'; bColonias.title = 'Activar o desactivar capa de colonias';
    bColonias.setAttribute('aria-pressed', 'true');
    bMarcadores.addEventListener('click', () => cambiarModo(false));
    bDensidad.addEventListener('click', () => cambiarModo(true));
    bColonias.addEventListener('click', () => {
      mostrarPoligonos = !mostrarPoligonos;
      bColonias.setAttribute('aria-pressed', String(mostrarPoligonos));
      if (capaColonias) mostrarPoligonos ? capaColonias.addTo(mapa) : mapa.removeLayer(capaColonias);
    });
    for (const b of [bMarcadores, bDensidad, bColonias]) box.append(b);
    const bloquear = ev => ev.stopPropagation();
    ['pointerdown','mousedown','dblclick'].forEach(ev=>box.addEventListener(ev,bloquear));
    box._bMarcadores = bMarcadores;
    box._bDensidad = bDensidad;
    return box;
  };
  controles.addTo(mapa);
  const cajaControl = controles.getContainer();
  const leyendaControl = L.control({ position: 'bottomleft' });
  leyendaControl.onAdd = () => {
    const el = elemento('section', clases.leyenda);
    el.setAttribute('aria-label', 'Leyenda del mapa');
    const h = elemento('strong','', 'Tipos de incidente'); el.append(h);
    const tiposList = elemento('div', 'e03-tipos'); el.append(tiposList);
    const subt = elemento('small','',aviso); el.append(subt);
    if (opciones.datosSinteticos) el.append(elemento('small','e03-sinteticos', 'Datos sintéticos utilizados únicamente para pruebas.'));
    el._tiposList = tiposList;
    return el;
  };
  leyendaControl.addTo(mapa);
  const leyendaEl = leyendaControl.getContainer();

  function refrescarLeyenda() {
    const tipos = [...new Set(reportes.map(p=>p.tipo))].sort();
    leyendaEl._tiposList.replaceChildren();
    if (!tipos.length) leyendaEl._tiposList.append(elemento('small','', 'Sin reportes publicables en el área.'));
    for(const tipo of tipos){
      const f = elemento('div','e03-leyenda-fila');
      const punto = elemento('span','e03-leyenda-punto'); punto.style.background = TIPOS[tipo]?.color || '#4C6A75'; punto.setAttribute('aria-hidden','true');
      f.append(punto,elemento('span','',`${tipo} · ${TIPOS[tipo]?.nombre || 'Incidente'}`));leyendaEl._tiposList.append(f);
    }
  }
  function informacionPunto(p) {
    const box = elemento('div','e03-popup');
    for (const [label, valor] of [
      ['Tipo', `${p.tipo} · ${TIPOS[p.tipo]?.nombre || 'Incidente'}`],
      ['Fecha aproximada', String(p.fecha).slice(0,10) || 'No disponible'],
      ['Colonia', p.colonia || 'No especificada'],
      ['Estado', 'Publicado']
    ]) {
      const row = elemento('p');
      const strong = elemento('strong','', `${label}: `);row.append(strong,document.createTextNode(valor));box.append(row);
    }
    box.append(elemento('small','', 'Ubicación aproximada. No son cifras oficiales.'));
    return box;
  }
  function crearMarcador(p) {
    const t=TIPOS[p.tipo] || {color:'#3D6D79',nombre:'Incidente'};
    // Icono generado con texto controlado; sin insertar HTML del reporte.
    const html = `<span class="e03-pin" aria-hidden="true" style="background-color:${t.color}">${p.tipo.replace(/[^A-Z0-9]/g, '').slice(0,3)}</span>`;
    const icon = L.divIcon({className:'e03-icon',html,iconSize:[34,34],iconAnchor:[17,17]});
    const m = L.marker([p.lat,p.lon], { icon, keyboard:true, title:`${t.nombre}, ubicación aproximada`, alt:`${t.nombre}, ubicación aproximada` });
    m.bindPopup(informacionPunto(p),{maxWidth:285});
    return m;
  }
  function celdasPixeles(size=58) {
    const bins = new Map();
    for (const p of reportes) {
      const xy = mapa.project([p.lat,p.lon],mapa.getZoom());
      const clave = `${Math.floor(xy.x/size)}:${Math.floor(xy.y/size)}`;
      if(!bins.has(clave))bins.set(clave,[]);bins.get(clave).push(p);
    }
    return [...bins.values()];
  }
  function dibujarMarcadores() {
    if (destruido) return;
    capaMarcadores.clearLayers();
    // Agrupación por cuadrícula en píxeles; opera sin plugin ni build.
    for (const grupo of celdasPixeles(55)) {
      if (grupo.length===1) {capaMarcadores.addLayer(crearMarcador(grupo[0]));continue;}
      const lat = grupo.reduce((a,p)=>a+p.lat,0)/grupo.length;
      const lon = grupo.reduce((a,p)=>a+p.lon,0)/grupo.length;
      const n = grupo.length;
      const html = `<span class="e03-cluster" aria-hidden="true">${n}</span>`;
      const icon = L.divIcon({className:'e03-icon',html,iconSize:[42,42],iconAnchor:[21,21]});
      const cluster = L.marker([lat,lon], {icon, keyboard:true, title:`Grupo de ${n} reportes, pulsar para acercar`, alt:`Grupo de ${n} reportes`});
      cluster.on('click', () => mapa.setView([lat,lon],Math.min(mapa.getZoom()+2,18)));
      capaMarcadores.addLayer(cluster);
    }
  }
  function dibujarDensidad() {
    if (destruido) return;
    capaDensidad.clearLayers();
    const bins = celdasPixeles(72);
    const max = Math.max(1,...bins.map(g=>g.length));
    for(const g of bins){
      const lat = g.reduce((a,p)=>a+p.lat,0)/g.length;
      const lon = g.reduce((a,p)=>a+p.lon,0)/g.length;
      const frac=g.length/max;
      const clr=frac<.34?'#F0BF68':frac<.67?'#E68642':'#C43B39';
      const c=L.circleMarker([lat,lon], {radius:12+Math.min(27,g.length*2.5),color:clr,weight:0,fillColor:clr,fillOpacity:.38,interactive:true});
      c.bindTooltip(`Zona: ${g.length} ${g.length===1?'reporte':'reportes'} (aproximado)`);
      capaDensidad.addLayer(c);
    }
  }
  function cambiarModo(densidad) {
    if(destruido)return;
    modoDensidad=Boolean(densidad);
    if(modoDensidad){mapa.removeLayer(capaMarcadores);capaDensidad.addTo(mapa);dibujarDensidad();}
    else {mapa.removeLayer(capaDensidad);capaMarcadores.addTo(mapa);dibujarMarcadores();}
    cajaControl._bDensidad.setAttribute('aria-pressed',String(modoDensidad));
    cajaControl._bMarcadores.setAttribute('aria-pressed',String(!modoDensidad));
  }
  function cargarColonias() {
    if(capaColonias){mapa.removeLayer(capaColonias);capaColonias=null;}
    if (!geoColonias || !Array.isArray(geoColonias.features)) return;
    const entradas = vincularAgregados(geoColonias,datosE04);
    const totales = new Map(entradas.map(e=>[e.clave,e.total]));
    capaColonias=L.geoJSON(geoColonias,{
      style:f=>estiloColonia(totales.get(String(f?.properties?.clave??''))??null),
      onEachFeature:(f,layer)=>{
        const id=String(f?.properties?.clave??'');
        const total=totales.get(id);
        const txt = total===null || total===undefined ? 'Sin datos suficientes' : `${total} reportes`;
        const info = elemento('div');
        info.append(elemento('strong','',String(f?.properties?.nombre??'Colonia')),document.createTextNode(` — ${txt}`));
        layer.bindTooltip(info,{sticky:true});
      }
    });
    if(mostrarPoligonos)capaColonias.addTo(mapa);
  }
  function leerArea() {
    if(destruido)return null;
    const b=mapa.getBounds();
    return [b.getWest(),b.getSouth(),b.getEast(),b.getNorth()];
  }
  function alMover() {
    if(destruido)return;
    if(refrescoPendiente)clearTimeout(refrescoPendiente);
    refrescoPendiente=setTimeout(()=>{
      if(destruido)return;
      if(modoDensidad)dibujarDensidad();else dibujarMarcadores();
      const box=leerArea();for(const fn of [...callbacksArea])fn(box);
    },110);
  }
  function elegir(lat,lon,desdeUsuario) {
    if(destruido)return;
    const punto=validarCoordenadas(lat,lon);
    if(!punto) return;
    if(!pin) {
      pin=L.marker([punto.lat,punto.lon], {draggable:true, keyboard:true,title:'Ubicación seleccionada. Puede arrastrar el pin.',alt:'Ubicación seleccionada'}).addTo(mapa);
      pin.on('dragend',()=>{const ll=pin.getLatLng();emitirSeleccion(ll.lat,ll.lng);});
    } else pin.setLatLng([punto.lat,punto.lon]);
    if(desdeUsuario)emitirSeleccion(punto.lat,punto.lon);
  }
  function emitirSeleccion(lat,lon){
    for(const fn of [...callbacksSeleccion]) {
      // Contrato oficial E02: fn({latitud,longitud}); se conserva firma de dos argumentos como extensión.
      if(fn.length >= 2) fn(lat,lon); else fn({latitud:lat,longitud:lon});
    }
  }
  function clickMapa(ev){
    if(opciones.seleccion && callbacksSeleccion.length) elegir(ev.latlng.lat,ev.latlng.lng,true);
  }
  // Acceso por teclado: tras navegar con flechas, Enter o Espacio selecciona el centro.
  const seleccionarConTeclado = ev => {
    if (opciones.seleccion && callbacksSeleccion.length && (ev.key === 'Enter' || ev.key === ' ') && ev.target === host) {
      ev.preventDefault();
      const c = mapa.getCenter();
      elegir(c.lat, c.lng, true);
    }
  };
  host.addEventListener('keydown',seleccionarConTeclado);
  mapa.on('click',clickMapa);
  mapa.on('moveend',alMover);
  mapa.on('zoomend',alMover);
  refrescarLeyenda();

  const api = {
    /** Entrada del portal: NO realiza peticiones HTTP ni fetch. */
    mostrarReportes(puntos) {
      if(destruido)return;
      reportes=normalizarReportes(puntos);
      refrescarLeyenda();
      if(modoDensidad)dibujarDensidad();else dibujarMarcadores();
    },
    alCambiarArea(fn) {
      if(typeof fn!=='function')throw new TypeError('alCambiarArea requiere una función');
      callbacksArea.push(fn);
      return ()=>{callbacksArea=callbacksArea.filter(f=>f!==fn);};
    },
    area:leerArea,
    alSeleccionar(fn){
      if(typeof fn!=='function')throw new TypeError('alSeleccionar requiere una función');
      if (!opciones.seleccion) return ()=>{};
      callbacksSeleccion.push(fn);
      return ()=>{callbacksSeleccion=callbacksSeleccion.filter(f=>f!==fn);};
    },
    marcarSeleccion(lat,lon){ elegir(lat,lon,false); },
    destruir(){
      if(destruido)return;
      destruido=true;
      if(refrescoPendiente)clearTimeout(refrescoPendiente);
      mapa.off('click',clickMapa); mapa.off('moveend',alMover);mapa.off('zoomend',alMover);
      host.removeEventListener('keydown',seleccionarConTeclado);
      callbacksArea=[];callbacksSeleccion=[];
      mapa.remove();
    },
    /** Extensiones opcionales del E03: el contrato oficial NO exige estos métodos. */
    mostrarColonias(geojson, agregados=null){if(destruido)return;geoColonias=geojson;datosE04=agregados;cargarColonias();},
    mostrarLimiteMunicipal(geojson){
      if(destruido)return;
      if(capaLimite)mapa.removeLayer(capaLimite);
      capaLimite=L.geoJSON(geojson,{interactive:false,style:{color:'#236B5B',weight:2,fill:false,dashArray:'7,5'}}).addTo(mapa);
    },
    actualizarAgregados(datos){if(destruido)return;datosE04=datos;cargarColonias();},
    activarDensidad(activo){cambiarModo(activo);},
    obtenerMapaLeaflet(){return destruido?null:mapa;}
  };
  return api;
}
if(typeof window!=='undefined')window.crearMapaE03=crearMapa;
