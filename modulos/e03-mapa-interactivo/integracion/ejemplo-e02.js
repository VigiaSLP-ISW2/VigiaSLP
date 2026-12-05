/** EJEMPLO, no implementación verificada de E02. El portal sigue siendo dueño de los datos. */
import { crearMapa } from '../src/mapa-e03.js';

/** @param {object} p Datos del portal ya filtrados y aprobados. */
export function montarMapaEnPortal({contenedor, reportesPublicos = [], coloniasGeoJSON = null,
  limiteMunicipal = null, agregadosE04 = null, alArea = null, alSeleccion = null,
  opciones = {}}) {
  const visor = crearMapa(contenedor, opciones);
  const cancelar = [];
  if (typeof alArea === 'function') cancelar.push(visor.alCambiarArea(alArea));
  if (typeof alSeleccion === 'function') cancelar.push(visor.alSeleccionar(alSeleccion));
  visor.mostrarReportes(reportesPublicos);
  if (limiteMunicipal) visor.mostrarLimiteMunicipal(limiteMunicipal);
  if (coloniasGeoJSON) visor.mostrarColonias(coloniasGeoJSON, agregadosE04);
  return {
    visor,
    actualizarReportes: puntosPublicos => visor.mostrarReportes(puntosPublicos),
    actualizarColonias: (poligonos, agregados) => visor.mostrarColonias(poligonos, agregados),
    destruir: () => { cancelar.forEach(fn => fn()); visor.destruir(); },
  };
}
