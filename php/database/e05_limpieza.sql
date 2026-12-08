-- ==================================================
-- PROYECTO VIGIASLP · EQUIPO E05
-- Limpieza exclusiva de la cartografía ficticia de seed.sql (E01)
-- Ejecutar únicamente después de e05_carga.sql.
-- ==================================================

SET NAMES utf8mb4;
USE vigiaslp;

START TRANSACTION;

DELETE FROM colonia
WHERE fuente_id IS NULL
  AND nombre IN ('Colonia de prueba Poniente', 'Colonia de prueba Oriente');

DELETE FROM ageb
WHERE fuente_id IS NULL
  AND clave IN ('PRUEBA-1', 'PRUEBA-2');

COMMIT;

SELECT 'colonia_reales' AS capa, COUNT(*) AS total FROM colonia WHERE fuente_id IS NOT NULL
UNION ALL
SELECT 'ageb_reales', COUNT(*) FROM ageb WHERE fuente_id IS NOT NULL;
