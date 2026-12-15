"""Datos semilla. Se ejecuta una vez en cada arranque (servicio "seed").

Crea la cuenta de administrador (ADMIN_EMAIL / ADMIN_PASSWORD) y las cuentas
de prueba de casos/<caso>/caso.json, todas con SEED_PASSWORD. Si una cuenta ya
existe, actualiza su contrasena al valor local configurado para rotar las
credenciales de demostracion durante la auditoria.

Agregue al final de main() los datos semilla de sus propios módulos
(saldos iniciales, agentes del catálogo, métricas de ejemplo...).
"""
from werkzeug.security import generate_password_hash
import os
import re
import sys
import time
from pathlib import Path

import mysql.connector

from .config import cargar_caso, parametros_db_seed


def _literal_sql(valor: str) -> str:
    """Codifica una cadena como literal SQL MySQL, sin interpolar entrada cruda."""
    escapado = (valor.replace("\\", "\\\\").replace("'", "\\'")
                .replace("\x00", "\\0").replace("\n", "\\n")
                .replace("\r", "\\r").replace("\x1a", "\\Z"))
    return f"'{escapado}'"


def asegurar_usuario_aplicacion(cursor) -> None:
    usuario = os.environ.get("APP_DB_USER", "marketplace_app")
    clave = os.environ.get("APP_DB_PASSWORD", "")
    base = os.environ.get("MYSQL_DATABASE", "app")
    if not re.fullmatch(r"[A-Za-z0-9_]{1,32}", usuario) or not re.fullmatch(r"[A-Za-z0-9_]{1,64}", base):
        raise ValueError("APP_DB_USER o MYSQL_DATABASE tiene formato no permitido.")
    if len(clave) < 32 or re.search(r"(change.?me|example|password|replace)", clave, re.I):
        raise ValueError("APP_DB_PASSWORD debe tener al menos 32 caracteres aleatorios.")
    cuenta = f"{_literal_sql(usuario)}@'%'"
    cursor.execute(f"CREATE USER IF NOT EXISTS {cuenta} IDENTIFIED BY {_literal_sql(clave)}")
    cursor.execute(f"ALTER USER {cuenta} IDENTIFIED BY {_literal_sql(clave)}")
    cursor.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON `{base}`.* TO {cuenta}")


def conectar(intentos: int = 30):
    for intento in range(1, intentos + 1):
        raiz = parametros_db_seed()
        candidatos = list(dict.fromkeys((raiz["password"], os.environ.get("MYSQL_ROOT_PASSWORD_NEW", ""))))
        ultimo_error = None
        for clave in candidatos:
            if not clave:
                continue
            raiz["password"] = clave
            try:
                return mysql.connector.connect(**raiz, autocommit=False), True, clave
            except mysql.connector.Error as error:
                ultimo_error = error
                if error.errno != 1045:
                    break
        # Tras la primera rotacion, los arranques posteriores pueden continuar
        # con el usuario de aplicacion si el bootstrap root no esta disponible.
        parametros_app = parametros_db_seed()
        parametros_app["user"] = os.environ.get("APP_DB_USER", "marketplace_app")
        parametros_app["password"] = os.environ.get("APP_DB_PASSWORD", "")
        if parametros_app["password"]:
            try:
                return mysql.connector.connect(**parametros_app, autocommit=False), False, None
            except mysql.connector.Error as error:
                ultimo_error = error
        print(f"[seed] Base de datos no disponible (intento {intento}): {ultimo_error}", flush=True)
        if intento < intentos:
            time.sleep(2)
    raise SystemExit("[seed] No fue posible conectarse a la base de datos.")


def rotar_password_root(cursor, clave_nueva: str) -> None:
    """Rota las cuentas root existentes después de crear el usuario de app."""
    cursor.execute("SELECT Host FROM mysql.user WHERE User = %s", ("root",))
    hosts = [fila[0] for fila in cursor.fetchall()]
    for host in hosts:
        cursor.execute(
            f"ALTER USER 'root'@{_literal_sql(host)} IDENTIFIED BY {_literal_sql(clave_nueva)}"
        )


def crear_cuenta(cursor, nombre: str, email: str, password: str, rol: str) -> bool:
    cursor.execute("SELECT id, password_hash FROM cuentas WHERE email = %s", (email.lower(),))
    existente = cursor.fetchone()
    if existente:
        from werkzeug.security import check_password_hash
        try:
            coincide = check_password_hash(existente[1], password)
        except (ValueError, TypeError):
            coincide = False
        if not coincide:
            cursor.execute(
                "UPDATE cuentas SET password_hash = %s WHERE id = %s",
                (generate_password_hash(password, method="scrypt"), existente[0]),
            )
            cursor.execute("DELETE FROM sesiones_app WHERE cuenta_id = %s", (existente[0],))
        return False
    cursor.execute(
        "INSERT INTO cuentas (nombre, email, password_hash, rol, estado) VALUES (%s, %s, %s, %s, 'activo')",
        (nombre, email.lower(), generate_password_hash(password, method="scrypt"), rol),
    )
    return True


def aplicar_migraciones_marketplace(cursor) -> None:
    """Asegura las tablas del Marketplace también en volúmenes ya existentes.

    Las migraciones 04, 05 y 06 contienen CREATE TABLE IF NOT EXISTS, por lo que
    pueden repetirse sin tocar las filas de cuentas ni los saldos existentes.
    """
    carpeta = Path(__file__).resolve().parents[2] / "database" / "init"
    for nombre in (
        "04-catalogo-agentes.sql",
        "05-ejecuciones-programacion.sql",
        "06-seguridad-marketplace.sql",
    ):
        ruta = carpeta / nombre
        if not ruta.is_file():
            raise FileNotFoundError(f"Falta la migracion requerida: {ruta}")
        contenido = "\n".join(
            linea for linea in ruta.read_text(encoding="utf-8").splitlines()
            if not linea.lstrip().startswith("--")
        )
        for sentencia in contenido.split(";"):
            sentencia = sentencia.strip()
            if sentencia:
                cursor.execute(sentencia)


def main() -> int:
    caso = cargar_caso()
    seed_password = os.environ.get("SEED_PASSWORD", "")
    for nombre, clave in (("ADMIN_PASSWORD", os.environ.get("ADMIN_PASSWORD", "")), ("SEED_PASSWORD", seed_password)):
        if len(clave) < 16 or re.search(r"(admin123|prueba123|change.?me|example|password)", clave, re.I):
            raise ValueError(f"{nombre} debe ser una clave fuerte de al menos 16 caracteres.")
    clave_root_nueva = os.environ.get("MYSQL_ROOT_PASSWORD_NEW", "")
    if clave_root_nueva and (len(clave_root_nueva) < 32 or re.search(r"(change.?me|example|password|replace)", clave_root_nueva, re.I)):
        raise ValueError("MYSQL_ROOT_PASSWORD_NEW debe ser un secreto aleatorio de al menos 32 caracteres.")

    conn, es_root, clave_root_usada = conectar()
    cursor = conn.cursor()
    try:
        if es_root:
            asegurar_usuario_aplicacion(cursor)
            aplicar_migraciones_marketplace(cursor)
        creadas = 0
         # Primer administrador
        creadas += crear_cuenta(
            cursor,
            "Administrador",
            os.environ.get("ADMIN_EMAIL", "admin@plantilla.test"),
            os.environ.get("ADMIN_PASSWORD", ""),
            "admin",
        )
        # Segundo administrador
        admin2_email = os.environ.get("ADMIN2_EMAIL", "").strip().lower()
        admin2_password = os.environ.get("ADMIN2_PASSWORD", "")

        if bool(admin2_email) != bool(admin2_password):
            raise ValueError(
                "Debe configurar ADMIN2_EMAIL y ADMIN2_PASSWORD juntos."
            )
        if admin2_email:
            creadas += crear_cuenta(
                cursor,
                "Administrador Dos",
                admin2_email,
                admin2_password,
                "admin",
            )
        # Cuentas de prueba del caso
        for cuenta in caso.get("cuentas_prueba", []):
            creadas += crear_cuenta(
                cursor,
                cuenta["nombre"],
                cuenta["email"],
                seed_password,
                cuenta["rol"]
            )
        # Agente aprobado de demostracion y saldo inicial de laboratorio.
        cursor.execute("SELECT id FROM cuentas WHERE email=%s", ("dev1@marketplace.test",))
        desarrollador = cursor.fetchone()
        cursor.execute("SELECT COUNT(*) FROM agentes")
        if desarrollador and cursor.fetchone()[0] == 0:
            cursor.execute("INSERT INTO agentes(desarrollador_id,nombre,descripcion,precio,categoria,endpoint_prueba,modelo,estado) VALUES(%s,%s,%s,%s,%s,%s,%s,'aprobado')",
                           (desarrollador[0], "Agente Eco de prueba", "Agente simulado para validar ejecucion y despacho recurrente.", "0.10", "Productividad", "https://example.test/eco", "simulado/eco-1"))
        for email in ("dev1@marketplace.test", "dev2@marketplace.test", "empresa1@marketplace.test"):
            cursor.execute("UPDATE cuentas SET saldo=GREATEST(saldo,10.00) WHERE email=%s AND estado='activo'", (email,))

        conn.commit()
        if es_root and clave_root_nueva and clave_root_nueva != clave_root_usada:
            rotar_password_root(cursor, clave_root_nueva)
            conn.commit()
            print("[seed] Password root rotado; backend usa cuenta de aplicacion.", flush=True)
        print(f"[seed] Caso '{caso['clave']}': {creadas} cuenta(s) nueva(s).", flush=True)
        return 0
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
