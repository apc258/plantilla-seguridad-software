-- AI Agent Marketplace
-- Modulo 2: Catalogo de agentes

CREATE TABLE IF NOT EXISTS agentes (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    desarrollador_id BIGINT UNSIGNED NOT NULL,
    nombre VARCHAR(120) NOT NULL,
    descripcion TEXT NOT NULL,
    precio DECIMAL(12,2) NOT NULL,
    categoria VARCHAR(80) NOT NULL,
    endpoint_prueba VARCHAR(500) NOT NULL,
    modelo VARCHAR(150) NOT NULL,

    estado ENUM(
        'pendiente',
        'aprobado',
        'rechazado'
    ) NOT NULL DEFAULT 'pendiente',

    revisado_por BIGINT UNSIGNED NULL,
    revisado_en DATETIME NULL,
    motivo_rechazo VARCHAR(500) NULL,

    creado_en TIMESTAMP NOT NULL
        DEFAULT CURRENT_TIMESTAMP,

    actualizado_en TIMESTAMP NOT NULL
        DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT fk_agente_desarrollador
        FOREIGN KEY (desarrollador_id)
        REFERENCES cuentas(id),

    CONSTRAINT fk_agente_administrador
        FOREIGN KEY (revisado_por)
        REFERENCES cuentas(id),

    CONSTRAINT chk_agente_precio
        CHECK (precio >= 0),

    INDEX ix_agentes_estado (estado),
    INDEX ix_agentes_categoria (categoria),
    INDEX ix_agentes_desarrollador (desarrollador_id)

) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_0900_ai_ci;