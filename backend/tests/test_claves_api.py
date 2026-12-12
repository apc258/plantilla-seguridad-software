"""Pruebas unitarias de claves API (no requieren MySQL)."""
import unittest

# Carga el modulo criptografico sin requerir MySQL ni Flask instalados en el host.
import importlib.util
from pathlib import Path

ruta = Path(__file__).resolve().parents[1] / "app" / "claves_api.py"
especificacion = importlib.util.spec_from_file_location("claves_api_unit", ruta)
modulo = importlib.util.module_from_spec(especificacion)
especificacion.loader.exec_module(modulo)
huella, nueva_clave = modulo.huella, modulo.nueva_clave


class TestClavesApi(unittest.TestCase):
    def test_claves_aleatorias_diferentes(self):
        primera, hash_primera = nueva_clave()
        segunda, hash_segunda = nueva_clave()
        self.assertTrue(primera.startswith("mkt_"))
        self.assertNotEqual(primera, segunda)
        self.assertNotEqual(hash_primera, hash_segunda)

    def test_hash_no_guarda_clave_plana(self):
        clave, clave_hash = nueva_clave()
        self.assertEqual(huella(clave), clave_hash)
        self.assertEqual(len(clave_hash), 64)
        self.assertNotIn(clave, clave_hash)


if __name__ == "__main__":
    unittest.main()
