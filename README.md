# AI Agent Marketplace — Seguridad en Software (Grupo 10)

Plataforma web para publicación, descubrimiento, ejecución vía API Key, programación automatizada y transferencias de crédito en USD para agentes de inteligencia artificial, construida con enfoque de **seguridad desde el diseño**.

- **Integrantes:** Camilo Andres Porras Martin, Oscar Eduardo Clavijo Alarcon, Edward Daniel Porras Martin
- **Caso:** `marketplace` ([casos/marketplace/ENUNCIADO.md](casos/marketplace/ENUNCIADO.md))
- **Ficha de entrega:** [ENTREGA.md](ENTREGA.md)
- **Guía de auditoría:** [GUIA_AUDITOR.md](GUIA_AUDITOR.md)

## Arquitectura

```text
Navegador ──► localhost:8080 ── web (nginx + SPA Vue 3 / Bootstrap 5) ──/api──► backend (Flask + gunicorn)
                                       │                                            │      │       │
                          (bloquea /api/internal)                                  db   mailpit  mock-api
                                                                                (MySQL) (correo) (OpenRouter sim.)
                                                                                    ▲
                                     worker-aprobacion (C++ cada 60 s) ─────────────┤ vía /api/internal
                                     worker-despacho   (C++ cada 1 s)  ─────────────┘
```

| Servicio | Tecnología | Función |
|---|---|---|
| `web` | nginx 1.30 + Vue 3 + Bootstrap 5 | Sirve la SPA con cabeceras de seguridad (CSP, `X-Frame-Options`, `nosniff`), bloquea `/api/internal/` al exterior y redirige `/api` al backend. |
| `backend` | Python 3.13 + Flask 3.1 + gunicorn | API REST modular con usuario no-root (`appuser`), consultas parametrizadas y transacciones atómicas (`FOR UPDATE`). |
| `seed` | Python 3.13 | Crea datos semilla idempotentes (cuentas, saldos, agentes, ejecución, programación y transferencia). |
| `db` | MySQL 8.4 LTS | Base de datos accesible únicamente dentro de la red interna Docker (sin puerto `3306` expuesto al host). |
| `worker-aprobacion` | C++17 + libcurl (`workeruser`) | Aprueba cada 60 s cuentas pendientes con perfil completo, genera API Key, bonifica referidos (`+$5.00 USD`) y dispara correo por Mailpit. |
| `worker-despacho` | C++17 + libcurl (`workeruser`) | Despacha cada 1 s ejecuciones programadas recurrentes y condicionales (`saldo > umbral`) con control de concurrencia y cooldown. |
| `mailpit` | Mailpit | Captura todos los correos enviados en `http://localhost:8025`. |
| `mock-api` | Flask | Simulador local compatible con OpenRouter (`/models`, `/chat/completions`). |

## Inicio rápido

```bash
# 1. Crear archivo de entorno (ya trae CASO=marketplace por defecto)
cp .env.example .env            # PowerShell: Copy-Item .env.example .env

# 2. Construir y levantar toda la plataforma
docker compose up --build

# 3. Abrir en el navegador
#    Aplicación: http://localhost:8080
#    Mailpit:    http://localhost:8025
```

Para reiniciar desde cero borrando la base de datos:

```bash
docker compose down -v
docker compose up --build
```

## Cuentas de prueba (datos semilla)

Ver detalle completo (saldos, códigos de referido y API keys de prueba) en [ENTREGA.md](ENTREGA.md).

- **Admin:** `admin@plantilla.test` (`ADMIN_PASSWORD` del `.env`, por defecto `admin123`)
- **Desarrolladores:** `dev1@marketplace.test`, `dev2@marketplace.test` (`SEED_PASSWORD`, por defecto `prueba123`)
- **Empresas:** `empresa1@marketplace.test`, `empresa2@marketplace.test` (`SEED_PASSWORD`, por defecto `prueba123`)

## Empaquetar entrega (Fase 1)

```bash
python scripts/empaquetar.py --grupo grupo10
```

Genera el archivo `.zip` y su huella `.sha256` dentro de `entregas/` (excluido de Git y sin incluir `.env`, `node_modules`, `dist` ni binarios compilados).
