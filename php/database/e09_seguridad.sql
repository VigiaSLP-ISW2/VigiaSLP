USE vigiaslp;

CREATE TABLE IF NOT EXISTS usuario (
  id             INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  nombre_usuario VARCHAR(50)  NOT NULL UNIQUE,
  password_hash  VARCHAR(255) NOT NULL,
  rol            ENUM('moderador','administrador') NOT NULL,
  activo         TINYINT(1)   NOT NULL DEFAULT 1,
  creado_en      TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
) DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS limite_tasa (
  id        BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  ip        VARCHAR(45) NOT NULL,
  accion    VARCHAR(20) NOT NULL,
  creado_en TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_ip_accion (ip, accion, creado_en),
  INDEX idx_creado (creado_en)
) DEFAULT CHARSET=utf8mb4;