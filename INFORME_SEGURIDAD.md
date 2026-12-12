# Informe de remediaciones, escaneos y mapeo de cumplimiento

**Proyecto:** Marketplace-Luis  
**Fecha:** 29 de noviembre de 2026  
**Alcance:** revisión de la copia local del proyecto. No se probaron equipos ni servicios de terceros, no se usaron llaves externas reales ni datos personales reales. Las integraciones externas se mantienen en el simulador local.

## 1. Resumen ejecutivo

Se implementaron correcciones en autenticación y sesión, control de solicitudes entre sitios, permisos de base de datos, validación de configuración, protección frente a SSRF, exposición de errores, limitación de intentos de autenticación y endurecimiento de contenedores y servidor web.

La auditoría también evalúa confidencialidad, integridad y disponibilidad, mínimo privilegio, defensa en profundidad y gestión del riesgo durante todo el ciclo de vida. Se inventariaron las credenciales, datos de cuentas, créditos, prompts/resultados y registros. La contraseña y API key se tratan de forma distinta: las contraseñas se almacenan con hash lento scrypt; las API keys de alta entropía se almacenan con SHA-256 para poder buscarlas sin conservar el secreto. Un hash no es cifrado reversible.

La revisión estática de Python terminó sin errores de sintaxis. `npm audit` reportó cero vulnerabilidades conocidas para las 113 dependencias resueltas del frontend. Después del rebuild, el usuario confirmó `db` y `backend` saludables, workers en ejecución, rotación root terminada y **14 pruebas unitarias aprobadas** dentro del contenedor. El warning inicial de Gunicorn por su socket de control en filesystem read-only fue corregido al deshabilitar el socket que no se usa; los logs posteriores no muestran el error y registran healthcheck y despacho HTTP 200.

Este documento registra hallazgos identificados en la revisión actual. No se encontró en el repositorio el informe de hallazgos de la fase 2; cuando esté disponible se debe cotejar punto por punto para confirmar cobertura completa.

## 2. Remediaciones

| Hallazgo / riesgo | Cambio aplicado y motivo | Verificación y estado |
|---|---|---|
| Claves de aplicación o del worker ausentes, débiles o de ejemplo | La configuración ahora exige `SECRET_KEY` y `WORKER_TOKEN` aleatorios de 32 caracteres o más y rechaza marcadores comunes. Se agregaron scripts locales para generar secretos y finalizar la rotación de la contraseña root. Evita arrancar con secretos predecibles. | Revisado en `backend/app/config.py`; Python compileall pasó. La rotación efectiva de root requiere reconstrucción/arranque y confirmar el log de `seed`. |
| Backend conectado como root de MySQL | Se separó `parametros_db_seed()` para bootstrap y el backend usa usuario dedicado `marketplace_app`; el seed concede permisos DML limitados. Reduce el impacto de una inyección o compromiso de la aplicación. | Compose y seed revisados en el código. Falta confirmar grants en la base después del rebuild. |
| CSRF en acciones autenticadas | Se exige `X-CSRF-Token` para operaciones mutables de sesión; el token se devuelve en el perfil y el cliente lo envía en mutaciones. Excepciones limitadas a rutas públicas, API key Bearer y endpoints internos con token propio. | Prueba añadida que espera 403 sin token; pendiente correr dentro del contenedor con dependencias instaladas. |
| Cookie de sesión accesible por JavaScript y duración excesiva | Cookie `HttpOnly`, `SameSite=Lax`, sesión máxima de 12 horas; limpieza de sesión al iniciar sesión; el cliente ya no inspecciona la cookie. `Secure` se configura para despliegue HTTPS. | Configuración y flujo inspeccionados; falta prueba dinámica en el contenedor actualizado. En HTTP local `SESSION_COOKIE_SECURE=0`; debe ponerse en `1` bajo HTTPS. |
| CORS permisivo | Se limita `Access-Control-Allow-Origin` a `CORS_ALLOWED_ORIGINS` explícitos, con `Vary: Origin`; no hay comodín. | La prueba de origen no autorizado pasó en la suite de 14 pruebas. |
| Endpoint de prueba con URL controlada por usuario (SSRF) | Se retiró la URL arbitraria recibida por query string; la invocación de prueba usa el simulador/configuración fija. Endpoints publicados deben usar HTTPS. Evita que el servidor acceda a destinos internos elegidos por el usuario. | Revisión estática del endpoint y cliente; prueba DAST del build nuevo pendiente. |
| Filtración de claves en correo de bienvenida | Los correos ya no contienen la API key; informan al usuario que la consulte/genere desde su panel. Se evita conservar credenciales en buzones. | Rutas de aprobación revisadas. Mensajes antiguos ya capturados por Mailpit podrían conservar claves de pruebas: limpiar Mailpit y revocar claves antiguas antes de distribuir la entrega. |
| Rol o estado de sesión obsoleto tras cambio administrativo | Cada petición autenticada vuelve a cargar estado y rol de la cuenta; se invalida sesión si se desactiva. Las rutas de marketplace restringen acceso por rol. | Revisión de middleware/rutas; pruebas dinámicas pendientes. |
| Detalles internos en errores 500 | La traza se registra solo en servidor y el cliente recibe un error genérico. Respuestas API incluyen `Cache-Control: no-store`. | La prueba unitaria de respuesta genérica pasó en la suite de 14 pruebas. |
| Fuerza bruta y exposición de servicios locales | Nginx limita solicitudes de ingreso y registro; puertos de DB, web y Mailpit enlazados a loopback. Contenedores corren sin root, con capacidades retiradas y filesystem de solo lectura donde aplica. Se deshabilitó el socket de control Gunicorn, no utilizado, para que no intente escribir en `/app/.gunicorn`. | `db`/`backend` healthy y workers activos según `docker compose ps`. Falta confirmar en logs que desapareció el error del socket tras aplicar la configuración actualizada. |
| Transporte a API externa configurable sin TLS | La configuración exige HTTPS para cualquier destino externo; HTTP solo se permite si coincide exactamente con la URL del simulador local del caso. Requests mantiene validación TLS predeterminada. Evita enviar prompts/credenciales mediante HTTP accidental. | Validación implementada en `backend/app/config.py`; prueba unitaria añadida. La suite completa está pendiente de ejecutar con Flask. |
| Dependencias del frontend con vulnerabilidades conocidas | Auditoría SCA con `npm audit`; no reportó vulnerabilidades en la resolución actual. | Ejecutado el 29-11-2026: 0 info, 0 low, 0 moderate, 0 high, 0 critical (113 dependencias). No cubre dependencias Python ni imágenes base. |

## 3. Escaneos y resultados

| Tipo / herramienta | Resultado | Alcance y limitación |
|---|---|---|
| Análisis estático básico: `python -m compileall -q app tests` | **Aprobado**, sin errores de compilación. | Sintaxis, no análisis profundo de flujo ni vulnerabilidades. |
| SCA: `npm audit --json` | **0 vulnerabilidades conocidas**; 113 dependencias resueltas. | Solo frontend/paquetes npm; dependiente del registro y avisos disponibles al momento del escaneo. |
| Pruebas unitarias: `docker compose exec -T backend python -m unittest discover -s tests -v` | **14 pruebas aprobadas** (`Ran 14 tests ... OK`), incluyendo API keys, referidos, HTTPS externo, cookie/CORS, CSRF y 500 genérico. | El traceback de `test_error_500_no_devuelve_traza` es deliberado: prueba logging interno y que el cuerpo HTTP no expone el error. No es fallo de la suite. |
| Pruebas HTTP/Dynamic | Servicios reconstruidos y saludables según `docker compose ps`; logs posteriores sin error Gunicorn; healthcheck y despachador HTTP 200; suite unitaria en contenedor aprobada. | Falta ejecutar/registrar recorridos funcionales autenticados y comprobaciones dinámicas seguras descritas en `EVIDENCIAS.md`. |
| SCA Python e imágenes | Pendiente. | Ejecutar `pip-audit` (o herramienta equivalente) contra `backend/requirements.txt` e imagen construida; registrar versiones, fecha y salida. |

Las pruebas unitarias nuevas en `backend/tests/test_security.py` cubren rechazo de secretos de ejemplo, atributos de cookie, CSRF, CORS, HTTPS para servicios externos y respuesta de error genérica. Las 14 pruebas se ejecutaron dentro del contenedor y terminaron en `OK`.

## 4. Fundamentos de seguridad y criptografía aplicada

| Activo / dato | Clasificación y objetivo | Control aplicado | Límite o acción operativa |
|---|---|---|---|
| Contraseñas de cuentas | Secreto de autenticación; confidencialidad | `scrypt` mediante Werkzeug, comparación segura y migración de hashes heredados al autenticar correctamente. Las cuentas semilla usan hashes scrypt. | La compatibilidad de autenticación MD5 se conserva solo para cuentas antiguas y migra el hash al primer ingreso válido. Forzar cambio de credencial si hay sospecha de exposición. |
| API keys y token interno | Secretos portadores; confidencialidad e integridad | Generación CSPRNG; base de datos almacena solo SHA-256 de API key de alta entropía; token interno se compara en tiempo constante. La clave se muestra una vez y no se envía por correo. | Revocar claves de prueba antiguas y nunca incluirlas en capturas, logs o repositorio. El secreto de worker vive en `.env` y debe rotarse. |
| Cookie y token CSRF | Credenciales temporales de sesión | Cookie `HttpOnly`, `SameSite=Lax`, vigencia de 12 horas; token CSRF aleatorio y comparación constante. `Secure` se activa en despliegue HTTPS. | Para exposición fuera de localhost, poner `SESSION_COOKIE_SECURE=1` y terminar TLS en el proxy. HTTP local no protege el tráfico frente a observadores de la red. |
| `SECRET_KEY`, DB y credenciales semilla | Secretos de configuración | Valores fuertes obligatorios, generación local, `.env` ignorado por Git, backend con usuario DB DML de privilegio mínimo y root reservado al seed. | `.env` no está cifrado: restringir permisos del archivo, no adjuntarlo ni incluirlo en ZIP; usar un gestor de secretos en despliegue real. Confirmar rotación de root con logs sin valores secretos. |
| Nombre, correo, saldo y movimientos | Datos personales y financieros internos; confidencialidad e integridad | Consultas parametrizadas, controles por rol y dueño, base de datos no expuesta públicamente, historial de transacciones. | No hay cifrado a nivel de campo ni cifrado del volumen configurado por la aplicación. En esta entrega local depende de permisos/seguridad del host; para producción, cifrar discos/backups y evaluar cifrado de campos conforme a modelo de amenazas. |
| Prompt y resultado de agente | Posible contenido confidencial del usuario | Integración por defecto usa simulador local; URL externa requiere HTTPS; límites de tamaño y acceso autenticado. | No enviar información personal/confidencial a modelos externos sin consentimiento, minimización y política de retención. Evitar guardar prompts completos si no son necesarios. |
| Tráfico entre contenedores y correo de prueba | Datos de aplicación en red Docker local | Servicios sin exposición pública, puertos publicados ligados a loopback; Mailpit es únicamente simulador local. | La red interna Docker y SMTP a Mailpit no usan TLS en esta configuración local. No reutilizar para producción ni conectar a SMTP real sin TLS y autenticación protegida. |

### Controles del ciclo de vida del software (SSDLC)

| Etapa | Práctica aplicada / evidencia | Criterio de salida pendiente o recomendado |
|---|---|---|
| Requisitos y planificación | Alcance escrito como auditoría de copia local; manejo de datos sintéticos y prohibición de llaves reales. Identificación de secretos, PII y saldo como activos. | Adjuntar hallazgos originales de fase 2 y aceptación del riesgo residual por el equipo/docente. |
| Diseño | Principio de mínimo privilegio (roles, DB dedicada), modelo de amenazas de sesión/API/worker/SSRF; límites de confianza entre navegador, backend, DB y API externa. | Mantener diagrama de flujo de datos y decidir retención/cifrado para producción. |
| Implementación | Validación de entrada, SQL parametrizado, hash scrypt, hash de API keys de alta entropía, HTTPS externo, CSRF/CORS, errores genéricos y secretos fuera del código. | Revisión de cambios y análisis SAST más profundo (Bandit/Semgrep) pendiente; mantener el control de dependencias. |
| Verificación | `compileall`, `npm audit`, pruebas unitarias añadidas; se documentan resultados parciales y no se ocultan fallos de entorno. | Ejecutar suite completa, SAST, SCA Python e imagen, pruebas DAST contra build reconstruido y guardar capturas sanitizadas. |
| Entrega y despliegue | Contenedores no-root, cap-drop, filesystem read-only, puertos locales y configuración desde `.env`. | Validar Compose/build; `SESSION_COOKIE_SECURE=1` con HTTPS; verificar rotación root y retirar secretos de bootstrap. |
| Operación y mantenimiento | Logs del servidor sin respuestas 500 detalladas; trabajadores autenticados; rotación disponible. | Procedimiento de respuesta/revocación, revisión periódica de dependencias, respaldos cifrados, borrado de datos de prueba y revisión de logs. |

## 5. Matriz de mapeo

Mapeo orientativo de controles con los marcos solicitados. Los números PCI se muestran como analogía de control; no constituyen evaluación PCI ni afirmación de alcance o certificación.

| Corrección | OWASP | ISO/IEC 27001/27002:2022 (controles relacionados) | PCI DSS 4.0.1 (referencia orientativa) | NIST CSF 2.0 |
|---|---|---|---|---|
| Gestión de secretos, cuenta DB de mínimo privilegio, rotación | Top 10 A02 (Security Misconfiguration), A07 (Identification and Authentication Failures); API Top 10 API1/API5 | 5.15 Control de acceso; 5.17 Información de autenticación; 8.2 Derechos de acceso privilegiado; 8.9 Gestión de configuración; 8.24 Uso de criptografía | Req. 3, 7 y 8 | PR.AA, PR.DS, PR.PS |
| CSRF, CORS restringido, cookie segura, invalidación de sesión y verificación de rol por solicitud | Top 10 A01 (Broken Access Control), A07; API1 (BOLA), API5 (BFLA), API2 (Broken Authentication) | 5.15–5.18; 8.5 Autenticación segura; 8.3 Restricción de acceso | Req. 7 y 8 | PR.AA |
| Eliminación de URL arbitraria y destinos de prueba fijos | Top 10 A01 (Broken Access Control), por el acceso a destinos no autorizados; API7 (Server Side Request Forgery) | 8.26 Requisitos de seguridad de aplicaciones; 8.28 Codificación segura; 8.20 Seguridad de redes | Req. 6 | PR.PS, DE.CM |
| Respuestas 500 genéricas y no-cache para API | Top 10 A02 (Security Misconfiguration), API8 (Security Misconfiguration) | 8.15 Registro de eventos; 8.16 Actividades de monitoreo; 8.26 | Req. 10 | DE.CM, RS.AN |
| Límites de registro/ingreso, contraseña mínima y errores de autenticación controlados | Top 10 A07; API4 (Unrestricted Resource Consumption) | 5.17; 8.5; 8.16 | Req. 8, 10 y 11 | PR.AA, DE.CM |
| Contenedores no-root, capabilities retiradas, solo lectura y puertos en loopback | Top 10 A02; API8 | 8.9 Gestión de configuración; 8.20 Seguridad de redes; 8.22 Segmentación de redes | Req. 2, 6 y 7 | PR.PS, PR.IR |
| Auditoría npm y actualización controlada de dependencias | Top 10 A03 (Software Supply Chain Failures); API10 (Unsafe Consumption of APIs) | 8.8 Gestión de vulnerabilidades técnicas; 8.25 Ciclo de vida de desarrollo seguro | Req. 6 y 11 | ID.RA, PR.PS |
| Hash lento para contraseñas, hash de API keys aleatorias, secretos fuera de Git y HTTPS obligatorio para API externa | Top 10 A02/A07; API2 (Broken Authentication), API8 | 5.17 Información de autenticación; 8.24 Uso de criptografía; 8.26 Seguridad de aplicaciones | Req. 3, 4 y 8 | PR.AA, PR.DS |

Referencias oficiales: [OWASP Top 10](https://owasp.org/www-project-top-ten/), [OWASP API Security Top 10 2023](https://owasp.org/API-Security/editions/2023/en/0x11-t10/), [ISO/IEC 27001:2022](https://www.iso.org/standard/27001), [ISO/IEC 27002:2022](https://www.iso.org/standard/75652.html), [NIST CSF 2.0](https://www.nist.gov/cyberframework), [PCI SSC Document Library](https://www.pcisecuritystandards.org/document_library/).

## 6. Alcance PCI y declaración

El proyecto implementa créditos internos y en esta revisión no se conectó a procesamiento de tarjetas ni se manejaron datos de titulares de tarjeta. Por ello este informe no declara cumplimiento PCI DSS. La aplicabilidad depende de que el entorno almacene, procese o transmita datos de tarjeta, o pueda afectar el entorno de datos de titulares. La tabla PCI sirve únicamente como referencia académica de controles.

Este mapeo tampoco equivale a certificación ISO/IEC 27001 ni a una evaluación formal de conformidad OWASP/NIST. La cobertura indicada vincula la corrección técnica con objetivos relacionados; el cumplimiento exige evidencia organizacional y validación independiente.

## 7. Pendientes para cerrar evidencia de auditoría

1. Se reconstruyó el backend con el cambio de Gunicorn y los logs posteriores ya no muestran el error de `/app/.gunicorn`.
2. La rotación root fue confirmada por `seed` y finalizada en `.env`. No compartir el contenido de `.env` ni capturas que revelen secretos.
3. La suite en contenedor terminó con 14 pruebas aprobadas.
4. Completar recorridos autenticados de catálogo, ejecución, programación y transferencia; guardar capturas de éxito y casos negativos con correos/datos sintéticos. Verificar dinámicamente cookie HttpOnly/SameSite, autorización por rol y rate limit de login contra `http://127.0.0.1:8088`. Las comprobaciones unitarias de CSRF/CORS/error 500 ya pasaron.
5. Ejecutar auditoría Python e imagen Docker y añadir resultados a esta tabla.
6. Vaciar mensajes históricos de Mailpit y revocar las API keys de prueba anteriores antes de compartir la entrega.
7. Incorporar y cotejar el informe de hallazgos de fase 2 cuando esté disponible.

## 8. Evidencias adjuntas

Los comandos reproducibles y capturas locales se documentan en [EVIDENCIAS.md](EVIDENCIAS.md). No se incluyen secretos, tokens ni datos personales reales.
