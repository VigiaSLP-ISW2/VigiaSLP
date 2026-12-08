-- E08 · Datos de demostración (sintéticos). Ejecutar después de e08_moderacion.sql.
SET NAMES utf8mb4;
USE vigiaslp;

-- 1) Los 500 reportes sintéticos de seed.sql pasan a Validado para que mapa, tablero y
--    pruebas de E1 sigan mostrando datos (la API pública ahora solo publica Validados).
--    Queda registro en la bitácora. Solo afecta filas aún 'pendiente' con 'Dato sintético'.
INSERT INTO auditoria_moderacion (folio, moderador, fecha, estado_anterior, estado_nuevo, motivo)
SELECT folio, 'carga-inicial-E08', NOW(), 'pendiente', 'validado', 'Dato sintético de seed.sql'
FROM reporte WHERE estado = 'pendiente' AND descripcion = 'Dato sintético';
UPDATE reporte SET estado = 'validado' WHERE estado = 'pendiente' AND descripcion = 'Dato sintético';

-- 2) 15 reportes pendientes para moderar, ambos canales; los 3 primeros son candidatos a duplicado.
INSERT IGNORE INTO reporte (folio, tipo, ubicacion, ubicacion_publica, fecha_hecho, descripcion, canal)
SELECT CONCAT('E08-DEMO-', LPAD(n, 3, '0')),
  IF(n <= 3, 'RTR', ELT(1 + MOD(n - 4, 11), 'RTR','RCH','RVE','RAP','RNE','RTP','LES','DAN','FRA','ACO','SOS')),
  ST_GeomFromText(CONCAT('POINT(-100.97 ', y, ')'), 4326),
  ST_GeomFromText(CONCAT('POINT(-100.970 ', ROUND(y, 3), ')'), 4326),
  NOW() - INTERVAL 1 DAY - INTERVAL (n - 1) * 10 MINUTE,
  'Reporte sintético de demostración; sin personas reales.',
  IF(MOD(n, 2) = 1, 'web', 'telegram')
FROM (SELECT seq AS n, IF(seq <= 3, 22.15 + (seq - 1) * 0.0001, 22.15 + seq * 0.001) AS y
      FROM seq_1_to_15) AS d;
