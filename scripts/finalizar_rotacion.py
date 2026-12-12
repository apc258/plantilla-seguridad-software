"""Conserva el nuevo password root y elimina el valor de bootstrap ya rotado."""
from pathlib import Path


def main() -> int:
    archivo = Path(__file__).resolve().parents[1] / ".env"
    lineas = archivo.read_text(encoding="utf-8-sig").splitlines()
    valores = {}
    for linea in lineas:
        if linea.strip() and not linea.lstrip().startswith("#") and "=" in linea:
            clave, valor = linea.split("=", 1)
            valores[clave.strip()] = valor.strip()
    nuevo = valores.get("MYSQL_ROOT_PASSWORD_NEW", "")
    if len(nuevo) < 32:
        raise SystemExit("No hay una clave nueva de root valida; no se modifico .env.")
    salida = []
    reemplazado = False
    for linea in lineas:
        if linea.startswith("MYSQL_ROOT_PASSWORD="):
            salida.append(f"MYSQL_ROOT_PASSWORD={nuevo}")
            reemplazado = True
        elif not linea.startswith("MYSQL_ROOT_PASSWORD_NEW="):
            salida.append(linea)
    if not reemplazado:
        salida.append(f"MYSQL_ROOT_PASSWORD={nuevo}")
    archivo.write_text("\n".join(salida) + "\n", encoding="utf-8")
    print("Rotacion finalizada: .env conserva solo la nueva clave root.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
