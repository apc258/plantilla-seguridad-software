
# Ficha de entrega

> Diligencie esta ficha antes de generar el ZIP con scripts/empaquetar.py.
> El grupo auditor la usará para levantar y probar su aplicación.

## Datos del grupo

- **Grupo:** LUIHER.
- **Integrantes:** Luis Eduardo Gonzales y Hermes Alexander Patichoy Calpa.
- **Caso:** `marketplace`.
- **Proyecto:** AI Agent Marketplace.
- **Rama de trabajo:** Desarrollo.
- **Fecha de actualización:** 2026-12-12.

## Cómo levantar la aplicación

Seguir las instrucciones establecidas en GUIA_AUDITOR.md.

Desde la raíz del proyecto ejecutar:

    docker compose up -d --build

Después ejecutar:

    docker compose ps

Verificar el estado de los servicios:

    docker compose ps -a

Servicios de acceso:

- Marketplace: http://localhost:8088
- Mailpit: http://localhost:8025

La inicialización de una base de datos nueva utiliza los scripts:

- database/init/01-esquema-base.sql
- database/init/02-claves-api.sql
- database/init/03-referidos-creditos.sql
- database/init/04-catalogo-agentes.sql
- database/init/05-ejecuciones-programacion.sql
- database/init/06-seguridad-marketplace.sql

Para bases de datos existentes, revisar y aplicar las migraciones pendientes sin eliminar los volúmenes ni perder información.

## Cuentas de prueba

Las credenciales de las cuentas semilla se configuran mediante las variables SEED_PASSWORD y ADMIN_PASSWORD del archivo .env.

Las cuentas registradas manualmente utilizan la contraseña definida durante su registro.

| Rol | Correo | Uso |
|---|---|---|
| Administrador | `admin@plantilla.test` | Aprobar/rechazar solicitudes de cuenta y agentes |
| Administrador | `admin2@plantilla.test` | Segunda cuenta administradora semilla |
| Desarrollador | `dev1@marketplace.test` | Publicar agentes y probar el catálogo |
| Desarrollador | `dev2@marketplace.test` | Segundo perfil desarrollador |
| Empresa | `empresa1@marketplace.test` | Ejecutar agentes, programar tareas y transferir saldo |
| Empresa | `empresa2@marketplace.test` | Cuenta receptora y segundo perfil empresa |

Las cuentas Administrador usan `ADMIN_PASSWORD`; y las cuentas de desarrollador/empresa usan `SEED_PASSWORD` como contraseña predeterminada.

No se incluyen contraseñas, tokens internos ni claves API secretas en esta documentación.

## Estado de los módulos

| Módulo o componente | Estado | Observaciones |
|---|---|---|
| Módulo 1 - Registro y autenticación | completo | Registro, inicio de sesión, gestión de cuentas y validación de roles. |
| API Keys | completo | Generación, almacenamiento mediante hash y validación de claves. |
| Referidos y créditos | completo | Código de invitación, bonificación única de 5 USD, saldo e historial. |
| Administración | completo | Consulta, aprobación y rechazo de solicitudes. |
| Robot C++ | completo | Consulta periódica y aprobación automática de perfiles que cumplen los criterios básicos. |
| Notificaciones | completo | Confirmación de registro y aprobación mediante Mailpit. |
| Seguridad del robot | completo | Autenticación interna, comparación segura del token y fortalecimiento del ejecutable. |
| Módulo 2 - Catálogo de agentes | implementado; falta validar en Docker | Publicación por desarrolladores, revisión administrativa y catálogo solo aprobado. |
| Módulo 3 - Ejecución de agentes | implementado; falta validar en Docker | API key Bearer, OpenRouter simulado, débito, movimiento e historial. |
| Módulo 4 - Ejecuciones programadas | implementado; falta validar en Docker | Recurrente o por umbral de saldo; worker C++ de despacho cada segundo. |
| Módulo 5 - Transferencias de crédito | implementado; falta validar en Docker | Transferencia entre cuentas activas con comprobación de saldo y movimientos emparejados. |

## Módulo 1 - Implementación técnica

### Registro y autenticación

- Registro de desarrolladores y empresas.
- Validación de cuentas y roles.
- Almacenamiento de contraseñas mediante scrypt.
- Migración de hashes PBKDF2 a scrypt al iniciar sesión; hashes MD5 rechazados y requieren restablecimiento administrativo.
- Control de acceso según el estado de la cuenta.
- Protección de login contra formularios cruzados y bloqueo temporal por cuenta tras cinco fallos.
- Revocación de sesión en servidor al cerrar sesión.

### Gestión de API Keys

- Generación de claves mediante mecanismos aleatorios.
- Almacenamiento mediante hash.
- Visualización de la clave al momento de su generación.
- Reemplazo de claves anteriores.
- Notificación por correo sin incluir la clave secreta en el flujo actualizado.

### Programa de referidos

- Generación de códigos personales de invitación.
- Validación del código de referido.
- Asociación entre el referidor y la cuenta invitada.
- Bonificación de 5 USD por cada referido aprobado.
- Prevención de bonificaciones duplicadas.
- Consulta del saldo y del historial de movimientos.

### Robot de aprobación automática

Robot desarrollado en C++17 e integrado con el backend Flask mediante libcurl.

- Ejecución periódica cada 60 segundos en el entorno probado.
- Consulta de cuentas pendientes.
- Validación de criterios básicos del perfil.
- Aprobación automática de cuentas elegibles.
- Acreditación de bonificaciones.
- Notificación mediante Mailpit.
- Registro de resultados de ejecución.
- Prevención de aprobaciones repetidas.

### Controles de seguridad

- Autenticación mediante X-Internal-Token.
- Comparación del token mediante hmac.compare_digest.
- Consultas SQL parametrizadas.
- Bloqueo de registros mediante SELECT FOR UPDATE.
- Confirmación y reversión de transacciones.
- Identificador único para cada bonificación.
- Stack Protector.
- Position Independent Executable (PIE).
- RELRO completo.
- Pila no ejecutable.
- Fortify Source configurado en el Makefile.
- Advertencias del compilador habilitadas.

## Resultados funcionales previos a la remediación

Los siguientes resultados corresponden a recorridos de laboratorio anteriores a las correcciones descritas en `INFORME_SEGURIDAD.md`; no representan una repetición posterior al parche.
| Prueba | Resultado |
|---|---|
| Registro de desarrollador | Satisfactorio |
| Aprobación manual | Satisfactorio |
| Aprobación automática mediante robot | Satisfactorio |
| Bonificación por aprobación manual | 5 USD |
| Bonificación por aprobación automática | 5 USD |
| Saldo acumulado | 10 USD |
| Usuarios referidos activos | 2 |
| Movimientos de crédito | 2 |
| Consistencia entre MySQL y frontend | Satisfactorio |
| Persistencia del saldo tras reiniciar el robot | Satisfactorio |
| Notificación automática en Mailpit | Satisfactorio |
| Solicitud interna sin token | HTTP 401 |
| Solicitud interna con token incorrecto | HTTP 401 |
| Solicitud de aprobación repetida | HTTP 409 |
| Pruebas unitarias de API Keys | 2 casos históricos; repetir tras la remediación |
| Pruebas unitarias de referidos | La auditoría registró 1 fallo de 18 pruebas totales; repetir tras corregirlo |
| Verificaciones adicionales de autorización | Históricas; no revalidadas tras la remediación |

La auditoría posterior encontró discrepancias en el conteo y al menos una prueba fallida; ver el estado de validación actualizado a continuación.

## Validación de la remediación (12 de diciembre de 2026)

- `python -m compileall -q backend/app backend/tests`: ver resultado final en `EVIDENCIAS.md`.
- Bandit SAST: ver resultado final en `EVIDENCIAS.md`.
- `npm.cmd audit --json` desde `frontend`: 0 vulnerabilidades conocidas en 113 paquetes.
- La suite backend se ejecutó con las dependencias instaladas en `.venv` y dentro de Docker: 28 pruebas aprobadas en cada entorno. No equivale a DAST ni valida todos los flujos de negocio integrados.
- El build completo de Compose y el rebuild de backend terminaron correctamente. En ejecución, web y `/api/salud` respondieron HTTP 200; login y perfil autenticado respondieron 200, logout 200 y la reutilización de la sesión cerrada 401. La base confirmó la migración 06 y permisos DML limitados para `marketplace_app`. Una recreación tuvo un error transitorio del daemon; se inició el contenedor nuevo y la comprobación final mostró backend healthy.
- ZAP y Trivy no generaron resultados porque las descargas de imágenes/base fallaron. `pip-audit` revisó 14 dependencias Python y no reportó vulnerabilidades. Por tanto, DAST, SCA de imágenes y los recorridos integrados de débito/reembolso y programación permanecen pendientes. El informe original registró 18 pruebas y una fallida; actualmente pasan 28.

## Reproducción de pruebas unitarias

Ejecutar desde la raíz del proyecto:

    docker compose exec -T backend python -m unittest discover -s tests -v

## Verificación del robot

    docker compose logs --tail=20 worker

## Verificación de las protecciones del ejecutable

    docker compose exec -T worker readelf -h /src/robot
    docker compose exec -T worker readelf -lW /src/robot
    docker compose exec -T worker readelf -d /src/robot
    docker compose exec -T worker readelf -sW /src/robot

## Limitaciones conocidas

- La aplicación se ejecuta en un entorno académico local.
- Mailpit se utiliza como servidor de correo de pruebas.
- Las bonificaciones corresponden a créditos internos simulados.
- La aprobación automática verifica criterios básicos del perfil, no la identidad real del usuario.
- Se deben confirmar las cuentas de prueba de empresa y el segundo administrador.
- Se deben revocar las credenciales y API keys antiguas distribuidas o expuestas en artefactos de prueba.
- Los módulos 2 a 5 se añadieron y requieren ejecución de extremo a extremo con Docker para cerrar la validación de entrega.
- Las migraciones de seguridad nuevas y los recorridos posteriores al parche requieren rebuild con Docker y validación de la base existente; no borrar volúmenes.
- Consultar `EVIDENCIAS.md` para pasos de verificación y capturas sugeridas.

## Control de versiones

Los cambios se desarrollan en la rama Desarrollo, conservando la rama main como referencia del proyecto.

Cada módulo contará con su respectivo respaldo en GitHub, evidencias de funcionamiento y documentación técnica.
