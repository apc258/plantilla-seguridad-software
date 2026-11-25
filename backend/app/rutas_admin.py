"""Rutas administrativas del Marketplace. Validar permisos SIEMPRE en el servidor."""
from flask import Blueprint, jsonify, request

from . import correo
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
    """Aprueba o rechaza una cuenta pendiente. La decisión se valida en Flask."""
    datos = request.get_json(silent=True) or {}
    decision = datos.get("decision")
    if decision not in ("aprobar", "rechazar"):
        return jsonify(error="Decisión no válida."), 400

    cuenta = consultar(
        "SELECT id, nombre, email, rol, estado FROM cuentas WHERE id = %s FOR UPDATE",
        (id_cuenta,), uno=True,
    )
    if not cuenta:
        conexion().rollback()
        return jsonify(error="Cuenta inexistente."), 404
    if cuenta["rol"] not in ("desarrollador", "empresa"):
        conexion().rollback()
        return jsonify(error="Esta cuenta no se puede gestionar aquí."), 403
    if cuenta["estado"] != "pendiente":
        conexion().rollback()
        return jsonify(error="La solicitud ya fue procesada."), 409

    nuevo_estado = "activo" if decision == "aprobar" else "rechazado"
    ejecutar("UPDATE cuentas SET estado = %s WHERE id = %s", (nuevo_estado, id_cuenta))
    confirmar()

    # Mailpit es el correo de pruebas. La llave API se añadirá en el siguiente módulo.
    asunto = "Cuenta aprobada" if decision == "aprobar" else "Solicitud rechazada"
    texto = (
        f"Hola {cuenta['nombre']}. Su cuenta fue aprobada y ya puede ingresar."
        if decision == "aprobar"
        else f"Hola {cuenta['nombre']}. Su solicitud fue rechazada."
    )
    correo_enviado = correo.enviar(cuenta["email"], asunto, texto)
    return jsonify(
        mensaje=f"Cuenta {nuevo_estado} correctamente.",
        correo_enviado=correo_enviado,
    )
