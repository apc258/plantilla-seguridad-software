CREATE TABLE IF NOT EXISTS ejecuciones (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 cuenta_id BIGINT UNSIGNED NOT NULL,
 agente_id BIGINT UNSIGNED NOT NULL,
 costo DECIMAL(12,2) NOT NULL,
 prompt TEXT NOT NULL,
 resultado TEXT NOT NULL,
 creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY (cuenta_id) REFERENCES cuentas(id),
 FOREIGN KEY (agente_id) REFERENCES agentes(id),
 INDEX ix_ejecuciones_cuenta_fecha(cuenta_id, creado_en)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS programaciones (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 cuenta_id BIGINT UNSIGNED NOT NULL,
 agente_id BIGINT UNSIGNED NOT NULL,
 prompt TEXT NOT NULL,
 tipo ENUM('intervalo','saldo') NOT NULL,
 intervalo_segundos INT UNSIGNED NULL,
 umbral_saldo DECIMAL(12,2) NULL,
 proxima_ejecucion DATETIME NULL,
 activa BOOLEAN NOT NULL DEFAULT TRUE,
 creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY (cuenta_id) REFERENCES cuentas(id),
 FOREIGN KEY (agente_id) REFERENCES agentes(id),
 INDEX ix_programaciones_pendientes(activa, proxima_ejecucion)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
