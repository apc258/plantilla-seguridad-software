"""Generacion, almacenamiento y validacion de claves API de alta entropia.

La base de datos guarda solo SHA-256 de la clave, nunca su valor en claro.
La clave se genera con un generador criptograficamente seguro.
"""
import hashlib
import secrets

def nueva_clave():
    """Devuelve (clave_visible, huella_sha256) para guardado seguro."""
    clave = "mkt_" + secrets.token_urlsafe(32)
    return clave, huella(clave)


def huella(clave):
    return hashlib.sha256(clave.encode("utf-8")).hexdigest()


def guardar(cuenta_id, hash_clave):
    """Crea o revoca/sustituye la unica clave activa de la cuenta.

    La transaccion se confirma en el codigo que llama a esta funcion.
    """
    from .db import ejecutar

    ejecutar(
        "INSERT INTO claves_api (cuenta_id, hash_clave) VALUES (%s, %s) "
        "ON DUPLICATE KEY UPDATE hash_clave = VALUES(hash_clave), creada_en = CURRENT_TIMESTAMP",
        (cuenta_id, hash_clave),
    )


def buscar_cuenta_por_token(cabecera_authorization):
    """Devuelve una cuenta activa si el token Bearer coincide con una clave vigente."""
    esquema, separador, clave = (cabecera_authorization or "").partition(" ")
    if esquema.lower() != "bearer" or not separador or not clave.startswith("mkt_") or len(clave) > 128:
        return None
    from .db import consultar

    return consultar(
        "SELECT c.id, c.nombre, c.email, c.rol "
        "FROM claves_api k JOIN cuentas c ON c.id = k.cuenta_id "
        "WHERE k.hash_clave = %s AND c.estado = 'activo' LIMIT 1",
        (huella(clave),), uno=True,
    )
