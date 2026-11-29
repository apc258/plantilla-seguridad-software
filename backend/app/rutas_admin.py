"""Rutas administrativas del Marketplace. Validar permisos SIEMPRE en el servidor."""

from flask import Blueprint, jsonify, request

from . import claves_api, correo, referidos
from .db import confirmar, conexion, consultar, ejecutar
from .seguridad import rol_requerido

bp = Blueprint("admin", __name__, url_prefix="/api/admin")


@bp.get("/pendientes")
@rol_requerido("admin")
def listar_pendientes():
    """Devuelve solo los campos necesarios; nunca hashes ni credenciales."""
    cuentas = consultar(
        "SELECT id, nombre, email, rol, creado_en FROM cuentas "
        "WHERE estado = %s AND rol IN ('desarrollador', 'empresa') ORDER BY id",
        ("pendiente",),
    )
    return jsonify(cuentas=cuentas)


@bp.post("/cuentas/<int:id_cuenta>/decision")
@rol_requerido("admin")
def decidir(id_cuenta):
    """Aprueba o rechaza cuentas y gestiona API keys y referidos."""

    datos = request.get_json(silent=True) or {}
    decision = datos.get("decision")

    if decision not in ("aprobar", "rechazar"):
        return jsonify(error="Decision no valida."), 400

    cuenta = consultar(
        """
        SELECT id, nombre, email, rol, estado, referido_por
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

    if cuenta["rol"] not in ("desarrollador", "empresa"):
        conexion().rollback()
        return jsonify(error="Esta cuenta no se puede gestionar aqui."), 403

    if cuenta["estado"] != "pendiente":
        conexion().rollback()
        return jsonify(error="La solicitud ya fue procesada."), 409

    nuevo_estado = "activo" if decision == "aprobar" else "rechazado"

    clave_visible = None
    credito_acreditado = False

    try:
        # Actualizar el estado de la cuenta.
        ejecutar(
            "UPDATE cuentas SET estado = %s WHERE id = %s",
            (nuevo_estado, id_cuenta),
        )

        if decision == "aprobar":

            # Generar la API key de la cuenta aprobada.
            clave_visible, hash_clave = claves_api.nueva_clave()
            claves_api.guardar(id_cuenta, hash_clave)

            # Acreditar 5 USD al referidor, si existe.
            if cuenta["referido_por"]:
                credito_acreditado = referidos.acreditar_referido(
                    cuenta["referido_por"],
                    id_cuenta,
                )

        # Confirmar aprobación, API key y crédito en una transacción.
        confirmar()

    except Exception:
        conexion().rollback()
        raise

    asunto = (
        "Cuenta aprobada"
        if decision == "aprobar"
        else "Solicitud rechazada"
    )

    if decision == "aprobar":
        texto = (
            f"Hola {cuenta['nombre']}. Su cuenta fue aprobada "
            "y ya puede ingresar."
        )
    else:
        texto = (
            f"Hola {cuenta['nombre']}. "
            "Su solicitud fue rechazada."
        )

    # Solo para el laboratorio local con Mailpit.
    # En producción, no enviar secretos mediante correo.
    if clave_visible:
        texto += (
            "\n\nAPI key de laboratorio (guardar en lugar seguro): "
            f"{clave_visible}"
            "\nEsta clave permite invocar agentes y no debe compartirse."
        )

    correo_enviado = correo.enviar(
        cuenta["email"],
        asunto,
        texto,
    )

    return jsonify(
        mensaje=f"Cuenta {nuevo_estado} correctamente.",
        correo_enviado=correo_enviado,
        credito_referido=credito_acreditado,
    )
