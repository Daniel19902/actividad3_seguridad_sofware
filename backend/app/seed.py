"""Datos semilla idempotentes para AI Agent Marketplace.

Se ejecuta una vez en cada arranque (servicio "seed"). Usa hashes seguros (scrypt)
para contraseñas y SHA-256 para API keys de prueba.
"""
import os
import sys
import time
from decimal import Decimal

import mysql.connector

from .config import cargar_caso, parametros_db
from .seguridad import hash_api_key, hash_password

PERFILES_SEED = {
    "dev1@marketplace.test": {
        "organizacion": "NeuroLabs Studio",
        "descripcion_perfil": "Equipo especializado en agentes de productividad y resumen documental.",
        "saldo_usd": Decimal("50.00"),
        "codigo_referido": "DEV1REF",
        "api_key": "mk_seed_dev1_marketplace_2026",
    },
    "dev2@marketplace.test": {
        "organizacion": "LinguaBot Corp",
        "descripcion_perfil": "Desarrollador independiente de asistentes multilingües y soporte.",
        "saldo_usd": Decimal("30.00"),
        "codigo_referido": "DEV2REF",
        "api_key": "mk_seed_dev2_marketplace_2026",
    },
    "empresa1@marketplace.test": {
        "organizacion": "FinTech Andina S.A.",
        "descripcion_perfil": "Empresa usuaria de automatización documental y análisis financiero.",
        "saldo_usd": Decimal("100.00"),
        "codigo_referido": "EMP1REF",
        "api_key": "mk_seed_emp1_marketplace_2026",
    },
    "empresa2@marketplace.test": {
        "organizacion": "Comercio Digital Ltda.",
        "descripcion_perfil": "Equipo de operaciones enfocado en automatización de atención al cliente.",
        "saldo_usd": Decimal("25.00"),
        "codigo_referido": "EMP2REF",
        "api_key": "mk_seed_emp2_marketplace_2026",
    },
}


def conectar(intentos: int = 30):
    for intento in range(1, intentos + 1):
        try:
            return mysql.connector.connect(**parametros_db(), autocommit=False)
        except mysql.connector.Error as error:
            print(f"[seed] Base de datos no disponible (intento {intento}): {error}", flush=True)
            time.sleep(2)
    raise SystemExit("[seed] No fue posible conectarse a la base de datos.")


def obtener_id_por_email(cursor, email: str) -> int | None:
    cursor.execute("SELECT id FROM cuentas WHERE email = %s", (email.lower(),))
    fila = cursor.fetchone()
    return fila[0] if fila else None


def crear_cuenta(
    cursor,
    nombre: str,
    email: str,
    password: str,
    rol: str,
    *,
    estado: str = "activo",
    organizacion: str = "",
    descripcion_perfil: str = "",
    saldo_usd: Decimal = Decimal("0.00"),
    codigo_referido: str | None = None,
    api_key_plana: str | None = None,
    referido_por_id: int | None = None,
) -> tuple[int, bool]:
    existente = obtener_id_por_email(cursor, email)
    if existente:
        return existente, False

    llave_hash = hash_api_key(api_key_plana) if api_key_plana else None
    llave_prefijo = api_key_plana[:12] if api_key_plana else None

    cursor.execute(
        "INSERT INTO cuentas "
        "(nombre, email, password_hash, rol, estado, organizacion, descripcion_perfil, "
        "saldo_usd, codigo_referido, referido_por_id, api_key_hash, api_key_prefijo) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            nombre,
            email.lower(),
            hash_password(password),
            rol,
            estado,
            organizacion,
            descripcion_perfil,
            saldo_usd,
            codigo_referido,
            referido_por_id,
            llave_hash,
            llave_prefijo,
        ),
    )
    cuenta_id = cursor.lastrowid
    if saldo_usd > 0:
        cursor.execute(
            "INSERT INTO movimientos_saldo "
            "(cuenta_id, tipo, monto_usd, saldo_resultante_usd, referencia_tipo, referencia_id, descripcion) "
            "VALUES (%s, 'saldo_inicial', %s, %s, 'cuenta', %s, 'Saldo inicial de prueba')",
            (cuenta_id, saldo_usd, saldo_usd, cuenta_id),
        )
    return cuenta_id, True


def sembrar_marketplace(cursor, seed_password: str) -> None:
    dev1_id = obtener_id_por_email(cursor, "dev1@marketplace.test")
    dev2_id = obtener_id_por_email(cursor, "dev2@marketplace.test")
    emp1_id = obtener_id_por_email(cursor, "empresa1@marketplace.test")
    emp2_id = obtener_id_por_email(cursor, "empresa2@marketplace.test")

    # 1. Cuentas pendientes de ejemplo (una completa para el bot C++, una incompleta para revisión manual)
    crear_cuenta(
        cursor,
        "Sofia Pendiente Bot",
        "pendiente.completo@marketplace.test",
        seed_password,
        "desarrollador",
        estado="pendiente",
        organizacion="Automatiza IA SAS",
        descripcion_perfil="Desarrolladora de agentes especializados en clasificación de tickets de soporte.",
        referido_por_id=dev1_id,
    )
    crear_cuenta(
        cursor,
        "Carlos Incompleto",
        "pendiente.incompleto@marketplace.test",
        seed_password,
        "empresa",
        estado="pendiente",
        organizacion="",
        descripcion_perfil="",
    )

    # 2. Catálogo de agentes semilla (solo si no hay agentes previos)
    cursor.execute("SELECT COUNT(*) FROM agentes")
    if cursor.fetchone()[0] == 0 and dev1_id and dev2_id:
        agentes_seed = [
            (
                dev1_id,
                "Asistente Eco",
                "Responde consultas operativas y redacta correos ejecutivos de forma rápida y económica.",
                "Productividad",
                "simulado/eco-1",
                "Eres un asistente empresarial conciso y claro.",
                Decimal("1.00"),
                "https://agents.neurolabs.example.com/eco/health",
                "aprobado",
                "Aprobado en carga inicial.",
            ),
            (
                dev1_id,
                "Resumidor Pro",
                "Genera resúmenes ejecutivos de contratos, actas de reunión y reportes técnicos extensos.",
                "Redacción",
                "simulado/resumen-1",
                "Resume el contenido en viñetas claras orientadas a gerencia.",
                Decimal("2.50"),
                "https://agents.neurolabs.example.com/resumen/health",
                "aprobado",
                "Aprobado en carga inicial.",
            ),
            (
                dev2_id,
                "Traductor Rápido",
                "Traduce textos comerciales y técnicos entre español, inglés y portugués.",
                "Traducción",
                "simulado/eco-1",
                "Traduce con precisión conservando el tono profesional.",
                Decimal("0.50"),
                "https://api.linguabot.example.com/translate/health",
                "aprobado",
                "Aprobado en carga inicial.",
            ),
            (
                dev1_id,
                "Analizador Profundo",
                "Procesamiento extendido con mayor tiempo de respuesta para evaluar concurrencia y timeouts.",
                "Análisis de Datos",
                "simulado/lento-1",
                "Analiza los datos paso a paso con detalle.",
                Decimal("1.50"),
                "https://agents.neurolabs.example.com/profundo/health",
                "pendiente",
                None,
            ),
        ]
        agente_ids = []
        for item in agentes_seed:
            cursor.execute(
                "INSERT INTO agentes "
                "(desarrollador_id, nombre, descripcion, categoria, modelo, prompt_sistema, "
                "precio_usd, endpoint_prueba, estado, nota_revision) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                item,
            )
            agente_ids.append(cursor.lastrowid)

        # 3. Una ejecución histórica de ejemplo para empresa1
        if emp1_id and agente_ids:
            cursor.execute(
                "INSERT INTO ejecuciones "
                "(cuenta_id, agente_id, origen, prompt, modelo_usado, costo_usd, estado, resultado_resumido, tokens_totales) "
                "VALUES (%s, %s, 'manual', %s, 'simulado/eco-1', %s, 'completada', %s, 28)",
                (
                    emp1_id,
                    agente_ids[0],
                    "Redacta un saludo de bienvenida para un nuevo cliente corporativo.",
                    Decimal("1.00"),
                    "[Respuesta simulada de simulado/eco-1] Recibí: Redacta un saludo de bienvenida para un nuevo cliente corporativo.",
                ),
            )
            # 4. Una programación recurrente de ejemplo (pausada inicialmente para no consumir saldo sola)
            cursor.execute(
                "INSERT INTO programaciones "
                "(cuenta_id, agente_id, nombre, prompt, tipo_disparo, intervalo_segundos, cooldown_segundos, activa) "
                "VALUES (%s, %s, %s, %s, 'recurrente', 3600, 300, 0)",
                (
                    emp1_id,
                    agente_ids[0],
                    "Resumen horario de operaciones",
                    "Genera un recordatorio breve de revisión de KPIs horarios.",
                ),
            )

    # 5. Una transferencia histórica de ejemplo entre empresa1 y empresa2
    cursor.execute("SELECT COUNT(*) FROM transferencias")
    if cursor.fetchone()[0] == 0 and emp1_id and emp2_id:
        cursor.execute(
            "INSERT INTO transferencias (origen_id, destino_id, monto_usd, nota) VALUES (%s, %s, %s, %s)",
            (emp1_id, emp2_id, Decimal("5.00"), "Transferencia de demostración inicial"),
        )


def main() -> int:
    caso = cargar_caso()
    seed_password = os.environ.get("SEED_PASSWORD", "prueba123")

    conn = conectar()
    cursor = conn.cursor()
    try:
        creadas = 0
        _, nueva = crear_cuenta(
            cursor,
            "Administrador",
            os.environ.get("ADMIN_EMAIL", "admin@plantilla.test"),
            os.environ.get("ADMIN_PASSWORD", "admin123"),
            "admin",
            organizacion="AI Agent Marketplace",
            descripcion_perfil="Administrador principal de la plataforma.",
            codigo_referido="ADMINREF",
        )
        creadas += int(nueva)

        for cuenta in caso.get("cuentas_prueba", []):
            extra = PERFILES_SEED.get(cuenta["email"].lower(), {})
            _, nueva = crear_cuenta(
                cursor,
                cuenta["nombre"],
                cuenta["email"],
                seed_password,
                cuenta["rol"],
                organizacion=extra.get("organizacion", ""),
                descripcion_perfil=extra.get("descripcion_perfil", ""),
                saldo_usd=extra.get("saldo_usd", Decimal("0.00")),
                codigo_referido=extra.get("codigo_referido"),
                api_key_plana=extra.get("api_key"),
            )
            creadas += int(nueva)

        if caso["clave"] == "marketplace":
            sembrar_marketplace(cursor, seed_password)

        conn.commit()
        print(f"[seed] Caso '{caso['clave']}': {creadas} cuenta(s) base nueva(s).", flush=True)
        return 0
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
