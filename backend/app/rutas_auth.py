"""Registro, inicio y cierre de sesión."""
import hashlib
import re
import secrets

from werkzeug.security import check_password_hash, generate_password_hash

from flask import Blueprint, abort, current_app, jsonify, request, session

from . import claves_api, correo, referidos
from .db import confirmar, consultar, ejecutar, conexion
from .seguridad import login_requerido, usuario_actual



bp = Blueprint("auth",__name__, url_prefix="/api/auth")


def hash_password(password: str) -> str:
    """Scrypt para registros nuevos; las cuentas antiguas se migran al ingresar."""
    return generate_password_hash(password, method="scrypt")


def password_valida(hash_guardado: str, password: str) -> bool:
    if hash_guardado.startswith(("scrypt:", "pbkdf2:")):
        return check_password_hash(hash_guardado, password)
    return False


def _datos() -> dict:
    return request.get_json(silent=True) or request.form.to_dict()


@bp.post("/registro")
def registro():
    if not request.is_json:
        abort(415, description="Use una solicitud JSON.")
    datos = _datos()

    nombre = str(datos.get("nombre", "")).strip()
    email = str(datos.get("email", "")).strip().lower()
    password = str(datos.get("password", ""))
    rol = str(datos.get("rol", "")).strip()
    codigo = str(datos.get("codigo_referido", "")).strip().upper()

    if not 2 <= len(nombre) <= 120 or not re.fullmatch(r"[^\s@]{1,64}@[^\s@.]+(?:\.[^\s@.]+)+", email) or len(email) > 254:
        abort(400, description="Nombre o correo invalido.")

    if not 12 <= len(password) <= 256:
        abort(400, description="La contrasena debe tener entre 12 y 256 caracteres.")

    if consultar(
        "SELECT id FROM cuentas WHERE email = %s",
        (email,),
        uno=True,
    ):
        return jsonify(error="El correo ya está registrado."), 409

    roles = current_app.config["CASO"]["roles"]

    if rol not in roles or not roles[rol].get("registro_publico", False):
        return jsonify(error="Tipo de cuenta no permitido."), 400

    # Validar el codigo de referido, si fue proporcionado.
    referidor = None

    if codigo:
        referidor = referidos.buscar_referidor(codigo)

        if not referidor:
            return jsonify(
                error="El código de referido no existe o la cuenta no está activa."
            ), 400

    estado = (
        "pendiente"
        if roles[rol].get("requiere_aprobacion")
        else "activo"
    )

    try:
        # Crear cuenta y guardar quien la refirio.
        id_cuenta = ejecutar(
            """
            INSERT INTO cuentas
                (nombre, email, password_hash, rol, estado, referido_por)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                nombre,
                email,
                hash_password(password),
                rol,
                estado,
                referidor["id"] if referidor else None,
            ),
        )

        # Generar el codigo personal de la nueva cuenta.
        referidos.asegurar_codigo(id_cuenta)

        # Confirmar el registro y el codigo en una transaccion.
        confirmar()

    except Exception:
        conexion().rollback()
        raise

    texto = (
        "Su cuenta fue creada y quedó pendiente de aprobación."
        if estado == "pendiente"
        else "Su cuenta fue creada y ya puede iniciar sesión."
    )

    correo.enviar(
        email,
        "Registro recibido",
        f"Hola {nombre}. {texto}",
    )

    return jsonify(mensaje=texto), 201


@bp.post("/ingresar")
def ingresar():
    if not request.is_json:
        abort(415, description="Use una solicitud JSON.")
    datos = _datos()
    email = str(datos.get("email", "")).strip().lower()
    password = str(datos.get("password", ""))
    if len(email) > 254 or len(password) > 256:
        return jsonify(error="Correo o contrasena incorrectos."), 401

    cuenta = consultar(
        "SELECT id, nombre, email, password_hash, rol, estado FROM cuentas WHERE email = %s FOR UPDATE",
        (email,), uno=True,
    )
    if not cuenta:
        conexion().rollback()
        return jsonify(error="Correo o contraseña incorrectos."), 401

    intento = consultar(
        "SELECT bloqueado_hasta > NOW() AS bloqueada FROM intentos_ingreso WHERE cuenta_id=%s FOR UPDATE",
        (cuenta["id"],),
        uno=True,
    )
    if intento and intento["bloqueada"]:
        conexion().rollback()
        return jsonify(error="Correo o contraseña incorrectos."), 401

    if not password_valida(cuenta["password_hash"], password):
        ejecutar(
            """
            INSERT INTO intentos_ingreso(cuenta_id,intentos,ventana_inicio)
            VALUES(%s,1,NOW())
            ON DUPLICATE KEY UPDATE
                intentos=IF(ventana_inicio < DATE_SUB(NOW(), INTERVAL 15 MINUTE),1,intentos+1),
                ventana_inicio=IF(ventana_inicio < DATE_SUB(NOW(), INTERVAL 15 MINUTE),NOW(),ventana_inicio),
                bloqueado_hasta=NULL
            """,
            (cuenta["id"],),
        )
        ejecutar(
            """
            UPDATE intentos_ingreso
            SET bloqueado_hasta=IF(intentos>=5,DATE_ADD(NOW(),INTERVAL 15 MINUTE),NULL)
            WHERE cuenta_id=%s
            """,
            (cuenta["id"],),
        )
        confirmar()
        return jsonify(error="Correo o contraseña incorrectos."), 401

    if cuenta["estado"] != "activo":
        conexion().rollback()
        return jsonify(error=f"La cuenta está en estado '{cuenta['estado']}'."), 403

    if cuenta["password_hash"].startswith("pbkdf2:"):
        ejecutar("UPDATE cuentas SET password_hash = %s WHERE id = %s", (hash_password(password), cuenta["id"]))
    ejecutar("DELETE FROM intentos_ingreso WHERE cuenta_id=%s", (cuenta["id"],))
    sid = secrets.token_urlsafe(32)
    ejecutar(
        """
        INSERT INTO sesiones_app(cuenta_id,hash_sesion,expira_en)
        VALUES(%s,%s,DATE_ADD(NOW(),INTERVAL 12 HOUR))
        ON DUPLICATE KEY UPDATE hash_sesion=VALUES(hash_sesion),
            expira_en=VALUES(expira_en)
        """,
        (cuenta["id"], hashlib.sha256(sid.encode("utf-8")).hexdigest()),
    )
    confirmar()
    session.clear()
    session.permanent = True
    csrf_token = secrets.token_urlsafe(32)
    session["sid"] = sid
    session["csrf_token"] = csrf_token
    session["id_cuenta"] = cuenta["id"]
    session["nombre"] = cuenta["nombre"]
    session["email"] = cuenta["email"]
    session["rol"] = cuenta["rol"]
    usuario = {clave: cuenta[clave] for clave in ("id", "nombre", "email", "rol", "estado")}
    usuario["csrf_token"] = csrf_token
    return jsonify(usuario=usuario)


@bp.post("/salir")
def salir():
    sid = session.get("sid")
    cuenta_id = session.get("id_cuenta")
    if sid and cuenta_id:
        ejecutar(
            "DELETE FROM sesiones_app WHERE cuenta_id=%s AND hash_sesion=%s",
            (cuenta_id, hashlib.sha256(sid.encode("utf-8")).hexdigest()),
        )
        confirmar()
    session.clear()
    return jsonify(mensaje="Sesión cerrada.")


@bp.get("/yo")
@login_requerido
def yo():
    return jsonify(usuario=usuario_actual(), csrf_token=session.get("csrf_token"))


@bp.post("/api-key")
@login_requerido
def regenerar_api_key():
    """Genera o reemplaza la clave de un usuario activo (solo lab / Mailpit)."""
    cuenta = consultar(
        "SELECT id, nombre, email, rol, estado FROM cuentas WHERE id = %s",
        (session["id_cuenta"],), uno=True,
    )
    if not cuenta or cuenta["estado"] != "activo":
        return jsonify(error="La cuenta no está activa."), 403
    if cuenta["rol"] not in ("desarrollador", "empresa"):
        return jsonify(error="Este rol no utiliza claves API del marketplace."), 403

    clave_visible, hash_clave = claves_api.nueva_clave()
    claves_api.guardar(cuenta["id"], hash_clave)
    confirmar()
    # La clave se muestra una sola vez y se envía también al Mailpit de prueba.
   # El correo notifica la generación, pero nunca contiene la clave secreta.
    correo_enviado = correo.enviar(
    cuenta["email"],
    "Clave API generada",
    f"Hola {cuenta['nombre']}. Tu API key se generó correctamente.\n"
    "Por seguridad, no enviamos claves secretas por correo. "
    "La clave se muestra una sola vez en el panel. "
    "Si no solicitaste esta operación, contacta al administrador."
     )
    respuesta = jsonify(
        mensaje="Clave API generada. Guarda la clave: no volverá a mostrarse.",
        api_key=clave_visible,
        correo_enviado=correo_enviado,
    )
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@bp.get("/validar-api-key")
def validar_api_key():
    """Endpoint de prueba de autentificacion Bearer previo a ejecuciones de agentes."""
    cuenta = claves_api.buscar_cuenta_por_token(request.headers.get("Authorization"))
    if not cuenta:
        return jsonify(error="API key inválida o cuenta inactiva."), 401
    respuesta = jsonify(validada=True, usuario={
        campo: cuenta[campo] for campo in ("id", "nombre", "rol")
    })
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta
