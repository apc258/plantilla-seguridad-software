"""Registro, inicio y cierre de sesión."""
import hashlib
import hmac

from werkzeug.security import check_password_hash, generate_password_hash

from flask import Blueprint, abort, current_app, jsonify, request, session

from . import correo
from .db import confirmar, consultar, ejecutar
from .seguridad import login_requerido, usuario_actual

bp = Blueprint("auth", __name__, url_prefix="/api/auth")


def hash_password(password: str) -> str:
    """Scrypt para registros nuevos; las cuentas antiguas se migran al ingresar."""
    return generate_password_hash(password, method="scrypt")


def password_valida(hash_guardado: str, password: str) -> bool:
    if hash_guardado.startswith(("scrypt:", "pbkdf2:")):
        return check_password_hash(hash_guardado, password)
    # Compatibilidad SOLO con los registros MD5 ya existentes en la plantilla.
    return hmac.compare_digest(hash_guardado, hashlib.md5(password.encode()).hexdigest())


def _datos() -> dict:
    return request.get_json(silent=True) or request.form.to_dict()


@bp.post("/registro")
def registro():
    datos = _datos()
    nombre = str(datos.get("nombre", "")).strip()
    email = str(datos.get("email", "")).strip().lower()
    password = str(datos.get("password", ""))
    rol = str(datos.get("rol", "")).strip()

    if not nombre or not email or "@" not in email:
        abort(400, description="Nombre y correo son obligatorios.")
    if len(password) < 6:
        abort(400, description="La contraseña debe tener al menos 6 caracteres.")

    if consultar("SELECT id FROM cuentas WHERE email = %s", (email,), uno=True):
        return jsonify(error="El correo ya está registrado."), 409

    roles = current_app.config["CASO"]["roles"]
    if rol not in roles or not roles[rol].get("registro_publico", False):
        return jsonify(error="Tipo de cuenta no permitido."), 400
    estado = "pendiente" if roles[rol].get("requiere_aprobacion") else "activo"
    ejecutar(
        "INSERT INTO cuentas (nombre, email, password_hash, rol, estado) VALUES (%s, %s, %s, %s, %s)",
        (nombre, email, hash_password(password), rol, estado),
    )
    confirmar()

    texto = (
        "Su cuenta fue creada y quedó pendiente de aprobación."
        if estado == "pendiente"
        else "Su cuenta fue creada y ya puede iniciar sesión."
    )
    correo.enviar(email, "Registro recibido", f"Hola {nombre}. {texto}")
    return jsonify(mensaje=texto), 201


@bp.post("/ingresar")
def ingresar():
    datos = _datos()
    email = str(datos.get("email", "")).strip().lower()
    password = str(datos.get("password", ""))

    cuenta = consultar(
        "SELECT id, nombre, email, password_hash, rol, estado FROM cuentas WHERE email = %s",
        (email,), uno=True,
    )
    if not cuenta or not password_valida(cuenta["password_hash"], password):
        return jsonify(error="Correo o contraseña incorrectos."), 401
    if cuenta["estado"] != "activo":
        return jsonify(error=f"La cuenta está en estado '{cuenta['estado']}'."), 403

    # Migra hashes heredados de MD5 al iniciar sesión con éxito.
    if not cuenta["password_hash"].startswith(("scrypt:", "pbkdf2:")):
        ejecutar("UPDATE cuentas SET password_hash = %s WHERE id = %s", (hash_password(password), cuenta["id"]))
        confirmar()
    session.permanent = True
    session["id_cuenta"] = cuenta["id"]
    session["nombre"] = cuenta["nombre"]
    session["email"] = cuenta["email"]
    session["rol"] = cuenta["rol"]
    return jsonify(usuario={clave: cuenta[clave] for clave in ("id", "nombre", "email", "rol", "estado")})


@bp.route("/salir", methods=["GET", "POST"])
def salir():
    session.clear()
    return jsonify(mensaje="Sesión cerrada.")


@bp.get("/yo")
@login_requerido
def yo():
    return jsonify(usuario=usuario_actual())
