"""Utilidades de autenticación y autorización."""
import hashlib
import hmac
from functools import wraps

from flask import abort, session

from .db import consultar


def usuario_actual():
    cuenta_id = session.get("id_cuenta")
    sid = session.get("sid")
    if not cuenta_id or not sid:
        session.clear()
        return None
    cuenta = consultar(
        """
        SELECT c.id,c.nombre,c.email,c.rol,c.estado,s.hash_sesion
        FROM cuentas c
        JOIN sesiones_app s ON s.cuenta_id=c.id AND s.expira_en>NOW()
        WHERE c.id=%s
        """,
        (cuenta_id,),
        uno=True,
    )
    hash_sesion = hashlib.sha256(sid.encode("utf-8")).hexdigest()
    if (
        not cuenta
        or cuenta["estado"] != "activo"
        or not hmac.compare_digest(cuenta["hash_sesion"], hash_sesion)
    ):
        session.clear()
        return None
    session["nombre"] = cuenta["nombre"]
    session["email"] = cuenta["email"]
    session["rol"] = cuenta["rol"]
    return {
        "id": cuenta["id"],
        "nombre": cuenta["nombre"],
        "email": cuenta["email"],
        "rol": cuenta["rol"],
    }


def login_requerido(vista):
    @wraps(vista)
    def envoltura(*args, **kwargs):
        if usuario_actual() is None:
            abort(401)
        return vista(*args, **kwargs)

    return envoltura


def rol_requerido(*roles):
    """Uso: @rol_requerido("admin") debajo de la definición de la ruta."""

    def decorador(vista):
        @wraps(vista)
        def envoltura(*args, **kwargs):
            usuario = usuario_actual()
            if usuario is None:
                abort(401)
            if usuario["rol"] not in roles:
                abort(403)
            return vista(*args, **kwargs)

        return envoltura

    return decorador
