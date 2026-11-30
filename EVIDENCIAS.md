# Evidencias y verificación funcional

Este documento separa lo comprobado con los servicios levantados de los recorridos funcionales que aún requieren una sesión de usuario. No se incluyen capturas inventadas.

## Comprobaciones ejecutadas aquí

- Docker Compose construyó las imágenes y dejó `backend` healthy; la ejecución de `seed` finalizó correctamente.
- `/api/salud`: HTTP 200.
- `/api/agentes`: responde con el agente de demostración (1 agente visible).
- `/marketplace`: HTTP 200 desde nginx.
- `/api/ejecuciones` sin sesión: HTTP 401.
- `POST /api/ejecuciones` con key ausente, programación, transferencia y revisión administrativa sin sesión: HTTP 401 en los cuatro casos.
- `/api/internal/despachar` sin token: HTTP 401.
- Worker `worker-dispatch`: ciclos cada segundo y endpoint interno HTTP 200 tras aplicar migraciones al volumen existente.
- `python -m compileall -q backend/app` y `git diff --check`: correctos.
- La suite unitaria local aún no se ejecuta completa porque Flask falta en el Python del host; la prueba anterior pasó 2 tests API key y falló al importar `test_referidos`. Ejecutarla dentro del contenedor backend.
- Flujo autenticado de catálogo: publicación como `dev1`, aprobación administrativa y agente QA visible.
- Ejecución con API key: respuesta del agente simulado, costo debitado de 0.10 USD y registro en historial.
- Transferencia: `dev1` envió 0.25 USD a `dev2`; respuesta satisfactoria y saldo receptor consultado en 10.25 USD.
- La primera prueba de programación condicional reveló un fallo al consultar filas afectadas. Se corrigió usando `rowcount` del cursor; falta reconstruir y comprobar el despacho de las tareas pendientes.

## Revisión de seguridad

- Hallazgo frontend: el log mostraba `chown("/var/cache/nginx/client_temp", 101) failed (1: Operation not permitted)` por `cap_drop: [ALL]`. Se añadió al servicio `web` únicamente `CHOWN`, `SETUID` y `SETGID`, conservando el resto de capacidades retiradas; el rebuild quedó aplicado.
- Comprobación posterior: `docker compose ps web` mostró `Up 3 minutes`, publicado en `127.0.0.1:8088`; `docker compose logs --since=1m --tail=30 web` no devolvió errores. Frontend estable a esa hora. Falta confirmar visualmente la SPA y ejecutar los recorridos funcionales.

- `python -m compileall -q app tests`: correcto (29-11-2026).
- `python -m unittest discover -s tests -p test_claves_api.py -v`: 2 pruebas pasaron; comprobaron generación de claves diferentes y que la base almacena solo su huella SHA-256.
- La configuración ahora rechaza URL HTTP para APIs externas y solo permite HTTP para el simulador local definido en `casos/marketplace/caso.json`; la prueba correspondiente está añadida, pero requiere Flask para ejecutarse.
- `npm.cmd audit --json` en `frontend`: 0 vulnerabilidades conocidas (0 informativas, bajas, moderadas, altas o críticas; 113 paquetes resueltos; 29-11-2026).
- `python -m unittest discover -s tests -v`: 2 pruebas pasaron; `test_referidos` y `test_security` no se pudieron importar porque Flask no está instalado en el Python del host. Resultado incompleto; repetir en entorno con dependencias instaladas.
- `docker compose config --quiet`: no se pudo completar porque Windows denegó acceso a `C:\Users\LENOVO\.docker\config.json`. No se afirma validación del Compose corregido.
- Los resultados HTTP y flujos funcionales anteriores corresponden al contenedor previo a las últimas correcciones de seguridad; deben repetirse tras reconstruir.
- El usuario reconstruyó las imágenes y confirmó `db` healthy, `backend` healthy y todos los servicios arriba. `seed` confirmó la rotación de root; se ejecutó `python scripts/finalizar_rotacion.py` sin mostrar ni imprimir la clave, dejando `.env` con el valor nuevo únicamente.
- El arranque mostró que Gunicorn intentó crear su socket de control en `/app/.gunicorn`, incompatible con el filesystem read-only. Se deshabilitó el socket de control (no se usa `gunicornc`). El log posterior ya no muestra ese error; registra healthcheck `GET /api/salud` y despacho `POST /api/internal/despachar` con HTTP 200.
- `docker compose exec -T backend python -m unittest discover -s tests -v`: 14 pruebas aprobadas (`Ran 14 tests ... OK`). Incluye las pruebas nuevas de seguridad y criptografía de configuración.
- En `test_error_500_no_devuelve_traza` aparece una traza intencional del error simulado en stderr/log de prueba; el caso pasa porque la respuesta no devuelve detalle al cliente.

## Prueba de integración en Docker

Reconstruir y actualizar el volumen existente sin borrar cuentas ni créditos:

```powershell
docker compose up --build -d
docker compose ps
docker compose exec -T backend python -m unittest discover -s tests -v
```

Abrir `http://localhost:8088` y `http://localhost:8025`. Usar únicamente los correos de prueba y contraseñas locales definidas en `.env`; no registrar ni capturar sus valores. Las contraseñas iniciales fueron rotadas localmente y ya no deben suponerse valores predeterminados.

### Recorridos a demostrar

1. **Registro/aprobación:** registrar una cuenta nueva y aprobarla. Confirmar el correo de aprobación en Mailpit, iniciar sesión y generar la API key desde el panel (la clave no se manda por correo). Para probar el robot, registrar otra cuenta completa y revisar `docker compose logs worker`.
2. **Catálogo:** iniciar como desarrollador activo, publicar un agente y confirmar que no aparece aún en `/marketplace`; aprobarlo como administrador y comprobar que aparece en el catálogo.
3. **Ejecución:** generar/obtener una API key para la cuenta semilla activa en su Panel. Seleccionar el agente, invocarlo y confirmar respuesta, costo, historial y movimiento de crédito. El endpoint REST es `POST /api/ejecuciones` con `Authorization: Bearer <API_KEY>` y JSON `{"agente_id":1,"prompt":"Resume el valor de una buena prueba"}`.
4. **Programación:** en Marketplace seleccionar un agente, crear una tarea recurrente (mínimo 60 segundos) y otra por umbral. Consultar `docker compose logs -f worker-dispatch`, después revisar el historial. Para el umbral, transferir crédito a la cuenta y comprobar el despacho.
5. **Transferencias:** como `dev1`, transferir una cantidad menor que el saldo a `dev2@marketplace.test`; comprobar los dos saldos y los movimientos. Repetir con saldo insuficiente y confirmar HTTP 402/sin cambios.

## Capturas recomendadas

Guardar en `evidencias/` (sin mostrar claves API, contraseñas, cookies ni tokens):

- `01-registro-pendiente.png`: registro recibido o cola administrativa.
- `02-catalogo-aprobado.png`: listado mostrando el agente aprobado y su precio.
- `03-ejecucion-historial.png`: respuesta de agente e historial con costo y fecha.
- `04-programacion-despachada.png`: programación activa y nueva ejecución en el historial; acompañar con log de `worker-dispatch`.
- `05-transferencia.png`: movimiento y saldo actualizado de ambas cuentas.
- `06-mailpit-aprobacion.png`: correo de aprobación sin credenciales secretas.

No se incluyen capturas inventadas; guardar cada imagen después de reproducir el recorrido en el entorno Docker.
