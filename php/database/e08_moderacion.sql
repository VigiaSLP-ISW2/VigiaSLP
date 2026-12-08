-- E08 · Moderación. Ejecutar DESPUÉS de schema.sql, seed.sql y e09_seguridad.sql (usa la tabla usuario de E09). Se puede repetir sin perder datos.
-- Respaldar antes (ver manual de E01, sección 5). No modifica schema.sql.
SET NAMES utf8mb4;
USE vigiaslp;

-- Estados del ciclo de vida (columna reporte.estado, ya existente).
-- pendiente = Recibido · en_revision = En revisión · validado · rechazado · duplicado
ALTER TABLE reporte
  ADD CONSTRAINT IF NOT EXISTS chk_reporte_estado
  CHECK (estado IN ('pendiente','en_revision','validado','rechazado','duplicado'));
ALTER TABLE reporte ADD INDEX IF NOT EXISTS idx_reporte_estado_fecha (estado, fecha_hecho);

-- Bitácora de auditoría (RF-08.7). Sin FOREIGN KEY a propósito: schema.sql hace
-- DROP TABLE reporte y fallaría si otra tabla la referenciara.
-- Si se recrea la base con schema.sql, borrar esta tabla antes de volver a aplicar este script.
CREATE TABLE IF NOT EXISTS auditoria_moderacion (
  id INT AUTO_INCREMENT PRIMARY KEY,
  folio VARCHAR(15) NOT NULL,
  moderador VARCHAR(100) NOT NULL,
  usuario_id INT UNSIGNED NULL,
  fecha DATETIME NOT NULL,
  estado_anterior VARCHAR(15) NOT NULL,
  estado_nuevo VARCHAR(15) NOT NULL,
  motivo VARCHAR(1000) NOT NULL DEFAULT '',
  INDEX (folio),
  INDEX (fecha)
) ENGINE=InnoDB;

-- Para bases que ya tenían la versión anterior de la tabla
ALTER TABLE auditoria_moderacion ADD COLUMN IF NOT EXISTS usuario_id INT UNSIGNED NULL AFTER moderador;
