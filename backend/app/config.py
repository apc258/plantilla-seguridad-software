"""Carga de configuración desde variables de entorno."""
import json
import os
import re
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

RAIZ_CASOS = Path(__file__).resolve().parents[2] / "casos"


def cargar_caso() -> dict:
    """Lee casos/<caso>/caso.json: roles, cuentas de prueba y API externa."""
    caso = os.environ.get("CASO", "healthsync").lower()
    with open(RAIZ_CASOS / caso / "caso.json", encoding="utf-8") as archivo:
        datos = json.load(archivo)
    datos["clave"] = caso
    return datos


def parametros_db() -> dict:
    return {
        "host": os.environ.get("DB_HOST", "db"),
        "port": int(os.environ.get("DB_PORT", "3306")),
        "user": os.environ.get("DB_USER", "marketplace_app"),
        "password": os.environ.get("DB_PASSWORD", ""),
        "database": os.environ.get("MYSQL_DATABASE", "app"),
        "connection_timeout": 5,
    }


def parametros_db_seed() -> dict:
    """Credenciales de bootstrap, reservadas al proceso seed."""
    parametros = parametros_db()
    parametros["user"] = "root"
    parametros["password"] = os.environ.get("MYSQL_ROOT_PASSWORD", "")
    if len(parametros["password"]) < 32 or re.search(
        r"(change.?me|replace|example|plantilla|password)", parametros["password"], re.I
    ):
        raise RuntimeError("MYSQL_ROOT_PASSWORD debe ser un secreto aleatorio de al menos 32 caracteres.")
    return parametros


def cargar_configuracion() -> dict:
    caso = cargar_caso()
    url_externa = os.environ.get("EXTERNAL_API_BASE_URL", "").strip() or caso["api_externa"]["url_simulador"]
    destino_externo = urlsplit(url_externa)
    es_simulador_local = url_externa.rstrip("/") == caso["api_externa"]["url_simulador"].rstrip("/")
    if (
        not destino_externo.hostname
        or destino_externo.username
        or destino_externo.password
        or (destino_externo.scheme != "https" and not es_simulador_local)
    ):
        raise RuntimeError(
            "EXTERNAL_API_BASE_URL debe usar HTTPS; solo se permite HTTP para el simulador local configurado."
        )
    secret_key = os.environ.get("SECRET_KEY", "")
    worker_token = os.environ.get("WORKER_TOKEN", "")
    for nombre, valor in (("SECRET_KEY", secret_key), ("WORKER_TOKEN", worker_token)):
        if len(valor) < 32 or re.search(r"(change.?me|replace|example|plantilla|worker-token|secret|password)", valor, re.I):
            raise RuntimeError(f"{nombre} debe ser un secreto aleatorio de al menos 32 caracteres.")
    origins = tuple(
        origen.strip().rstrip("/")
        for origen in os.environ.get(
            "CORS_ALLOWED_ORIGINS",
                "http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:8088,http://localhost:8088",
        ).split(",")
        if origen.strip()
    )
    db_user = os.environ.get("DB_USER", "marketplace_app")
    db_password = os.environ.get("DB_PASSWORD", "")
    if (
        db_user.lower() in {"root", "admin", "mysql"}
        or len(db_password) < 32
        or re.search(r"(change.?me|replace|example|plantilla|password)", db_password, re.I)
    ):
        raise RuntimeError("Configure DB_USER no privilegiado y DB_PASSWORD aleatorio de al menos 32 caracteres.")
    modelos_permitidos = tuple(
        modelo.strip()
        for modelo in os.environ.get(
            "AGENT_ALLOWED_MODELS",
            "simulado/eco-1,simulado/resumen-1,simulado/lento-1",
        ).split(",")
        if modelo.strip()
    )
    if not modelos_permitidos or any(
        len(modelo) > 200 or any(caracter.isspace() for caracter in modelo)
        for modelo in modelos_permitidos
    ):
        raise RuntimeError("AGENT_ALLOWED_MODELS debe ser una lista válida de modelos permitidos.")
    return {
        "SECRET_KEY": secret_key,
        "SESSION_COOKIE_NAME": "sesion",
        # El frontend revisa la cookie para saber si hay una sesión abierta.
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SECURE": os.environ.get("SESSION_COOKIE_SECURE", "0").lower() in ("1", "true", "yes"),
        "SESSION_COOKIE_SAMESITE": "Lax",
        "PERMANENT_SESSION_LIFETIME": timedelta(hours=12),
        "MAX_CONTENT_LENGTH": 128 * 1024,
        "CORS_ALLOWED_ORIGINS": origins,
        "CASO": caso,
        "DB": parametros_db(),
        "WORKER_TOKEN": worker_token,
        "SMTP_HOST": os.environ.get("SMTP_HOST", "mailpit"),
        "SMTP_PORT": int(os.environ.get("SMTP_PORT", "1025")),
        "MAIL_FROM": os.environ.get("MAIL_FROM", f"no-responder@{caso['clave']}.test"),
        "EXTERNAL_API_BASE_URL": url_externa.rstrip("/"),
        "EXTERNAL_API_KEY": os.environ.get("EXTERNAL_API_KEY", ""),
        "AGENT_ALLOWED_MODELS": modelos_permitidos,
    }
