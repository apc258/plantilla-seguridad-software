CREATE TABLE IF NOT EXISTS sesiones_app (
    cuenta_id BIGINT UNSIGNED PRIMARY KEY,
    hash_sesion CHAR(64) NOT NULL,
    expira_en DATETIME NOT NULL,
    actualizado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_sesion_cuenta FOREIGN KEY (cuenta_id)
        REFERENCES cuentas(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS intentos_ingreso (
    cuenta_id BIGINT UNSIGNED PRIMARY KEY,
    intentos SMALLINT UNSIGNED NOT NULL DEFAULT 0,
    ventana_inicio DATETIME NOT NULL,
    bloqueado_hasta DATETIME NULL,
    CONSTRAINT fk_intento_cuenta FOREIGN KEY (cuenta_id)
        REFERENCES cuentas(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS operaciones_ejecucion (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    cuenta_id BIGINT UNSIGNED NOT NULL,
    clave_idempotencia VARCHAR(64) NOT NULL,
    hash_solicitud CHAR(64) NOT NULL,
    estado ENUM('pendiente', 'completada', 'fallida') NOT NULL,
    respuesta LONGTEXT NULL,
    creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    actualizado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_operacion_cuenta FOREIGN KEY (cuenta_id)
        REFERENCES cuentas(id) ON DELETE CASCADE,
    UNIQUE KEY uq_operacion_cuenta_clave (cuenta_id, clave_idempotencia)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS control_programacion (
    programacion_id BIGINT UNSIGNED PRIMARY KEY,
    lease_hasta DATETIME NULL,
    reintentar_en DATETIME NULL,
    intentos_fallidos SMALLINT UNSIGNED NOT NULL DEFAULT 0,
    ultimo_error VARCHAR(500) NULL,
    ultima_ejecucion DATETIME NULL,
    CONSTRAINT fk_control_programacion FOREIGN KEY (programacion_id)
        REFERENCES programaciones(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
