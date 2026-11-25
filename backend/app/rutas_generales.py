"""Rutas de soporte y ejemplos: salud, configuración, directorio, perfil y API externa."""
from flask import Blueprint, abort, current_app, jsonify, request, session

from . import api_externa
from .db import confirmar, consultar, ejecutar
from .seguridad import login_requerido

bp = Blueprint("general", __name__, url_prefix="/api")


@bp.get("/salud")
def salud():
    consultar("SELECT 1 AS ok", uno=True)
    return jsonify(estado="ok")


@bp.get("/config")
def config_publica():
    caso = current_app.config["CASO"]
    return jsonify(
        caso=caso["clave"],
        nombre=caso["nombre"],
        roles=caso["roles"],
        api_externa=current_app.config["EXTERNAL_API_BASE_URL"],
    )


# ----------------------------------------------------------------- Directorio
@bp.get("/directorio")
def directorio():
    """Busca cuentas activas por nombre. Ejemplo para el directorio o catálogo del caso."""
    termino = request.args.get("q", "")
    resultados = consultar(
        "SELECT id, nombre, rol FROM cuentas "
        "WHERE estado = 'activo' AND nombre LIKE %s ORDER BY nombre",
        (f"%{termino}%",),
    )
    return jsonify(resultados=resultados)


# --------------------------------------------------------------------- Perfil
@bp.get("/cuentas/<int:id_cuenta>")
@login_requerido
def ver_cuenta(id_cuenta):
    if id_cuenta != session.get("id_cuenta"):
        abort(403)
    cuenta = consultar(
        "SELECT id, nombre, email, rol, estado FROM cuentas WHERE id = %s", (id_cuenta,), uno=True
    )
    if not cuenta:
        abort(404)
    return jsonify(cuenta=cuenta)


@bp.put("/cuentas/<int:id_cuenta>")
@login_requerido
def actualizar_cuenta(id_cuenta):
    # Un perfil solo puede cambiar su propio nombre; nunca rol, estado o saldo.
    if id_cuenta != session.get("id_cuenta"):
        abort(403)
    datos = request.get_json(silent=True) or {}
    if set(datos) != {"nombre"}:
        abort(400, description="Solo se permite modificar el nombre del perfil.")
    nombre = datos["nombre"]
    if not isinstance(nombre, str) or not nombre.strip() or len(nombre.strip()) > 120:
        abort(400, description="Nombre inválido.")
    ejecutar("UPDATE cuentas SET nombre = %s WHERE id = %s", (nombre.strip(), id_cuenta))
    confirmar()
    session["nombre"] = nombre.strip()
    return jsonify(cuenta=consultar(
        "SELECT id, nombre, email, rol, estado FROM cuentas WHERE id = %s", (id_cuenta,), uno=True
    ))


# ---------------------------------------------------------------- API externa
@bp.get("/ejemplo/api-externa")
@login_requerido
def ejemplo_api_externa():
    """Consulta la API externa del caso. Opcionalmente recibe la URL a consultar."""
    caso = current_app.config["CASO"]["clave"]
    direccion = request.args.get("url")
    try:
        if direccion:
            respuesta = api_externa.get(direccion)
            return jsonify(estado=respuesta.status_code, contenido=respuesta.text)
        if caso == "healthsync":
            respuesta = api_externa.get(
                api_externa.url("dataPoints"),
                params={"schema": "heart-rate", "usuario": session["id_cuenta"], "dias": 1},
            )
            return jsonify(fuente="Open mHealth (simulada)", muestras=respuesta.json()[:5])
        respuesta = api_externa.post(
            api_externa.url("chat/completions"),
            {"model": "simulado/eco-1", "messages": [{"role": "user", "content": "Hola desde la plantilla"}]},
        )
        return jsonify(fuente="OpenRouter (simulada)", respuesta=respuesta.json()["choices"][0]["message"]["content"])
    except api_externa.ErrorApiExterna as error:
        return jsonify(error=f"La API externa no respondió: {error}"), 502
