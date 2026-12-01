"""Pruebas de controles locales de configuracion y capa HTTP."""
import os
import unittest
from unittest.mock import patch

from app import create_app
from app import rutas_internas
from app.config import cargar_configuracion


class TestSecurityControls(unittest.TestCase):
    def setUp(self):
        self.env = {
            "CASO": "marketplace",
            "SECRET_KEY": "K" * 64,
            "WORKER_TOKEN": "W" * 64,
            "DB_USER": "marketplace_app",
            "DB_PASSWORD": "D" * 64,
        }

    def test_rechaza_secretos_de_ejemplo(self):
        values = dict(self.env, SECRET_KEY="plantilla-secreta")
        with patch.dict(os.environ, values, clear=False):
            with self.assertRaises(RuntimeError):
                cargar_configuracion()

    def test_cookie_http_only_y_cors_explicito(self):
        with patch.dict(os.environ, self.env, clear=False):
            config = cargar_configuracion()
        self.assertTrue(config["SESSION_COOKIE_HTTPONLY"])
        self.assertTrue(config["SESSION_COOKIE_SECURE"])
        self.assertEqual(config["SESSION_COOKIE_SAMESITE"], "Lax")
        self.assertIn("http://localhost:5173", config["CORS_ALLOWED_ORIGINS"])

    def test_lista_de_modelos_permitidos(self):
        values = dict(self.env, AGENT_ALLOWED_MODELS=" modelo-seguro , otro-modelo ")
        with patch.dict(os.environ, values, clear=False):
            config = cargar_configuracion()
        self.assertEqual(config["AGENT_ALLOWED_MODELS"], ("modelo-seguro", "otro-modelo"))

    def test_api_externa_exige_https_fuera_del_simulador_local(self):
        values = dict(self.env, EXTERNAL_API_BASE_URL="http://api.example.invalid/v1")
        with patch.dict(os.environ, values, clear=False):
            with self.assertRaises(RuntimeError):
                cargar_configuracion()

    def test_sesion_exige_csrf_en_operaciones_mutables(self):
        with patch.dict(os.environ, self.env, clear=False):
            app = create_app()
        client = app.test_client()
        with client.session_transaction() as session:
            session["id_cuenta"] = 7
            session["rol"] = "empresa"
            session["csrf_token"] = "token-de-prueba"
        response = client.post("/api/transferencias", json={})
        self.assertEqual(response.status_code, 403)
        self.assertIn(b"CSRF", response.data)

    def test_despacho_saldo_solo_considera_umbral_alcanzado(self):
        with patch.dict(os.environ, self.env, clear=False):
            app = create_app()
        with patch.object(rutas_internas, "consultar", return_value=[]) as consulta:
            response = app.test_client().post(
                "/api/internal/despachar",
                headers={"X-Internal-Token": self.env["WORKER_TOKEN"]},
            )
        self.assertEqual(response.status_code, 200)
        sql = consulta.call_args.args[0]
        self.assertIn("c.saldo>=programaciones.umbral_saldo", sql)
        self.assertNotIn("OR (tipo='saldo' AND proxima_ejecucion IS NULL)", sql)

    def test_cors_rechaza_origen_no_autorizado(self):
        with patch.dict(os.environ, self.env, clear=False):
            app = create_app()
        response = app.test_client().get("/ruta-inexistente", headers={"Origin": "https://untrusted.invalid"})
        self.assertNotIn("Access-Control-Allow-Origin", response.headers)

    def test_error_500_no_devuelve_traza(self):
        with patch.dict(os.environ, self.env, clear=False):
            app = create_app()

        @app.get("/__security_test_error")
        def falla_controlada():
            raise RuntimeError("detalle interno que no debe salir")

        response = app.test_client().get("/__security_test_error")
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json, {"error": "Error interno."})
        self.assertNotIn(b"Traceback", response.data)
        self.assertNotIn(b"detalle interno", response.data)


if __name__ == "__main__":
    unittest.main()
