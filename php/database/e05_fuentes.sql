-- ==================================================
-- PROYECTO VIGIASLP · EQUIPO E05
-- Estructuras de datos oficiales y cartografía real
-- Ejecutar después de schema.sql, seed.sql, e09_seguridad.sql y e08_moderacion.sql.
-- Idempotente: seguro de re-ejecutar sin perder datos existentes.
-- ==================================================

SET NAMES utf8mb4;
USE vigiaslp;

-- 1. Inventario de fuentes externas
CREATE TABLE IF NOT EXISTS fuente_datos (
  id                INT AUTO_INCREMENT PRIMARY KEY,
  codigo            VARCHAR(50)  NOT NULL UNIQUE,
  nombre            VARCHAR(150) NOT NULL,
  institucion       VARCHAR(150) NOT NULL,
  version           VARCHAR(50)  NULL,
  url               VARCHAR(500) NULL,
  fecha_descarga    TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  estado_validacion VARCHAR(60)  NOT NULL DEFAULT 'pendiente_validacion',
  observaciones     TEXT         NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 2. Límite municipal (INEGI)
CREATE TABLE IF NOT EXISTS limite_municipal (
  id                  INT AUTO_INCREMENT PRIMARY KEY,
  clave               VARCHAR(5)   NOT NULL UNIQUE,
  nombre              VARCHAR(150) NOT NULL,
  poblacion           INT UNSIGNED NULL,
  area                GEOMETRY     NOT NULL,
  fuente_id           INT          NULL,
  fecha_procesamiento DATETIME     NULL,
  SPATIAL INDEX (area),
  CONSTRAINT fk_limite_fuente FOREIGN KEY (fuente_id) REFERENCES fuente_datos(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 3. Ampliación de la tabla colonia (E01) para admitir GEOMETRY y trazabilidad E05
ALTER TABLE colonia
  MODIFY COLUMN area GEOMETRY NOT NULL,
  ADD COLUMN IF NOT EXISTS clave               VARCHAR(50)   NULL,
  ADD COLUMN IF NOT EXISTS codigo_postal       VARCHAR(5)    NULL,
  ADD COLUMN IF NOT EXISTS otros_cp            VARCHAR(255)  NULL,
  ADD COLUMN IF NOT EXISTS fuente_id           INT           NULL,
  ADD COLUMN IF NOT EXISTS porcentaje_dentro   DECIMAL(7,4)  NULL,
  ADD COLUMN IF NOT EXISTS estado_territorial  VARCHAR(30)   NULL,
  ADD COLUMN IF NOT EXISTS fecha_procesamiento DATETIME      NULL;

ALTER TABLE colonia
  ADD UNIQUE INDEX IF NOT EXISTS uq_colonia_clave (clave),
  ADD INDEX IF NOT EXISTS idx_colonia_fuente (fuente_id);

-- 4. Ampliación de la tabla ageb (E01) para admitir MultiPolygon (GEOMETRY) y metadatos INEGI
ALTER TABLE ageb
  MODIFY COLUMN area GEOMETRY NOT NULL,
  ADD COLUMN IF NOT EXISTS clave_municipio     VARCHAR(5)    NULL,
  ADD COLUMN IF NOT EXISTS tipo_ageb           VARCHAR(10)   NULL,
  ADD COLUMN IF NOT EXISTS poblacion           INT UNSIGNED  NULL,
  ADD COLUMN IF NOT EXISTS fuente_id           INT           NULL,
  ADD COLUMN IF NOT EXISTS fecha_procesamiento DATETIME      NULL;

ALTER TABLE ageb
  ADD INDEX IF NOT EXISTS idx_ageb_fuente (fuente_id),
  ADD INDEX IF NOT EXISTS idx_ageb_mun_tipo (clave_municipio, tipo_ageb);

-- 5. Equivalencias propuestas catálogo E01 <-> SESNSP
CREATE TABLE IF NOT EXISTS equivalencia_sesnsp (
  id                INT AUTO_INCREMENT PRIMARY KEY,
  clave_e01         CHAR(3)      NOT NULL,
  categoria_sesnsp  VARCHAR(255) NULL,
  tipo_equivalencia VARCHAR(30)  NOT NULL,
  metodologia       VARCHAR(30)  NOT NULL,
  observaciones     TEXT         NULL,
  estado_validacion VARCHAR(60)  NOT NULL,
  fuente_id         INT          NOT NULL,
  fecha_elaboracion DATETIME     NULL,
  CONSTRAINT fk_equiv_delito FOREIGN KEY (clave_e01) REFERENCES tipo_delito(clave),
  CONSTRAINT fk_equiv_fuente FOREIGN KEY (fuente_id) REFERENCES fuente_datos(id),
  INDEX idx_equiv_clave (clave_e01),
  INDEX idx_equiv_fuente (fuente_id, metodologia)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 6. Incidencia delictiva oficial municipal (SESNSP, separada de reporte ciudadano)
CREATE TABLE IF NOT EXISTS incidencia_sesnsp (
  id                 INT AUTO_INCREMENT PRIMARY KEY,
  clave_municipio    VARCHAR(5)   NOT NULL,
  anio               SMALLINT     NOT NULL,
  mes                TINYINT      NOT NULL,
  bien_juridico      VARCHAR(150) NOT NULL,
  tipo_delito_sesnsp VARCHAR(150) NOT NULL,
  subtipo_delito     VARCHAR(150) NOT NULL,
  modalidad          VARCHAR(150) NOT NULL,
  clave_e01          CHAR(3)      NULL,
  cantidad           INT UNSIGNED NOT NULL DEFAULT 0,
  metodologia        VARCHAR(30)  NOT NULL,
  fuente_id          INT          NOT NULL,
  CONSTRAINT fk_inc_delito FOREIGN KEY (clave_e01) REFERENCES tipo_delito(clave),
  CONSTRAINT fk_inc_fuente FOREIGN KEY (fuente_id) REFERENCES fuente_datos(id),
  INDEX idx_inc_periodo (anio, mes),
  INDEX idx_inc_tipo (tipo_delito_sesnsp),
  INDEX idx_inc_subtipo (subtipo_delito),
  INDEX idx_inc_fuente_mun (fuente_id, clave_municipio, metodologia)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 7. Bitácora de procesos de carga E05
CREATE TABLE IF NOT EXISTS bitacora_carga (
  id                  INT AUTO_INCREMENT PRIMARY KEY,
  fuente_id           INT          NOT NULL,
  proceso             VARCHAR(150) NOT NULL,
  archivo             VARCHAR(255) NULL,
  registros_leidos    INT UNSIGNED NOT NULL DEFAULT 0,
  registros_cargados  INT UNSIGNED NOT NULL DEFAULT 0,
  registros_excluidos INT UNSIGNED NOT NULL DEFAULT 0,
  estado              VARCHAR(30)  NOT NULL,
  detalle             TEXT         NULL,
  registrado_en       TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_bitacora_fuente FOREIGN KEY (fuente_id) REFERENCES fuente_datos(id),
  INDEX idx_bitacora_fuente (fuente_id, estado)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
