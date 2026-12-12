"""Funciones para gestionar referidos y créditos del Marketplace."""

import secrets

from .db import conexion, consultar, ejecutar


CREDITO_REFERIDO = 5.00
MAX_REFERIDOS_RECOMPENSADOS = 5


def generar_codigo():
    """Genera un código aleatorio y comprueba que no exista."""
    for _ in range(20):
        codigo = "REF" + secrets.token_hex(8).upper()

        existente = consultar(
            "SELECT id FROM cuentas WHERE codigo_referido = %s",
            (codigo,),
            uno=True,
        )

        if not existente:
            return codigo

    raise RuntimeError("No fue posible generar un código de referido único.")


def asegurar_codigo(cuenta_id):
    """Devuelve el código propio de una cuenta o genera uno."""
    cuenta = consultar(
        "SELECT id, codigo_referido FROM cuentas WHERE id = %s",
        (cuenta_id,),
        uno=True,
    )

    if not cuenta:
        raise ValueError("La cuenta no existe.")

    if cuenta["codigo_referido"]:
        return cuenta["codigo_referido"]

    codigo = generar_codigo()

    ejecutar(
        """
        UPDATE cuentas
        SET codigo_referido = %s
        WHERE id = %s AND codigo_referido IS NULL
        """,
        (codigo, cuenta_id),
    )

    return consultar(
        "SELECT codigo_referido FROM cuentas WHERE id = %s",
        (cuenta_id,),
        uno=True,
    )["codigo_referido"]


def buscar_referidor(codigo):
    """Busca al propietario de un código de referido activo."""
    if not codigo:
        return None

    return consultar(
        """
        SELECT id, nombre, rol
        FROM cuentas
        WHERE codigo_referido = %s
          AND estado = 'activo'
          AND referido_por IS NULL
        """,
        (codigo.strip(),),
        uno=True,
    )


def acreditar_referido(id_referidor, id_referido):
    """
    Acredita 5 USD una sola vez por cada referido aprobado.

    No confirma la transacción: el llamador debe ejecutar confirmar()
    o rollback() junto con el cambio de estado de la cuenta.
    """
    if not id_referidor or not id_referido:
        raise ValueError("Los identificadores del referido son obligatorios.")

    if id_referidor == id_referido:
        raise ValueError("Una cuenta no puede referirse a sí misma.")

    cursor = conexion().cursor()

    try:
        cursor.execute(
            "SELECT id FROM cuentas WHERE id = %s AND referido_por IS NULL FOR UPDATE",
            (id_referidor,),
        )
        if not cursor.fetchone():
            return False

        cursor.execute(
            """
            SELECT COUNT(*)
            FROM movimientos_credito
            WHERE cuenta_id = %s AND tipo = 'bonificacion_referido'
            """,
            (id_referidor,),
        )
        if cursor.fetchone()[0] >= MAX_REFERIDOS_RECOMPENSADOS:
            return False

        cursor.execute(
            """
            INSERT IGNORE INTO movimientos_credito
                (cuenta_id, tipo, monto, cuenta_referencia_id,
                 clave_unica, descripcion)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                id_referidor,
                "bonificacion_referido",
                CREDITO_REFERIDO,
                id_referido,
                f"referido-aprobado:{id_referido}",
                "Crédito por aprobación de usuario referido",
            ),
        )

        nuevo_movimiento = cursor.rowcount == 1

        if nuevo_movimiento:
            cursor.execute(
                """
                UPDATE cuentas
                SET saldo = saldo + %s
                WHERE id = %s
                """,
                (CREDITO_REFERIDO, id_referidor),
            )

            if cursor.rowcount != 1:
                raise RuntimeError("No fue posible actualizar el saldo del referidor.")

        return nuevo_movimiento

    finally:
        cursor.close()
