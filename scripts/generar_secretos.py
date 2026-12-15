"""Genera secretos locales sin mostrarlos ni enviarlos a servicios externos."""
from pathlib import Path
import secrets


ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env"
EXAMPLE = ROOT / ".env.example"
ROTATE = {
    "SECRET_KEY",
    "WORKER_TOKEN",
    "APP_DB_PASSWORD",
    "MYSQL_ROOT_PASSWORD_NEW",
    "ADMIN_PASSWORD",
    "SEED_PASSWORD",
    "ADMIN2_PASSWORD",
}


def random_secret() -> str:
    return secrets.token_urlsafe(48)


def main() -> int:
    if not ENV_FILE.exists():
        ENV_FILE.write_text(EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
    lines = ENV_FILE.read_text(encoding="utf-8-sig").splitlines()
    values = {}
    for line in lines:
        if line.strip() and not line.lstrip().startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()

    fresh_root = values.get("MYSQL_ROOT_PASSWORD", "").lower().startswith("change_me")
    if not values.get("MYSQL_ROOT_PASSWORD") or fresh_root:
        values["MYSQL_ROOT_PASSWORD"] = random_secret()
    values.setdefault("APP_DB_USER", "marketplace_app")
    values.setdefault("SESSION_COOKIE_SECURE", "0")
    values.setdefault(
        "CORS_ALLOWED_ORIGINS",
        "http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:8088,http://localhost:8088",
    )
    for key in ROTATE:
        if key == "ADMIN2_PASSWORD" and not values.get("ADMIN2_EMAIL"):
            continue
        values[key] = random_secret()

    output = []
    written = set()
    for line in lines:
        if line.strip() and not line.lstrip().startswith("#") and "=" in line:
            key = line.split("=", 1)[0].strip()
            if key in values:
                output.append(f"{key}={values[key]}")
                written.add(key)
                continue
        output.append(line)
    for key, value in values.items():
        if key not in written:
            output.append(f"{key}={value}")
    ENV_FILE.write_text("\n".join(output) + "\n", encoding="utf-8")
    print("Secretos generados en .env; no se imprimieron ni se enviaron por red.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
