"""Fábrica de la aplicación Flask."""
import logging
import hmac

from flask import Flask, jsonify, request, session
from werkzeug.exceptions import HTTPException

from . import db, rutas_admin, rutas_auth, rutas_generales, rutas_internas, rutas_marketplace
from .config import cargar_configuracion


def create_app() -> Flask:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    app = Flask(__name__)
    app.config.update(cargar_configuracion())

    app.register_blueprint(rutas_generales.bp)
    app.register_blueprint(rutas_auth.bp)
    app.register_blueprint(rutas_admin.bp)
    app.register_blueprint(rutas_internas.bp)
    app.register_blueprint(rutas_marketplace.bp)
    app.teardown_appcontext(db.cerrar)

    @app.after_request
    def cors(respuesta):
        if request.path.startswith("/api/"):
            respuesta.headers["Cache-Control"] = "no-store"
        origen = request.headers.get("Origin")
        origen_limpio = origen.rstrip("/") if origen else None
        if origen:
            respuesta.headers.add("Vary", "Origin")
        if origen_limpio in app.config["CORS_ALLOWED_ORIGINS"]:
            respuesta.headers["Access-Control-Allow-Origin"] = origen_limpio
            respuesta.headers["Access-Control-Allow-Credentials"] = "true"
            respuesta.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization, X-Internal-Token, X-CSRF-Token, Idempotency-Key"
            respuesta.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
        return respuesta

    @app.before_request
    def csrf():
        if request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
            return None
        if request.endpoint in {"auth.registro", "marketplace.ejecutar_agente"}:
            return None
        if request.endpoint and request.endpoint.startswith("interno."):
            return None
        if request.endpoint == "auth.ingresar":
            origen = request.headers.get("Origin", "").rstrip("/")
            origenes = app.config["CORS_ALLOWED_ORIGINS"]
            origen_actual = request.host_url.rstrip("/")
            if (
                not request.is_json
                or request.headers.get("Sec-Fetch-Site") == "cross-site"
                or (origen and origen not in origenes and origen != origen_actual)
            ):
                return jsonify(error="Solicitud de inicio de sesión no permitida."), 403
        esperado = session.get("csrf_token")
        recibido = request.headers.get("X-CSRF-Token", "")
        if "id_cuenta" in session and (
            not esperado
            or not hmac.compare_digest(esperado.encode("utf-8"), recibido.encode("utf-8"))
        ):
            return jsonify(error="Token CSRF inválido o ausente."), 403
        return None

    @app.errorhandler(HTTPException)
    def error_http(error):
        return jsonify(error=error.description or error.name), error.code

    @app.errorhandler(Exception)
    def error_inesperado(error):
        app.logger.exception("Error no controlado")
        return jsonify(error="Error interno."), 500

    return app
