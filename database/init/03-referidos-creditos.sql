-- =====================================================
-- MODULO 1: REFERIDOS Y CREDITOS DEL MARKETPLACE
-- Se aplica mediante migracion a la base existente.
-- =====================================================

ALTER TABLE cuentas
    ADD COLUMN codigo_referido VARCHAR(32)
        CHARACTER SET ascii COLLATE ascii_bin NULL,
    ADD COLUMN referido_por BIGINT UNSIGNED NULL,
    ADD COLUMN saldo DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    ADD UNIQUE KEY uq_cuentas_codigo_referido (codigo_referido),
    ADD KEY ix_cuentas_referido_por (referido_por),
    ADD CONSTRAINT fk_cuentas_referidor
        FOREIGN KEY (referido_por)
        REFERENCES cuentas(id)
        ON DELETE SET NULL;

CREATE TABLE IF NOT EXISTS movimientos_credito (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    cuenta_id BIGINT UNSIGNED NOT NULL,
    tipo VARCHAR(30) NOT NULL,
    monto DECIMAL(12,2) NOT NULL,
    cuenta_referencia_id BIGINT UNSIGNED NULL,
    clave_unica VARCHAR(120) NOT NULL,
    descripcion VARCHAR(255) NOT NULL,
    creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_movimientos_clave
        UNIQUE (clave_unica),

    CONSTRAINT fk_movimientos_cuenta
        FOREIGN KEY (cuenta_id)
        REFERENCES cuentas(id),

    CONSTRAINT fk_movimientos_referencia
        FOREIGN KEY (cuenta_referencia_id)
        REFERENCES cuentas(id),

    INDEX ix_movimientos_cuenta_fecha (cuenta_id, creado_en)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;