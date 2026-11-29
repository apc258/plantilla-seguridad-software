
"""Endpoints internos para el robot C++ del Marketplace."""

import hmac
import re

from flask import Blueprint, Response, abort, current_app, jsonify, request

from . import correo, referidos
from .db import confirmar, conexion, consultar, ejecutar


bp = Blueprint("interno", __name__, url_prefix="/api/internal")


@bp.before_request
def verificar_token():
    """Restringe el acceso a los servicios internos."""

    esperado = current_app.config.get("WORKER_TOKEN") or ""
    recibido = request.headers.get("X-Internal-Token", "")

    if not esperado or not hmac.compare_digest(
        recibido.encode("utf-8"),
        esperado.encode("utf-8"),
    ):
        abort(401)


@bp.get("/pendientes")
def pendientes():
    """Conserva la consulta de cuentas pendientes del robot."""

    cuentas = consultar(
        """
        SELECT id, nombre, email
        FROM cuentas
        WHERE estado = 'pendiente'
          AND rol IN ('desarrollador', 'empresa')
        ORDER BY id
        """
    )

    lineas = [
        f"{c['id']}|{c['nombre']}|{c['email']}"
        for c in cuentas
    ]

    return Response(
        "\n".join(lineas) + ("\n" if lineas else ""),
        mimetype="text/plain",
    )


def perfil_completo(cuenta):
    """Comprueba los criterios básicos de completitud."""

    nombre = (cuenta["nombre"] or "").strip()
    email = (cuenta["email"] or "").strip()
    password_hash = cuenta["password_hash"] or ""

    return bool(
        nombre
        and re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)
        and password_hash
        and cuenta["rol"] in ("desarrollador", "empresa")
        and cuenta["estado"] == "pendiente"
    )


@bp.post("/cuentas/<int:id_cuenta>/aprobar")
def aprobar_automaticamente(id_cuenta):
    """Aprueba una cuenta válida y acredita su referido."""

    credito_acreditado = False

    try:
        cuenta = consultar(
            """
            SELECT id, nombre, email, password_hash,
                   rol, estado, referido_por
            FROM cuentas
            WHERE id = %s
            FOR UPDATE
            """,
            (id_cuenta,),
            uno=True,
        )

        if not cuenta:
            conexion().rollback()
            return jsonify(error="Cuenta inexistente."), 404

        if cuenta["estado"] != "pendiente":
            conexion().rollback()
            return jsonify(
                error="La solicitud ya fue procesada."
            ), 409

        if not perfil_completo(cuenta):
            conexion().rollback()
            return jsonify(
                error="El perfil no cumple los criterios."
            ), 422

        ejecutar(
            """
            UPDATE cuentas
            SET estado = 'activo'
            WHERE id = %s
            """,
            (id_cuenta,),
        )

        if cuenta["referido_por"]:
            credito_acreditado = referidos.acreditar_referido(
                cuenta["referido_por"],
                id_cuenta,
            )

        confirmar()

    except Exception:
        conexion().rollback()
        raise

    correo_enviado = correo.enviar(
        cuenta["email"],
        "Cuenta aprobada automáticamente",
        (
            f"Hola {cuenta['nombre']}. "
            "Tu cuenta fue aprobada automáticamente. "
            "Ya puedes iniciar sesión y generar "
            "tu API key desde el panel."
        ),
    )

    return jsonify(
        mensaje="Cuenta aprobada automáticamente.",
        cuenta_id=id_cuenta,
        credito_referido=credito_acreditado,
        correo_enviado=correo_enviado,
    ), 200
