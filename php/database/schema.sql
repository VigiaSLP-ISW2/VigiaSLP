-- ADVERTENCIA: borra y vuelve a crear las tablas de VigíaSLP
CREATE DATABASE IF NOT EXISTS vigiaslp CHARACTER SET utf8mb4;
USE vigiaslp;
DROP TABLE IF EXISTS reporte, tipo_delito, colonia, ageb;

CREATE TABLE tipo_delito (
  clave CHAR(3) PRIMARY KEY,
  nombre VARCHAR(80) NOT NULL,
  publicacion VARCHAR(10) NOT NULL DEFAULT 'punto'
    CHECK (publicacion IN ('punto','aproximado','colonia','no')),
  activo BOOLEAN NOT NULL DEFAULT TRUE
) ENGINE=InnoDB;

CREATE TABLE reporte (
  id INT AUTO_INCREMENT PRIMARY KEY,
  folio VARCHAR(15) NOT NULL UNIQUE,
  tipo CHAR(3) NOT NULL,
  ubicacion POINT NOT NULL,
  ubicacion_publica POINT NOT NULL,
  fecha_hecho DATETIME NOT NULL,
  descripcion VARCHAR(1000) NOT NULL,
  canal VARCHAR(8) NOT NULL CHECK (canal IN ('web','telegram')),
  estado VARCHAR(15) NOT NULL DEFAULT 'pendiente',
  creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (tipo) REFERENCES tipo_delito(clave),
  INDEX (fecha_hecho),
  SPATIAL INDEX (ubicacion),
  SPATIAL INDEX (ubicacion_publica)
) ENGINE=InnoDB;

CREATE TABLE colonia (
  id INT AUTO_INCREMENT PRIMARY KEY,
  nombre VARCHAR(120) NOT NULL,
  area POLYGON NOT NULL,
  SPATIAL INDEX (area)
) ENGINE=InnoDB;

CREATE TABLE ageb (
  id INT AUTO_INCREMENT PRIMARY KEY,
  clave VARCHAR(20) NOT NULL UNIQUE,
  area POLYGON NOT NULL,
  SPATIAL INDEX (area)
) ENGINE=InnoDB;
