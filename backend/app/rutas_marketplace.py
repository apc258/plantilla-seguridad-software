"""Catalogo, invocaciones, programaciones y transferencias del Marketplace."""
import hashlib
import json
import re
import secrets
from decimal import Decimal, InvalidOperation

from flask import Blueprint, abort, current_app, jsonify, request, session

from . import api_externa, claves_api
from .db import confirmar, conexion, consultar, ejecutar, ejecutar_filas
from .seguridad import rol_requerido
from werkzeug.exceptions import HTTPException

bp = Blueprint("marketplace", __name__, url_prefix="/api")


class SaldoInsuficiente(HTTPException):
    code = 402
    description = "Saldo insuficiente."


def _precio(valor):
    try:
        precio = Decimal(str(valor))
        if not precio.is_finite() or precio < 0 or precio > Decimal("1000000"):
            raise InvalidOperation
        return precio.quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        abort(400, description="Precio invalido.")


@bp.get("/agentes")
def catalogo():
    categoria = request.args.get("categoria")
    sql = ("SELECT a.id,a.nombre,a.descripcion,a.precio,a.categoria,a.modelo,"
           "c.nombre AS desarrollador FROM agentes a JOIN cuentas c ON c.id=a.desarrollador_id "
           "WHERE a.estado='aprobado' AND c.estado='activo'")
    parametros = ()
    if categoria:
        sql += " AND a.categoria=%s"
        parametros = (categoria,)
    return jsonify(agentes=consultar(sql + " ORDER BY a.creado_en DESC", parametros))


@bp.post("/agentes")
@rol_requerido("desarrollador")
def publicar_agente():
    d = request.get_json(silent=True) or {}
    nombre, descripcion = str(d.get("nombre", "")).strip(), str(d.get("descripcion", "")).strip()
    categoria, modelo = str(d.get("categoria", "")).strip(), str(d.get("modelo", "")).strip()
    endpoint = str(d.get("endpoint_prueba", "")).strip()
    if not nombre or len(nombre) > 120 or not descripcion or not categoria or not modelo or not endpoint.startswith("https://"):
        abort(400, description="Complete los campos y use un endpoint HTTPS.")
    if modelo not in current_app.config["AGENT_ALLOWED_MODELS"]:
        abort(400, description="El modelo no está permitido por la configuración del servidor.")
    aid = ejecutar("INSERT INTO agentes(desarrollador_id,nombre,descripcion,precio,categoria,endpoint_prueba,modelo) VALUES(%s,%s,%s,%s,%s,%s,%s)",
                   (session["id_cuenta"], nombre, descripcion, _precio(d.get("precio")), categoria, endpoint, modelo))
    confirmar()
    return jsonify(id=aid, estado="pendiente"), 201


@bp.get("/admin/agentes")
@rol_requerido("admin")
def agentes_pendientes():
    return jsonify(agentes=consultar("SELECT a.id,a.nombre,a.descripcion,a.precio,a.categoria,a.endpoint_prueba,a.modelo,c.nombre AS desarrollador FROM agentes a JOIN cuentas c ON c.id=a.desarrollador_id WHERE a.estado='pendiente' ORDER BY a.creado_en"))


@bp.post("/admin/agentes/<int:aid>/decision")
@rol_requerido("admin")
def decidir_agente(aid):
    d = request.get_json(silent=True) or {}
    if d.get("decision") not in ("aprobar", "rechazar"):
        abort(400, description="Decision invalida.")
    if d["decision"] == "aprobar":
        agente = consultar(
            "SELECT modelo FROM agentes WHERE id=%s AND estado='pendiente'",
            (aid,),
            uno=True,
        )
        if not agente:
            abort(404, description="Agente pendiente inexistente.")
        if agente["modelo"] not in current_app.config["AGENT_ALLOWED_MODELS"]:
            abort(400, description="El modelo del agente no está permitido por la configuración del servidor.")
    cursor = conexion().cursor()
    try:
        cursor.execute("UPDATE agentes SET estado=%s,revisado_por=%s,revisado_en=NOW(),motivo_rechazo=%s WHERE id=%s AND estado='pendiente'",
                       ("aprobado" if d["decision"] == "aprobar" else "rechazado", session["id_cuenta"], str(d.get("motivo", ""))[:500] or None, aid))
        if not cursor.rowcount:
            conexion().rollback()
            abort(404, description="Agente pendiente inexistente.")
    finally:
        cursor.close()
    confirmar()
    return jsonify(mensaje="Decision guardada.")


def _reembolsar_operacion(cuenta_id, clave_hash, costo, motivo):
    ejecutar("UPDATE cuentas SET saldo=saldo+%s WHERE id=%s", (costo, cuenta_id))
    ejecutar(
        """
        INSERT INTO movimientos_credito(cuenta_id,tipo,monto,clave_unica,descripcion)
        VALUES(%s,'reembolso_ejecucion',%s,%s,%s)
        """,
        (cuenta_id, costo, f"refund:{clave_hash}", f"Reembolso: {motivo[:120]}"),
    )
    ejecutar(
        "UPDATE operaciones_ejecucion SET estado='fallida' WHERE cuenta_id=%s AND clave_idempotencia=%s",
        (cuenta_id, clave_hash),
    )
    confirmar()


def _invocar(cuenta_id, aid, prompt, clave_idempotencia=None):
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 12000:
        abort(400, description="El prompt es obligatorio y admite hasta 12000 caracteres.")
    agente = consultar("SELECT id,nombre,precio,modelo FROM agentes WHERE id=%s AND estado='aprobado'", (aid,), uno=True)
    if not agente:
        abort(404, description="Agente no disponible.")
    if agente["modelo"] not in current_app.config["AGENT_ALLOWED_MODELS"]:
        abort(409, description="El modelo del agente ya no está permitido por la configuración del servidor.")
    costo = Decimal(str(agente["precio"]))
    clave_idempotencia = clave_idempotencia or secrets.token_urlsafe(32)
    hash_clave = hashlib.sha256(clave_idempotencia.encode("utf-8")).hexdigest()
    hash_solicitud = hashlib.sha256(
        json.dumps({"agente_id": aid, "prompt": prompt}, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    cuenta = consultar("SELECT saldo FROM cuentas WHERE id=%s AND estado='activo' FOR UPDATE", (cuenta_id,), uno=True)
    if not cuenta:
        conexion().rollback()
        abort(403, description="Cuenta inactiva.")
    existente = consultar(
        "SELECT hash_solicitud,estado,respuesta FROM operaciones_ejecucion "
        "WHERE cuenta_id=%s AND clave_idempotencia=%s FOR UPDATE",
        (cuenta_id, hash_clave),
        uno=True,
    )
    if existente:
        conexion().rollback()
        if existente["hash_solicitud"] != hash_solicitud:
            abort(409, description="La clave de idempotencia ya se uso con otra solicitud.")
        if existente["estado"] == "completada" and existente["respuesta"]:
            return json.loads(existente["respuesta"])
        abort(409, description="La ejecucion asociada a esta clave ya fue procesada o sigue pendiente.")

    ejecutar(
        "INSERT INTO operaciones_ejecucion(cuenta_id,clave_idempotencia,hash_solicitud,estado) "
        "VALUES(%s,%s,%s,'pendiente')",
        (cuenta_id, hash_clave, hash_solicitud),
    )
    afectadas = ejecutar_filas(
        "UPDATE cuentas SET saldo=saldo-%s WHERE id=%s AND estado='activo' AND saldo>=%s",
        (costo, cuenta_id, costo),
    )
    if not afectadas:
        conexion().rollback()
        raise SaldoInsuficiente()
    clave_movimiento = f"exec:{hash_clave}"
    ejecutar(
        "INSERT INTO movimientos_credito(cuenta_id,tipo,monto,clave_unica,descripcion) "
        "VALUES(%s,'ejecucion',%s,%s,%s)",
        (cuenta_id, -costo, clave_movimiento, f"Reserva de ejecucion de {agente['nombre']}"),
    )
    confirmar()

    base = current_app.config["EXTERNAL_API_BASE_URL"].rstrip("/")
    try:
        respuesta = api_externa.post(base + "/chat/completions", {"model": agente["modelo"], "messages": [{"role": "user", "content": prompt}]})
        if respuesta.status_code >= 400:
            raise ValueError("El proveedor rechazo la invocacion.")
        result = respuesta.json()["choices"][0]["message"]["content"]
        if not isinstance(result, str):
            raise ValueError("El proveedor devolvio una respuesta invalida.")
    except (api_externa.ErrorApiExterna, KeyError, IndexError, ValueError) as error:
        _reembolsar_operacion(cuenta_id, hash_clave, costo, type(error).__name__)
        abort(502, description="No se pudo obtener respuesta del proveedor de modelos.")
    respuesta = {"agente": agente["nombre"], "costo": str(costo), "resultado": result[:4000]}
    try:
        eid = ejecutar(
            "INSERT INTO ejecuciones(cuenta_id,agente_id,costo,prompt,resultado) VALUES(%s,%s,%s,%s,%s)",
            (cuenta_id, aid, costo, prompt, result[:4000]),
        )
        respuesta["id"] = eid
        ejecutar(
            "UPDATE operaciones_ejecucion SET estado='completada',respuesta=%s "
            "WHERE cuenta_id=%s AND clave_idempotencia=%s",
            (json.dumps(respuesta, ensure_ascii=False), cuenta_id, hash_clave),
        )
        confirmar()
    except Exception:
        conexion().rollback()
        _reembolsar_operacion(cuenta_id, hash_clave, costo, "No se pudo registrar la ejecucion.")
        raise
    return respuesta


@bp.post("/ejecuciones")
def ejecutar_agente():
    cuenta = claves_api.buscar_cuenta_por_token(request.headers.get("Authorization"))
    if not cuenta:
        abort(401, description="API key invalida o cuenta inactiva.")
    if cuenta["rol"] not in ("empresa", "desarrollador"):
        abort(403)
    d = request.get_json(silent=True) or {}
    clave = request.headers.get("Idempotency-Key", "")
    if not clave:
        abort(400, description="Idempotency-Key es obligatoria.")
    if not re.fullmatch(r"[A-Za-z0-9._~-]{1,64}", clave):
        abort(400, description="Idempotency-Key invalida.")
    try:
        aid = int(d.get("agente_id"))
    except (TypeError, ValueError):
        abort(400, description="agente_id invalido.")
    respuesta = jsonify(ejecucion=_invocar(cuenta["id"], aid, d.get("prompt"), clave))
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@bp.get("/ejecuciones")
@rol_requerido("desarrollador", "empresa")
def historial():
    return jsonify(ejecuciones=consultar("SELECT e.id,a.nombre AS agente,e.costo,e.creado_en,LEFT(e.resultado,500) AS resultado FROM ejecuciones e JOIN agentes a ON a.id=e.agente_id WHERE e.cuenta_id=%s ORDER BY e.creado_en DESC LIMIT 100", (session["id_cuenta"],)))


@bp.post("/programaciones")
@rol_requerido("desarrollador", "empresa")
def programar():
    d = request.get_json(silent=True) or {}
    try:
        aid = int(d.get("agente_id"))
    except (TypeError, ValueError):
        abort(400, description="agente_id invalido.")
    tipo = d.get("tipo")
    prompt = d.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 12000:
        abort(400, description="El prompt es obligatorio y admite hasta 12000 caracteres.")
    consultar("SELECT id FROM cuentas WHERE id=%s FOR UPDATE", (session["id_cuenta"],), uno=True)
    activas = consultar(
        "SELECT COUNT(*) AS total FROM programaciones WHERE cuenta_id=%s AND activa=TRUE",
        (session["id_cuenta"],),
        uno=True,
    )["total"]
    if activas >= 10:
        conexion().rollback()
        abort(429, description="Cada cuenta puede tener hasta 10 programaciones activas.")
    if tipo == "intervalo":
        try:
            intervalo = int(d.get("intervalo_segundos"))
            if not 60 <= intervalo <= 2592000: raise ValueError
        except (TypeError, ValueError):
            abort(400, description="El intervalo debe estar entre 60 segundos y 30 dias.")
        sql = "INSERT INTO programaciones(cuenta_id,agente_id,prompt,tipo,intervalo_segundos,proxima_ejecucion) VALUES(%s,%s,%s,%s,%s,DATE_ADD(NOW(), INTERVAL %s SECOND))"
        params = (session["id_cuenta"], aid, prompt, tipo, intervalo, intervalo)
    elif tipo == "saldo":
        umbral = _precio(d.get("umbral_saldo"))
        sql = "INSERT INTO programaciones(cuenta_id,agente_id,prompt,tipo,umbral_saldo) VALUES(%s,%s,%s,%s,%s)"
        params = (session["id_cuenta"], aid, prompt, tipo, umbral)
    else:
        abort(400, description="tipo debe ser intervalo o saldo.")
    if not consultar("SELECT id FROM agentes WHERE id=%s AND estado='aprobado'", (aid,), uno=True): abort(404, description="Agente no disponible.")
    ejecutar(sql, params); confirmar()
    return jsonify(mensaje="Programacion creada."), 201


@bp.get("/programaciones")
@rol_requerido("desarrollador", "empresa")
def mis_programaciones():
    return jsonify(programaciones=consultar(
        "SELECT p.id,a.nombre AS agente,p.prompt,p.tipo,p.intervalo_segundos,p.umbral_saldo,"
        "p.proxima_ejecucion,p.activa,COALESCE(c.intentos_fallidos,0) AS intentos_fallidos,"
        "c.ultimo_error,c.ultima_ejecucion FROM programaciones p "
        "JOIN agentes a ON a.id=p.agente_id LEFT JOIN control_programacion c "
        "ON c.programacion_id=p.id WHERE p.cuenta_id=%s ORDER BY p.id DESC",
        (session["id_cuenta"],),
    ))


@bp.delete("/programaciones/<int:pid>")
@rol_requerido("desarrollador", "empresa")
def cancelar_programacion(pid):
    ejecutar("UPDATE programaciones SET activa=FALSE WHERE id=%s AND cuenta_id=%s", (pid, session["id_cuenta"]))
    confirmar()
    return jsonify(mensaje="Programacion cancelada.")


@bp.post("/transferencias")
@rol_requerido("desarrollador", "empresa")
def transferir():
    d = request.get_json(silent=True) or {}
    email = str(d.get("email", "")).strip().lower()
    monto = _precio(d.get("monto"))
    if monto <= 0: abort(400, description="El monto debe ser mayor que cero.")
    try:
        destinatario = consultar("SELECT id FROM cuentas WHERE email=%s AND estado='activo'", (email,), uno=True)
        if not destinatario or destinatario["id"] == session["id_cuenta"]:
            conexion().rollback()
            abort(400, description="Destinatario no valido.")
        ids = sorted((session["id_cuenta"], destinatario["id"]))
        bloqueadas = consultar("SELECT id,saldo FROM cuentas WHERE id IN (%s,%s) AND estado='activo' ORDER BY id FOR UPDATE", tuple(ids))
        saldos = {fila["id"]: Decimal(str(fila["saldo"])) for fila in bloqueadas}
        if len(saldos) != 2:
            conexion().rollback()
            abort(403, description="Una de las cuentas ya no esta activa.")
        if saldos[session["id_cuenta"]] < monto:
            conexion().rollback()
            raise SaldoInsuficiente()
        ejecutar("UPDATE cuentas SET saldo=saldo-%s WHERE id=%s", (monto, session["id_cuenta"]))
        ejecutar("UPDATE cuentas SET saldo=saldo+%s WHERE id=%s", (monto, destinatario["id"]))
        import secrets
        ref=secrets.token_hex(16)
        ejecutar("INSERT INTO movimientos_credito(cuenta_id,tipo,monto,cuenta_referencia_id,clave_unica,descripcion) VALUES(%s,'transferencia_enviada',%s,%s,%s,%s)", (session["id_cuenta"],-monto,destinatario["id"],"transfer-out:"+ref,"Transferencia enviada"))
        ejecutar("INSERT INTO movimientos_credito(cuenta_id,tipo,monto,cuenta_referencia_id,clave_unica,descripcion) VALUES(%s,'transferencia_recibida',%s,%s,%s,%s)", (destinatario["id"],monto,session["id_cuenta"],"transfer-in:"+ref,"Transferencia recibida"))
        confirmar()
    except Exception:
        conexion().rollback()
        raise
    return jsonify(mensaje="Transferencia realizada.", monto=str(monto))
