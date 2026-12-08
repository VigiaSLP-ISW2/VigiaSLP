SET NAMES utf8mb4;
USE vigiaslp;
INSERT INTO tipo_delito (clave, nombre, publicacion) VALUES
('RTR','Robo a transeúnte (incluye celular)','punto'),
('RCH','Robo a casa habitación','punto'),
('RVE','Robo de vehículo','punto'),
('RAP','Robo de autopartes','punto'),
('RNE','Robo a negocio','punto'),
('RTP','Robo en transporte público','punto'),
('LES','Lesiones / riña','punto'),
('DAN','Daño a la propiedad / vandalismo','punto'),
('FRA','Fraude o extorsión (incluye telefónica)','colonia'),
('ACO','Acoso en vía pública','aproximado'),
('SOS','Actividad sospechosa','punto'),
('VFS','Violencia familiar o sexual','no');

-- Polígonos FICTICIOS: sustituir por la cartografía real (E5)
INSERT INTO colonia (nombre, area) VALUES
('Colonia de prueba Poniente', ST_GeomFromText('POLYGON((-101.03 22.10,-100.965 22.10,-100.965 22.20,-101.03 22.20,-101.03 22.10))',4326)),
('Colonia de prueba Oriente', ST_GeomFromText('POLYGON((-100.965 22.10,-100.90 22.10,-100.90 22.20,-100.965 22.20,-100.965 22.10))',4326));
INSERT INTO ageb (clave, area) SELECT CONCAT('PRUEBA-', id), area FROM colonia;

-- 500 reportes sintéticos (creado_en alineado a su fecha histórica para no disparar alertas en instalaciones nuevas)
INSERT INTO reporte (folio, tipo, ubicacion, ubicacion_publica, fecha_hecho, descripcion, canal, creado_en)
SELECT CONCAT('VS-', LPAD(n, 10, '0')), tipo,
  ST_GeomFromText(CONCAT('POINT(', x, ' ', y, ')'), 4326),
  ST_GeomFromText(CONCAT('POINT(', ROUND(x,3), ' ', ROUND(y,3), ')'), 4326),
  NOW() - INTERVAL minutos MINUTE, 'Dato sintético', 'web',
  NOW() - INTERVAL minutos MINUTE
FROM (
  SELECT seq AS n,
    ELT(1 + FLOOR(RAND()*11), 'RTR','RCH','RVE','RAP','RNE','RTP','LES','DAN','FRA','ACO','SOS') AS tipo,
    ROUND(-101.03 + RAND()*0.13, 6) AS x,
    ROUND(22.10 + RAND()*0.10, 6) AS y,
    1 + FLOOR(RAND()*259000) AS minutos
  FROM seq_1_to_500
) AS datos;
