"""Crea la tabla de claves API sin eliminar datos existentes.

Uso con Docker desde la raiz del repositorio:
    docker compose exec -T backend python -m app.migrar_api_keys
"""
from pathlib import Path

import mysql.connector

from .config import parametros_db


def main():
    raiz_proyecto = Path(__file__).resolve().parents[2]
    archivo = raiz_proyecto / "database" / "init" / "02-claves-api.sql"
    sql = "\n".join(
        linea for linea in archivo.read_text(encoding="utf-8").splitlines()
        if not linea.lstrip().startswith("--")
    ).strip().rstrip(";")
    db = mysql.connector.connect(**parametros_db(), autocommit=False)
    try:
        cursor = db.cursor()
        try:
            cursor.execute(sql)
            db.commit()
            print("[migracion] Tabla claves_api preparada. Datos existentes conservados.")
        finally:
            cursor.close()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
