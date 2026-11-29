# Ficha de entrega

> Diligencie esta ficha antes de generar el ZIP con `scripts/empaquetar.py`.
> El grupo auditor la usará para levantar y probar su aplicación.

## Datos del grupo

- **Grupo:** <!-- p. ej. grupo03 -->
- **Integrantes:** <!-- Hermes Alexander Patichoy Calpa -->
- **Caso:** <!-- healthsync | marketplace -->
- **Versión entregada:** <!-- commit o etiqueta, si usan git -->
- **Fecha:** <!-- AAAA-MM-DD -->

## Cómo levantar la aplicación

Por defecto basta con seguir `GUIA_AUDITOR.md`. Indique aquí cualquier paso adicional, o escriba "Ninguno".

## Cuentas de prueba

Todas usan la contraseña `SEED_PASSWORD` del `.env`, salvo el administrador, que usa `ADMIN_PASSWORD`. Incluya al menos dos cuentas por rol.

| Rol | Correo | Datos semilla asociados |
|---|---|---|
| admin | (valor de `ADMIN_EMAIL`) | |
| | | |
| | | |

## Estado de los módulos

| Módulo | Estado (completo / parcial / no implementado) | Observaciones |
|---|---|---|
| Marketplace - Registro y autenticación | completo | Registro, inicio de sesión y gestión de cuentas. |
| API Keys | completo | Generación, almacenamiento seguro y validación de claves. |
| Referidos y créditos | completo | Código de invitación, aprobación administrativa, bonificación única de 5 USD, saldo e historial. Prueba manual de integración y 6 pruebas unitarias satisfactorias. |
| Administración | completo | Consulta de solicitudes y aprobación o rechazo de cuentas. |

## Limitaciones conocidas

<!-- Lo que saben que no funciona o que quedó pendiente. -->
