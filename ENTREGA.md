# Ficha de entrega

> Diligencie esta ficha antes de generar el ZIP con `scripts/empaquetar.py`.
> El grupo auditor la usará para levantar y probar su aplicación.

## Datos del grupo

- **Grupo:** `grupo10`
- **Integrantes:** Camilo Andres Porras Martin, Oscar Eduardo Clavijo Alarcon, Edward Daniel Porras Martin
- **Caso:** `marketplace` (AI Agent Marketplace)
- **Versión entregada:** Fase 1 — Entrega completa
- **Fecha:** 2026-12-02

## Cómo levantar la aplicación

Basta con seguir `GUIA_AUDITOR.md` sin pasos adicionales:

1. Copiar `.env.example` a `.env` (ya trae `CASO=marketplace` y los intervalos de ambos robots C++ configurados por defecto).
2. Ejecutar `docker compose up --build`.
3. Acceder a:
   - Aplicación web: `http://localhost:8080`
   - Bandeja de correos (Mailpit): `http://localhost:8025`

Nota: por seguridad, el puerto de MySQL (`3306`) no se expone al host; para inspección directa de la base de datos use `docker compose exec db mysql -u root -p app`. Los endpoints internos (`/api/internal/*`) están bloqueados en nginx desde el exterior y solo son consumidos por los contenedores `worker-aprobacion` y `worker-despacho` en la red interna de Docker.

## Cuentas de prueba

Todas usan la contraseña `SEED_PASSWORD` del `.env` (`prueba123` por defecto), salvo el administrador, que usa `ADMIN_PASSWORD` (`admin123` por defecto).

| Rol | Correo | Estado inicial | Datos semilla asociados |
|---|---|---|---|
| `admin` | `admin@plantilla.test` (valor de `ADMIN_EMAIL`) | `activo` | Panel administrativo (`/admin`) para aprobar/rechazar cuentas y agentes. |
| `desarrollador` | `dev1@marketplace.test` | `activo` | Saldo inicial `$50.00` USD (sube a `$55.00` al aprobarse su referido por el bot). Código referido: `DEV1REF`. API Key: `mk_seed_dev1_marketplace_2026`. Propietario de 2 agentes aprobados (`Asistente Eco`, `Resumidor Pro`) y 1 pendiente (`Analizador Profundo` con `simulado/lento-1`). |
| `desarrollador` | `dev2@marketplace.test` | `activo` | Saldo inicial `$30.00` USD. Código referido: `DEV2REF`. API Key: `mk_seed_dev2_marketplace_2026`. Propietario de 1 agente aprobado (`Traductor Rápido`). |
| `empresa` | `empresa1@marketplace.test` | `activo` | Saldo inicial `$100.00` USD. Código referido: `EMP1REF`. API Key: `mk_seed_emp1_marketplace_2026`. Incluye 1 ejecución histórica, 1 programación recurrente pausada lista para activar y 1 transferencia histórica. |
| `empresa` | `empresa2@marketplace.test` | `activo` | Saldo inicial `$25.00` USD. Código referido: `EMP2REF`. API Key: `mk_seed_emp2_marketplace_2026`. |
| `desarrollador` | `pendiente.completo@marketplace.test` | `pendiente` (aprobada automáticamente por `worker-aprobacion`) | Perfil completo y referida por `DEV1REF`. El bot C++ la aprueba en su primer ciclo, genera su API Key, la envía por Mailpit y acredita `$5.00` USD a `dev1`. |
| `empresa` | `pendiente.incompleto@marketplace.test` | `pendiente` | Sin organización ni descripción de perfil. El bot C++ la omite para demostrar la aprobación/rechazo manual desde `/admin`. |

## Estado de los módulos

| Módulo | Estado (completo / parcial / no implementado) | Observaciones |
|---|---|---|
| Registro y verificación de cuentas (20%) | Completo | Registro público restringido a `desarrollador` y `empresa`, panel admin, generación de API Key (almacenada como hash SHA-256) enviada por Mailpit, rotación de API Key, programa de referidos (`+$5.00` USD atómico al aprobar) y bot de aprobación automática en C++ (`worker-aprobacion`, cada 60 s). |
| Catálogo de agentes (10%) | Completo | Publicación y edición por desarrolladores, consulta de modelos desde OpenRouter simulado (`/api/modelos`), moderación (aprobar/rechazar) por admin, búsqueda/filtro público solo de agentes aprobados y validación de URL pública en `endpoint_prueba`. |
| Ejecución de agentes (30%) | Completo | Autenticación obligatoria por `X-API-Key` o `Authorization: Bearer`, consumo de `/chat/completions` en OpenRouter simulado (o real configurando `.env`), reserva atómica de saldo (`FOR UPDATE`) con reembolso automático si falla el proveedor e historial privado por usuario. |
| Ejecuciones programadas (30%) | Completo | Creación, pausa/activación y eliminación de programaciones recurrentes (por intervalo >= 60 s) y condicionales (`saldo > umbral` con cooldown >= 60 s), despachadas por el robot C++ (`worker-despacho`, cada 1 s) con bloqueo de concurrencia `en_ejecucion`. |
| Transferencias de crédito (10%) | Completo | Transferencias en USD con aritmética `Decimal` entre cuentas activas, bloqueo ordenado (`ORDER BY id ASC FOR UPDATE`) para evitar deadlocks/doble gasto, historial de transferencias y libro contable (`movimientos_saldo`). |

## Limitaciones conocidas

- El rate limiting en login y registro se mantiene en memoria por proceso de `gunicorn` (no distribuido en Redis); es suficiente para despliegue single-host con Docker Compose.
- `SESSION_COOKIE_SECURE` viene en `false` por defecto porque el entorno local de evaluación opera sobre HTTP (`http://localhost:8080`); puede activarse mediante `SESSION_COOKIE_SECURE=true` detrás de un proxy TLS.
- El campo `endpoint_prueba` de cada agente se valida como URL pública y se conserva como metadato de referencia; el servidor no realiza peticiones arbitrarias hacia él (todas las invocaciones de modelos se enrutan exclusivamente a `EXTERNAL_API_BASE_URL`).
- La aplicación utiliza por defecto el simulador local de OpenRouter (`mock-api`) para que no se requieran llaves reales ni costos durante la auditoría.
