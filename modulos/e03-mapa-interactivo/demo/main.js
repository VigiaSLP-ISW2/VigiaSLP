import { crearMapa } from '../src/mapa-e03.js';
const estado = document.getElementById('estado');
const area = document.getElementById('area');
const seleccion = document.getElementById('seleccion');
const mapa = crearMapa('#mapa', {datosSinteticos:true, seleccion:true, centro:[22.158,-100.982], zoom:12});
let dataPuntos=[], dataColonias=null, dataMunicipio=null, agregados=null;
mapa.alCambiarArea(box => {area.textContent=box?.map(v=>v.toFixed(3)).join(', ')||'—';});
mapa.alSeleccionar(({latitud,longitud}) => {seleccion.textContent=`${latitud.toFixed(4)}, ${longitud.toFixed(4)}`;});
async function cargarJSON(ruta){
 const r=await fetch(ruta);
 if(!r.ok)throw new Error(`${ruta}: HTTP ${r.status}`);
 return r.json();
}
async function cargarTodo(){
 estado.textContent='Cargando GeoJSON y datos sintéticos...';
 try{
   [dataPuntos,dataColonias,dataMunicipio,agregados]=await Promise.all([
     cargarJSON('./data/reportes_sinteticos.json'),
     cargarJSON('../datos/colonias_finales.geojson'),
     cargarJSON('../datos/municipio_procesado.geojson'),
     cargarJSON('./data/agregados_e04_simulados.json')
   ]);
   mapa.mostrarReportes(dataPuntos);
   mapa.mostrarLimiteMunicipal(dataMunicipio);
   mapa.mostrarColonias(dataColonias,agregados);
   estado.textContent=`${dataPuntos.length} reportes sintéticos recibidos; ${dataColonias.features.length} colonias de E05.`;
 }catch(e){estado.textContent=`No se pudo cargar: ${e.message}`;console.error(e);}
}
document.getElementById('cargar').addEventListener('click',cargarTodo);
document.getElementById('densidad').addEventListener('click',ev=>{
 const on=ev.currentTarget.dataset.on!=='1';ev.currentTarget.dataset.on=on?'1':'0';mapa.activarDensidad(on);ev.currentTarget.textContent=on?'Volver a marcadores':'Cambiar a densidad';
});
document.getElementById('pin').addEventListener('click',()=>mapa.marcarSeleccion(22.152,-100.979));
cargarTodo();
