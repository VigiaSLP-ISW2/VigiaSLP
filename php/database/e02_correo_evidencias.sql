-- E02 + E08 · Notificaciones por correo (RF-02.4) y evidencias fotográficas privadas (RF-02.5)
-- Script idempotente sobre MariaDB/MySQL: seguro para instalaciones nuevas y actualizaciones.

ALTER TABLE reporte
    ADD COLUMN IF NOT EXISTS modalidad VARCHAR(16) NOT NULL DEFAULT 'anonimo' AFTER canal,
    ADD COLUMN IF NOT EXISTS correo_contacto VARCHAR(254) NULL AFTER modalidad;

CREATE TABLE IF NOT EXISTS reporte_evidencia (
    id           INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    folio        VARCHAR(15)  NOT NULL,
    archivo      VARCHAR(120) NOT NULL,
    mime         VARCHAR(40)  NOT NULL,
    tamano_bytes INT UNSIGNED NOT NULL,
    creado_en    TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_evidencia_folio (folio),
    CONSTRAINT fk_evidencia_reporte
        FOREIGN KEY (folio) REFERENCES reporte(folio)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
