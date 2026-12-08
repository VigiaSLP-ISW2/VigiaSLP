-- E08 · Validación inicial de los 500 reportes base de seed.sql (sin folios E08-DEMO-*).
SET NAMES utf8mb4;
USE vigiaslp;

-- Los 500 reportes base de seed.sql pasan a Validado para poblar mapa y tablero desde el inicio.
INSERT INTO auditoria_moderacion (folio, moderador, fecha, estado_anterior, estado_nuevo, motivo)
SELECT folio, 'carga-inicial-E08', fecha_hecho, 'pendiente', 'validado', 'Validación inicial de datos base'
FROM reporte WHERE estado = 'pendiente' AND descripcion = 'Dato sintético';
UPDATE reporte SET estado = 'validado' WHERE estado = 'pendiente' AND descripcion = 'Dato sintético';
