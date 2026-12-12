-- Claves API para el Marketplace. Esta sentencia es repetible.
-- Los scripts en database/init se ejecutan automaticamente SOLO en volumenes nuevos.
CREATE TABLE IF NOT EXISTS claves_api (
    cuenta_id BIGINT UNSIGNED NOT NULL PRIMARY KEY,
    hash_clave CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    creada_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_claves_api_cuenta FOREIGN KEY (cuenta_id)
        REFERENCES cuentas (id) ON DELETE CASCADE,
    CONSTRAINT uq_claves_api_hash UNIQUE (hash_clave)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
