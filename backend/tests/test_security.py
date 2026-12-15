"""Pruebas de controles locales de configuracion y capa HTTP."""
import hashlib
import json
import os
import unittest
from unittest.mock import MagicMock, patch

from app import create_app
from app import rutas_auth, rutas_internas, rutas_marketplace, seguridad
from app.config import cargar_configuracion, parametros_db_seed
from app.rutas_auth import hash_password, password_valida
from app.rutas_marketplace import SaldoInsuficiente
from werkzeug.security import generate_password_hash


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

    def test_rechaza_passwords_de_bootstrap_no_generados(self):
        values = dict(self.env, MYSQL_ROOT_PASSWORD="change_me_run_scripts_generar_secretos_py")
        with patch.dict(os.environ, values, clear=False):
            with self.assertRaises(RuntimeError):
                parametros_db_seed()

    def test_rechaza_password_de_app_no_generado(self):
        values = dict(self.env, DB_PASSWORD="change_me_run_scripts_generar_secretos_py")
        with patch.dict(os.environ, values, clear=False):
            with self.assertRaises(RuntimeError):
                cargar_configuracion()

    def test_cookie_secure_por_defecto_es_compatible_con_http_local(self):
        with patch.dict(os.environ, self.env, clear=True):
            self.assertFalse(cargar_configuracion()["SESSION_COOKIE_SECURE"])
        with patch.dict(os.environ, dict(self.env, SESSION_COOKIE_SECURE="1"), clear=True):
            self.assertTrue(cargar_configuracion()["SESSION_COOKIE_SECURE"])

    def test_hash_md5_heredado_no_autentica(self):
        self.assertFalse(password_valida("5f4dcc3b5aa765d61d8327deb882cf99", "password"))

    def test_hashes_modernos_validan_y_md5_se_rechaza(self):
        scrypt_hash = hash_password("una-frase-de-prueba")
        pbkdf2_hash = generate_password_hash("una-frase-de-prueba", method="pbkdf2:sha256")
        self.assertTrue(password_valida(scrypt_hash, "una-frase-de-prueba"))
        self.assertTrue(password_valida(pbkdf2_hash, "una-frase-de-prueba"))
        self.assertFalse(password_valida(pbkdf2_hash, "incorrecta"))

    def test_ingreso_no_acepta_formulario_cruzado(self):
        with patch.dict(os.environ, self.env, clear=False):
            app = create_app()
        response = app.test_client().post(
            "/api/auth/ingresar",
            data={"email": "persona@example.test", "password": "no-importa"},
            headers={"Origin": "https://sitio-malicioso.invalid"},
        )
        self.assertEqual(response.status_code, 403)

    def test_ingreso_json_same_origin_llega_a_validar_credenciales(self):
        with patch.dict(os.environ, self.env, clear=False):
            app = create_app()
        with patch.object(rutas_auth, "consultar", return_value=None):
            with patch.object(rutas_auth, "conexion", return_value=MagicMock()):
                response = app.test_client().post(
                    "/api/auth/ingresar",
                    json={"email": "persona@example.test", "password": "no-importa"},
                    headers={"Origin": "http://localhost"},
                )
        self.assertEqual(response.status_code, 401)

    def test_sesion_cerrada_no_se_revalida_con_cookie_antigua(self):
        with patch.dict(os.environ, self.env, clear=False):
            app = create_app()
        client = app.test_client()
        sid = "sesion-revocable-de-prueba"
        with client.session_transaction() as session:
            session["id_cuenta"] = 7
            session["sid"] = sid
            session["csrf_token"] = "token-csrf"
        cuenta = {
            "id": 7,
            "nombre": "Prueba",
            "email": "persona@example.test",
            "rol": "empresa",
            "estado": "activo",
            "hash_sesion": hashlib.sha256(sid.encode("utf-8")).hexdigest(),
        }
        with patch.object(seguridad, "consultar", return_value=cuenta):
            response = client.get("/api/auth/yo")
        self.assertEqual(response.status_code, 200)
        with patch.object(seguridad, "consultar", return_value=None):
            response = client.get("/api/auth/yo")
        self.assertEqual(response.status_code, 401)

    def test_cookie_http_only_y_cors_explicito(self):
        values = dict(self.env, SESSION_COOKIE_SECURE="1")
        with patch.dict(os.environ, values, clear=False):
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
        self.assertIn("cuenta.saldo>=p.umbral_saldo", sql)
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

    def test_saldo_insuficiente_responde_http_402(self):
        with patch.dict(os.environ, self.env, clear=False):
            app = create_app()

        @app.get("/__security_test_balance")
        def saldo_insuficiente():
            raise SaldoInsuficiente()

        response = app.test_client().get("/__security_test_balance")
        self.assertEqual(response.status_code, 402)
        self.assertEqual(response.json, {"error": "Saldo insuficiente."})

    def test_reintento_idempotente_devuelve_resultado_sin_redebitar(self):
        with patch.dict(os.environ, self.env, clear=False):
            app = create_app()
        clave = "test-idempotencia-1"
        huella_solicitud = hashlib.sha256(
            json.dumps(
                {"agente_id": 3, "prompt": "respuesta de prueba"},
                ensure_ascii=False,
                sort_keys=True,
            ).encode("utf-8")
        ).hexdigest()
        resultado_guardado = {
            "id": 19,
            "agente": "Eco",
            "costo": "0.10",
            "resultado": "Listo",
        }
        with app.app_context():
            with patch.object(
                rutas_marketplace,
                "consultar",
                side_effect=[
                    {"id": 3, "nombre": "Eco", "precio": "0.10", "modelo": "simulado/eco-1"},
                    {"saldo": "2.00"},
                    {
                        "hash_solicitud": huella_solicitud,
                        "estado": "completada",
                        "respuesta": json.dumps(resultado_guardado),
                    },
                ],
            ):
                with patch.object(rutas_marketplace, "conexion", return_value=MagicMock()) as conexion:
                    resultado = rutas_marketplace._invocar(
                        7, 3, "respuesta de prueba", clave
                    )
        self.assertEqual(resultado, resultado_guardado)
        conexion.return_value.rollback.assert_called_once()


if __name__ == "__main__":
    unittest.main()
