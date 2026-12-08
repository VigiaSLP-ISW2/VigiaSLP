// Catálogo base SESNSP — Avance 1 §3.6 / Avance 2 §6. Fuente: E1 GET /catalogos/delitos
export const CATALOGO_DELITOS = [
  { clave: 'RTR', nombre: 'Robo a transeúnte (incluye celular)', publicable: true },
  { clave: 'RCH', nombre: 'Robo a casa habitación', publicable: true },
  { clave: 'RVE', nombre: 'Robo de vehículo', publicable: true },
  { clave: 'RAP', nombre: 'Robo de autopartes', publicable: true },
  { clave: 'RNE', nombre: 'Robo a negocio', publicable: true },
  { clave: 'RTP', nombre: 'Robo en transporte público', publicable: true },
  { clave: 'LES', nombre: 'Lesiones / riña', publicable: true },
  { clave: 'DAN', nombre: 'Daño a la propiedad / vandalismo', publicable: true },
  { clave: 'FRA', nombre: 'Fraude o extorsión (incluye telefónica)', publicable: 'por_colonia' },
  { clave: 'ACO', nombre: 'Acoso en vía pública', publicable: 'aproximado' },
  { clave: 'SOS', nombre: 'Actividad sospechosa', publicable: true },
  { clave: 'VFS', nombre: 'Violencia familiar o sexual', publicable: false },
];
export function buscarDelito(clave) {
  return CATALOGO_DELITOS.find((d) => d.clave === clave) || null;
}
export function esPublicable(clave) {
  const d = buscarDelito(clave);
  return d ? d.publicable === true || d.publicable === 'por_colonia' || d.publicable === 'aproximado' : false;
}
// RF-02.10: VFS no sigue el flujo de publicación, solo orientación.
export function requiereOrientacion(clave) {
  return clave === 'VFS';
}
