# Plantilla del proyecto: Seguridad en Software

Punto de partida común para los dos casos del curso: **HealthSync** y **AI Agent Marketplace**. Trae la infraestructura base definida en Docker Compose (web, backend, base de datos, robot en C++, correo de pruebas y simulador de la API externa) y ejemplos de uso de cada pieza del stack. Los módulos de negocio de cada caso los construye el grupo.

- Enunciados y punto de partida de cada caso: [`casos/healthsync`](casos/healthsync/README.md) y [`casos/marketplace`](casos/marketplace/README.md).
- Si usted es el **grupo auditor** y recibió el ZIP de otro grupo: lea [`GUIA_AUDITOR.md`](GUIA_AUDITOR.md).
- Evidencias y recorrido de verificación del Marketplace: [`EVIDENCIAS.md`](EVIDENCIAS.md).

**Todas las piezas del stack deben conservarse en su proyecto**: frontend Vue servido por nginx, backend Flask, MySQL, robot en C++, correo y consumo de la API externa. Puede modificar, reemplazar o extender los ejemplos, pero no eliminar una pieza.

## Arquitectura

```
Navegador ──► localhost:8088 ── web (nginx + SPA Vue) ──/api──► backend (Flask + gunicorn)
                                                                  │      │       │
                                                                 db   mailpit  mock-api
                                                              (MySQL)  (correo) (API externa simulada)
                                                                  ▲
                                               worker (robot C++) ┘ vía /api/internal
```

| Servicio | Tecnología | Función |
|---|---|---|
| `web` | nginx 1.30 + Vue 3 + Bootstrap 5 | Sirve la SPA y redirige `/api` al backend. |
| `backend` | Python 3.13, Flask 3.1, gunicorn | API REST con la lógica de negocio. |
| `seed` | (misma imagen del backend) | Se ejecuta una vez al arrancar y crea el administrador y las cuentas de prueba. |
| `db` | MySQL 8.4 LTS | Base de datos. |
| `worker` | C++17 + libcurl | Robot periódico. Consulta `/api/internal/*` del backend. |
| `mailpit` | Mailpit | Captura todos los correos que envía la aplicación. No envía nada a Internet. |
| `mock-api` | Flask | Simula OpenRouter (marketplace) y datos de wearables tipo Open mHealth (HealthSync). No forma parte de su aplicación: representa un servicio de terceros. |

## Ejemplos incluidos

| Pieza | Ejemplo | Dónde |
|---|---|---|
| Base de datos | Registro, ingreso, directorio con búsqueda, consulta y edición del perfil | `backend/app/rutas_auth.py`, `rutas_generales.py` |
| API externa | Consulta al simulador desde el panel | `backend/app/rutas_generales.py`, `api_externa.py` |
| Correo | Correo de confirmación de registro | `backend/app/correo.py` |
| C++ | Robot que lista las cuentas pendientes de aprobación | `worker/src/robot.cpp`, `backend/app/rutas_internas.py` |
| Vue | Navegación, formularios, directorio, panel | `frontend/src/` |

## Requisitos

- Docker Desktop (Windows o macOS) o Docker Engine con el complemento Compose v2 (Linux).
- Unos 4 GB libres en disco (se descargan imágenes base y librerías).
- Python 3 en la máquina, solo para el script `empaquetar.py`. Si no lo tiene, vea la sección "Sin Python" al final.

Las imágenes se construyen en la máquina de cada persona, así que deberían funcionar tanto en procesadores Intel/AMD como ARM (Apple Silicon).

## Inicio rápido

```bash
# 1. Crear el archivo .env (elija su caso editando CASO)
cp .env.example .env              # Windows PowerShell: Copy-Item .env.example .env
python scripts/generar_secretos.py

# 2. Construir y levantar todo
docker compose up --build

# 3. Abrir
#    Aplicación:   http://localhost:8088
#    Correos:      http://localhost:8025
```

`AGENT_ALLOWED_MODELS` limita los modelos que se pueden publicar. La lista inicial contiene solo modelos simulados; si configura un proveedor real, defina explícitamente los modelos aprobados y revise sus precios. Las cookies de sesión usan `Secure` de forma predeterminada; consérvelo activado en despliegues HTTPS.

El servicio `seed` crea una cuenta MySQL de aplicacion con permisos DML, rota la clave root del volumen y actualiza las contrasenas de las cuentas de demostracion desde `.env`. En un volumen existente, tras confirmar que `seed` finalizo correctamente, ejecute `python scripts/finalizar_rotacion.py` y despues `docker compose up -d` para retirar de `.env` la clave bootstrap anterior.

Las claves API se muestran una sola vez en la sesion autenticada; no se envian por correo. El mensaje de aprobacion indica al usuario que las genere desde su panel.

La cuenta de administrador y la contraseña de las cuentas de prueba están en `.env`. Los correos de las cuentas de prueba de cada caso están en `casos/<caso>/README.md`.

## Resultados de pruebas funcionales del Marketplace

Resumen incorporado del informe de evidencias funcionales del equipo (noviembre de 2026). Las pruebas utilizaron el simulador local de OpenRouter; no se usaron llaves reales de proveedores externos. Las contraseñas y API keys se mantienen fuera de este README.

| Módulo | Prueba realizada | Resultado documentado |
|---|---|---|
| 1. Registro, autenticación y referidos | Se registró un desarrollador con código de referido y se esperó su aprobación automática. Se revisó el correo en Mailpit y el movimiento del referente. | La cuenta quedó activa, se recibió la notificación local y el referente obtuvo una bonificación de **US$5,00**. |
| 2. Catálogo de agentes | Se publicó **Agente Analista Financiero** a **US$0,50** por ejecución, categoría Finanzas, modelo `simulado/eco-1`; el administrador aprobó la publicación. | El agente quedó en estado aprobado y visible en el catálogo. |
| 3. Ejecución de agentes | Se invocó el agente aprobado mediante API key con un prompt de análisis financiero de prueba. | El simulador respondió; se registró el historial y se debitó **US$0,50**. El saldo observado pasó de US$15,00 a US$14,50. |
| 4. Ejecuciones programadas | Se programó el mismo agente cada 60 segundos, se observaron los ciclos del robot y luego se desactivó la programación. | Se documentaron seis ejecuciones automáticas de US$0,50 cada una (**US$3,00** en total); el historial conservó las ejecuciones y la programación se canceló después. |
| 5. Transferencias de crédito | Se transfirieron **US$2,00** desde Desarrollador Uno a la cuenta activa registrada como destino. | El saldo del emisor pasó de US$11,50 a US$9,50 y la cuenta receptora recibió US$2,00; se verificaron los movimientos de envío y recepción. |

### Datos de entrada y observaciones del informe

| Módulo | Datos usados en la evidencia |
|---|---|
| 1 | Nombre sintético `Desarrollador Prueba`; correo de laboratorio `auditoria.dev.nuevo@marketplace.tes`; tipo Desarrollador; código de referido; contraseña oculta en la captura. La aprobación automática produjo un correo local de registro y otro de aprobación. |
| 2 | Nombre `Agente Analista Financiero`; descripción `Analiza información financiera e identifica riesgos empresariales.`; categoría Finanzas; precio US$0,50; modelo `simulado/eco-1`; endpoint de prueba `https://example.test`. La revisión se completó desde Administración. |
| 3 | Prompt: `Analiza los riesgos financieros de una empresa cuyos ingresos disminuyeron un 20 % y cuyos gastos aumentaron un 15 %.` La respuesta del simulador quedó en el historial y el saldo bajó de US$15,00 a US$14,50. |
| 4 | Intervalo recurrente de 60 segundos; prompt: `Prueba automática módulo 4: generar un resumen de riesgos financieros empresariales.` Se documentaron seis ejecuciones; se canceló la programación después de capturar el resultado. |
| 5 | Origen: Desarrollador Uno. Destino de laboratorio: `auditoria.dev.nuevo@marketplace.tes`. Importe: US$2,00. Se verificaron el saldo y los movimientos de ambos usuarios. |

### Conciliación de saldo documentada

| Etapa | Movimiento | Saldo observado |
|---|---:|---:|
| Saldo inicial | — | US$10,00 |
| Módulo 1: referido aprobado | + US$5,00 | US$15,00 |
| Módulo 3: ejecución manual | − US$0,50 | US$14,50 |
| Módulo 4: seis ejecuciones programadas | − US$3,00 | US$11,50 |
| Módulo 5: transferencia enviada | − US$2,00 | US$9,50 |

El informe fuente también documenta una cuenta receptora con saldo acreditado de US$2,00. Estos resultados son los consignados en el documento de evidencias aportado; las capturas numeradas y las consultas completas permanecen en ese informe Word.

### Lecciones y conclusión

- La validación combinó interfaz, servicio de correo local, base de datos y robots; una sola pantalla no demuestra la consistencia de toda una operación.
- Se contrastaron saldos antes y después de ejecuciones y transferencias, junto con los movimientos persistidos.
- Para las programaciones se comprobó el intervalo, la actividad del robot, la conservación del historial y la cancelación posterior para evitar más cargos.
- Las pruebas documentadas muestran conectados el registro y referido, la aprobación del catálogo, la ejecución simulada, el despacho recurrente y la transferencia de crédito.

### Pantallazos de las pruebas

Las 19 figuras originales se extrajeron del informe Word y se conservan en `evidencias/pruebas/`. No se modificó el contenido de las capturas.

#### Módulo 1: registro, aprobación automática y referido

**Figura 1. Formulario de registro**

![Figura 1. Registro de desarrollador; contraseña enmascarada](evidencias/pruebas/figura-01.png)

**Figura 2. Confirmación de registro pendiente**

![Figura 2. Confirmación de cuenta pendiente](evidencias/pruebas/figura-02.png)

**Figura 3. Correos de registro y aprobación en Mailpit**

![Figura 3. Correos locales de registro y aprobación](evidencias/pruebas/figura-03.png)

**Figura 4. Cuenta activa y bonificación del referente**

![Figura 4. Panel de referidos después de la aprobación](evidencias/pruebas/figura-04.png)

#### Módulo 2: publicación y aprobación del catálogo

**Figura 5. Catálogo antes de publicar**

![Figura 5. Catálogo de agentes antes de la publicación](evidencias/pruebas/figura-05.png)

**Figura 6. Formulario del agente**

![Figura 6. Datos del agente antes de enviarlo a aprobación](evidencias/pruebas/figura-06.png)

**Figura 7. Solicitud pendiente de revisión administrativa**

![Figura 7. Panel administrativo con la solicitud](evidencias/pruebas/figura-07.png)

**Figura 8. Estado aprobado en MySQL**

![Figura 8. Consulta de agente aprobado en MySQL](evidencias/pruebas/figura-08.png)

**Figura 9. Agente aprobado y visible**

![Figura 9. Agente publicado en el catálogo](evidencias/pruebas/figura-09.png)

#### Módulo 3: ejecución autenticada

**Figura 10. Agente seleccionado y API key enmascarada**

![Figura 10. Selección del agente; la API key no es legible](evidencias/pruebas/figura-10.png)

**Figura 11. Respuesta simulada y ejecución completada**

![Figura 11. Resultado de la ejecución](evidencias/pruebas/figura-11.png)

**Figura 12. Débito de US$0,50**

![Figura 12. Saldo e historial tras la ejecución manual](evidencias/pruebas/figura-12.png)

#### Módulo 4: ejecución programada

**Figura 13. Programación recurrente**

![Figura 13. Programación del agente](evidencias/pruebas/figura-13.png)

**Figura 14. Ciclos del robot de despacho**

![Figura 14. Log local del robot worker-dispatch](evidencias/pruebas/figura-14.png)

**Figura 15. Programación cancelada e historial conservado**

![Figura 15. Programación desactivada y ejecuciones persistidas](evidencias/pruebas/figura-15.png)

#### Módulo 5: transferencia de crédito

**Figura 16. Saldo antes de transferir**

![Figura 16. Saldo inicial del emisor](evidencias/pruebas/figura-16.png)

**Figura 17. Formulario de transferencia de US$2,00**

![Figura 17. Transferencia al usuario de prueba](evidencias/pruebas/figura-17.png)

**Figura 18. Débito en el emisor**

![Figura 18. Saldo e historial del emisor](evidencias/pruebas/figura-18.png)

**Figura 19. Crédito en el destinatario**

![Figura 19. Saldo e historial del destinatario](evidencias/pruebas/figura-19.png)

Comandos útiles:

| Para | Comando |
|---|---|
| Ver los logs de un servicio | `docker compose logs -f backend` |
| Reconstruir después de cambiar código | `docker compose up --build` |
| Borrar los datos y empezar de cero | `docker compose down -v` y luego `docker compose up --build` |
| Abrir una consola de MySQL | `docker compose exec db mysql -u root -p app` |

## Estructura

```
.env.example            Variables de entorno
docker-compose.yml      Definición de todos los servicios
ENTREGA.md              Ficha que el grupo diligencia antes de entregar
GUIA_AUDITOR.md         Instrucciones para el grupo que recibe el ZIP
backend/app/
  __init__.py           Fábrica de la app y manejo de errores
  config.py             Configuración desde variables de entorno
  db.py                 Funciones de acceso a la base de datos
  seguridad.py          login_requerido, rol_requerido, usuario_actual
  rutas_auth.py         Registro, ingreso, salida
  rutas_generales.py    Salud, configuración, directorio, perfil, API externa
  rutas_internas.py     Endpoints para el robot
  correo.py             Envío de correo (a Mailpit)
  api_externa.py        Cliente HTTP
  seed.py               Datos semilla
casos/<caso>/           caso.json (roles, cuentas de prueba, API), ENUNCIADO.md, README.md
database/init/          Scripts SQL que se ejecutan al crear la base de datos
frontend/               SPA Vue 3 + configuración de nginx
worker/                 Robot en C++
mock-api/               Simulador de la API externa
scripts/                empaquetar.py
```

## Cómo extender la plantilla

**Tablas nuevas.** Cree `database/init/02-modulos.sql` (se ejecutan en orden alfabético). Esos scripts solo corren cuando el volumen de la base de datos se crea, así que después de cambiarlos ejecute `docker compose down -v`.

**Endpoints nuevos.** Cree un archivo `backend/app/rutas_<modulo>.py` con un `Blueprint` y regístrelo en `__init__.py`.

**Robots.** Agregue endpoints en `rutas_internas.py` y llámelos desde `ejecutar_ciclo()` en `worker/src/robot.cpp`. Si necesita robots con intervalos distintos (cada minuto y cada segundo), duplique el servicio `worker` en `docker-compose.yml` con otro `WORKER_INTERVAL_SECONDS`.

**Vistas.** Agregue componentes en `frontend/src/views/` y rutas en `frontend/src/router/index.js`. Para desarrollar el frontend con recarga en caliente, levante el resto con Docker y ejecute `npm install` y `npm run dev` dentro de `frontend/` (abre en `http://127.0.0.1:5173`).

**Datos semilla.** Agregue en `backend/app/seed.py` los datos que el grupo auditor necesita para probar sus módulos: saldos, agentes, métricas, citas.

## Entrega (fase 1)

1. Diligencie `ENTREGA.md`.
2. Verifique que la aplicación arranca desde cero: `docker compose down -v && docker compose up --build`.
3. Genere el ZIP: `python scripts/empaquetar.py --grupo grupo03`.
4. Suba a la plataforma el ZIP (`entregas/*.zip`) y registre la huella SHA-256 que imprime el script.

El script excluye `.env`, `node_modules`, `dist`, `.git` y los compilados.

## Problemas comunes

- **El puerto 8080, 8025 o 3306 está ocupado.** Cambie el puerto de la izquierda en la sección `ports` del servicio en `docker-compose.yml`.
- **Cambié un `.sql` y no se refleja.** Los scripts de `database/init` solo corren al crear el volumen: `docker compose down -v`.
- **El servicio `seed` falla.** Revise `docker compose logs seed`.

## Sin Python en la máquina

Puede usar el Python de Docker. En Linux, macOS o PowerShell, desde la raíz del proyecto:

```bash
docker run --rm -v "${PWD}:/p" -w /p python:3.13-slim python scripts/empaquetar.py --grupo grupo03
```
