
"""Endpoints internos para el robot C++ del Marketplace."""

import hmac
import hashlib
import re

from flask import Blueprint, Response, abort, current_app, jsonify, request

from . import claves_api, correo, referidos, rutas_marketplace
from .db import confirmar, conexion, consultar, ejecutar, ejecutar_filas
from werkzeug.exceptions import HTTPException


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

        # Toda aprobacion genera una clave, incluso si la hizo el robot.
        _clave_visible, hash_clave = claves_api.nueva_clave()
        claves_api.guardar(id_cuenta, hash_clave)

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
            "Inicia sesión y genera tu API key desde el panel. "
            "La clave se muestra una sola vez y no se envia por correo."
        ),
    )

    return jsonify(
        mensaje="Cuenta aprobada automáticamente.",
        cuenta_id=id_cuenta,
        credito_referido=credito_acreditado,
        correo_enviado=correo_enviado,
    ), 200


@bp.post("/despachar")
def despachar_programaciones():
    """Reclama tareas brevemente y conserva errores/reintentos para el usuario."""
    tareas = consultar(
        """
        SELECT p.id,p.cuenta_id,p.agente_id,p.prompt,p.tipo,p.intervalo_segundos,
               p.proxima_ejecucion,COALESCE(c.intentos_fallidos,0) AS intentos_fallidos
        FROM programaciones p
        LEFT JOIN control_programacion c ON c.programacion_id=p.id
        WHERE p.activa=TRUE
          AND (c.lease_hasta IS NULL OR c.lease_hasta<=NOW())
          AND (c.reintentar_en IS NULL OR c.reintentar_en<=NOW())
          AND (
            (p.tipo='intervalo' AND p.proxima_ejecucion<=NOW())
            OR (p.tipo='saldo' AND EXISTS(
                SELECT 1 FROM cuentas cuenta
                WHERE cuenta.id=p.cuenta_id AND cuenta.saldo>=p.umbral_saldo
            ))
          )
        ORDER BY p.id LIMIT 20
        """
    )
    hechas = 0
    for t in tareas:
        try:
            ejecutar("INSERT IGNORE INTO control_programacion(programacion_id) VALUES(%s)", (t["id"],))
            afectadas = ejecutar_filas(
                "UPDATE control_programacion SET lease_hasta=DATE_ADD(NOW(),INTERVAL 5 MINUTE) "
                "WHERE programacion_id=%s AND (lease_hasta IS NULL OR lease_hasta<=NOW()) "
                "AND (reintentar_en IS NULL OR reintentar_en<=NOW())",
                (t["id"],),
            )
            if afectadas == 0:
                conexion().rollback()
                continue
            confirmar()
            estado = consultar(
                "SELECT intentos_fallidos FROM control_programacion WHERE programacion_id=%s",
                (t["id"],),
                uno=True,
            )
            ocurrencia = t["proxima_ejecucion"].isoformat() if t["proxima_ejecucion"] else "saldo"
            hash_ocurrencia = hashlib.sha256(
                f"{ocurrencia}:{estado['intentos_fallidos']}".encode("utf-8")
            ).hexdigest()[:24]
            try:
                rutas_marketplace._invocar(
                    t["cuenta_id"],
                    t["agente_id"],
                    t["prompt"],
                    f"p{t['id']}-{hash_ocurrencia}",
                )
                if t["tipo"] == "saldo":
                    ejecutar("UPDATE programaciones SET activa=FALSE WHERE id=%s", (t["id"],))
                else:
                    ejecutar(
                        "UPDATE programaciones SET proxima_ejecucion="
                        "DATE_ADD(NOW(),INTERVAL %s SECOND) WHERE id=%s",
                        (t["intervalo_segundos"], t["id"]),
                    )
                ejecutar(
                    "UPDATE control_programacion SET lease_hasta=NULL,reintentar_en=NULL,"
                    "intentos_fallidos=0,ultimo_error=NULL,ultima_ejecucion=NOW() "
                    "WHERE programacion_id=%s",
                    (t["id"],),
                )
                confirmar()
                hechas += 1
            except Exception as error:
                conexion().rollback()
                intentos = estado["intentos_fallidos"] + 1
                reintentos_minutos = (1, 5, 15, 30)
                mensaje = (
                    str(error.description)
                    if isinstance(error, HTTPException) and error.description
                    else "Error interno al ejecutar la programacion."
                )[:500]
                if intentos >= 5:
                    ejecutar("UPDATE programaciones SET activa=FALSE WHERE id=%s", (t["id"],))
                    ejecutar(
                        "UPDATE control_programacion SET lease_hasta=NULL,reintentar_en=NULL,"
                        "intentos_fallidos=%s,ultimo_error=%s WHERE programacion_id=%s",
                        (intentos, mensaje, t["id"]),
                    )
                else:
                    demora = reintentos_minutos[intentos - 1]
                    ejecutar(
                        "UPDATE control_programacion SET lease_hasta=NULL,"
                        "reintentar_en=DATE_ADD(NOW(),INTERVAL %s MINUTE),"
                        "intentos_fallidos=%s,ultimo_error=%s WHERE programacion_id=%s",
                        (demora, intentos, mensaje, t["id"]),
                    )
                confirmar()
                current_app.logger.warning(
                    "Fallo en programacion %s (intento %s): %s",
                    t["id"],
                    intentos,
                    mensaje,
                )
        except Exception:
            conexion().rollback()
            current_app.logger.exception("Fallo al reclamar programacion %s", t["id"])
    return jsonify(despachadas=hechas, revisadas=len(tareas))
