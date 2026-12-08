// Folio RF-02.6: alfanumérico, no consecutivo, generado por el servidor (E1).
// Aquí: generador cliente solo para el mock de Avance 3; en staging lo genera E1.
const ALFABETO = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'; // sin I, O, 0, 1 para evitar confusiones
export function generarFolio(aleatorio = Math.random) {
  const bloque = () => Array.from({ length: 4 }, () => ALFABETO[Math.floor(aleatorio() * ALFABETO.length)]).join('');
  return `VIG-${bloque()}-${bloque()}`;
}
export function esFolioNoConsecutivo(a, b) {
  return a !== b;
}
