/**
 * Puente oficial entre el Portal Ciudadano (E02) y el componente cartográfico (E03).
 * E03 nunca consulta APIs ni descarga archivos GeoJSON; el portal suministra todos los datos.
 */
export {
  crearMapa,
  normalizarReportes,
  vincularAgregados,
} from '../../vendor/e03-mapa/mapa-e03.js';
