"""Pruebas unitarias del sistema de referidos."""

import unittest
from unittest.mock import MagicMock, patch

from app import referidos


class TestReferidos(unittest.TestCase):

    def test_generar_codigo_unico(self):
        """Si un código existe, debe generar otro."""

        with patch.object(
            referidos,
            "generar_codigo",
            wraps=referidos.generar_codigo,
        ):
            with patch.object(
                referidos.secrets,
                "token_hex",
                side_effect=["a" * 16, "b" * 16],
            ):
                with patch.object(
                    referidos,
                    "consultar",
                    side_effect=[{"id": 1}, None],
                ):
                    codigo = referidos.generar_codigo()

        self.assertEqual(codigo, "REF" + "B" * 16)
        self.assertEqual(len(codigo), 19)

    def test_buscar_referidor_inexistente_o_inactivo(self):
        """No debe aceptar códigos sin un propietario activo."""

        with patch.object(
            referidos,
            "consultar",
            return_value=None,
        ) as consulta:

            resultado = referidos.buscar_referidor("REFINVALIDO")

        self.assertIsNone(resultado)

        sql = consulta.call_args.args[0]
        self.assertIn("estado = 'activo'", sql)
        self.assertIn("referido_por IS NULL", sql)

    def test_asegurar_codigo_cuenta_inexistente(self):
        """Debe rechazar identificadores que no existen."""

        with patch.object(
            referidos,
            "consultar",
            return_value=None,
        ):
            with self.assertRaises(ValueError):
                referidos.asegurar_codigo(999999)

    def test_acreditar_cinco_usd(self):
        """Debe crear el movimiento y actualizar el saldo."""

        cursor = MagicMock()
        cursor.rowcount = 1
        cursor.fetchone.side_effect = [(6,), (0,)]

        conexion = MagicMock()
        conexion.return_value.cursor.return_value = cursor

        with patch.object(referidos, "conexion", conexion):
            resultado = referidos.acreditar_referido(6, 9)

        self.assertTrue(resultado)
        self.assertEqual(cursor.execute.call_count, 4)

        parametros_insert = cursor.execute.call_args_list[2].args[1]

        self.assertEqual(parametros_insert[0], 6)
        self.assertEqual(parametros_insert[1], "bonificacion_referido")
        self.assertEqual(parametros_insert[2], 5.00)
        self.assertEqual(parametros_insert[3], 9)
        self.assertEqual(parametros_insert[4], "referido-aprobado:9")

        parametros_update = cursor.execute.call_args_list[3].args[1]

        self.assertEqual(parametros_update, (5.00, 6))
        cursor.close.assert_called_once()

    def test_limitar_recompensas_por_referidor(self):
        cursor = MagicMock()
        cursor.fetchone.side_effect = [(6,), (referidos.MAX_REFERIDOS_RECOMPENSADOS,)]

        conexion = MagicMock()
        conexion.return_value.cursor.return_value = cursor

        with patch.object(referidos, "conexion", conexion):
            resultado = referidos.acreditar_referido(6, 9)

        self.assertFalse(resultado)
        self.assertEqual(cursor.execute.call_count, 2)
        cursor.close.assert_called_once()

    def test_no_permitir_cadenas_de_referidos(self):
        cursor = MagicMock()
        cursor.fetchone.return_value = None

        conexion = MagicMock()
        conexion.return_value.cursor.return_value = cursor

        with patch.object(referidos, "conexion", conexion):
            resultado = referidos.acreditar_referido(6, 9)

        self.assertFalse(resultado)
        cursor.execute.assert_called_once()
        cursor.close.assert_called_once()

    def test_no_acreditar_dos_veces(self):
        """Si el movimiento ya existe, no debe actualizar el saldo."""

        cursor = MagicMock()
        cursor.rowcount = 0
        cursor.fetchone.side_effect = [(6,), (0,)]

        conexion = MagicMock()
        conexion.return_value.cursor.return_value = cursor

        with patch.object(referidos, "conexion", conexion):
            resultado = referidos.acreditar_referido(6, 9)

        self.assertFalse(resultado)
        self.assertEqual(cursor.execute.call_count, 3)
        cursor.close.assert_called_once()

    def test_rechazar_autorreferido(self):
        """Una cuenta no puede invitarse a sí misma."""

        with patch.object(referidos, "conexion") as conexion:
            with self.assertRaises(ValueError):
                referidos.acreditar_referido(6, 6)

            conexion.assert_not_called()


if __name__ == "__main__":
    unittest.main()
