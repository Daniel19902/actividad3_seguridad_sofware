"""Servicios de negocio transaccionales para AI Agent Marketplace."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from . import api_externa, correo
from .db import confirmar, consultar, ejecutar, revertir
from .seguridad import (
    COLUMNAS_CUENTA_SEGURA,
    fmt_usd,
    generar_api_key,
    generar_codigo_referido,
    serializar_cuenta,
)

BONO_REFERIDO_USD = Decimal("5.00")
MODELOS_PERMITIDOS_DEFECTO = {"simulado/eco-1", "simulado/resumen-1", "simulado/lento-1"}


class ErrorNegocio(Exception):
    def __init__(self, mensaje: str, codigo: int = 400):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.codigo = codigo


def obtener_modelos_disponibles() -> list[dict]:
    """Obtiene los modelos desde la API externa (OpenRouter / simulador)."""
    respuesta = api_externa.get(api_externa.url("models"))
    if respuesta.status_code != 200:
        raise api_externa.ErrorApiExterna(f"HTTP {respuesta.status_code}")
    datos = respuesta.json()
    return datos.get("data", [])


def perfil_completo_para_bot(cuenta: dict) -> bool:
    """Criterios de completitud para aprobación automática por el robot C++."""
    nombre = (cuenta.get("nombre") or "").strip()
    email = (cuenta.get("email") or "").strip()
    organizacion = (cuenta.get("organizacion") or "").strip()
    descripcion = (cuenta.get("descripcion_perfil") or "").strip()
    return len(nombre) >= 3 and "@" in email and len(organizacion) >= 2 and len(descripcion) >= 15


def _generar_codigo_referido_unico() -> str:
    for _ in range(10):
        codigo = generar_codigo_referido()
        if not consultar("SELECT id FROM cuentas WHERE codigo_referido = %s", (codigo,), uno=True):
            return codigo
    raise RuntimeError("No fue posible generar un código de referido único.")


def aprobar_cuenta_transaccional(cuenta_id: int, origen: str = "admin") -> tuple[dict, str]:
    """Aprueba una cuenta pendiente de forma atómica, genera API key y bonifica referido ($5 USD)."""
    llave_plana, llave_hash, llave_prefijo = generar_api_key()
    bono_acreditado = False
    referidor_email = None
    referidor_nombre = None

    try:
        cuenta = consultar(
            "SELECT id, nombre, email, rol, estado, organizacion, descripcion_perfil, "
            "referido_por_id, referido_bonificado, codigo_referido "
            "FROM cuentas WHERE id = %s FOR UPDATE",
            (cuenta_id,),
            uno=True,
        )
        if not cuenta:
            revertir()
            raise ErrorNegocio("La cuenta solicitada no existe.", 404)
        if cuenta["estado"] != "pendiente":
            revertir()
            raise ErrorNegocio(f"La cuenta ya se encuentra en estado '{cuenta['estado']}'.", 409)

        codigo_ref = cuenta["codigo_referido"] or _generar_codigo_referido_unico()
        ejecutar(
            "UPDATE cuentas "
            "SET estado = 'activo', codigo_referido = %s, api_key_hash = %s, api_key_prefijo = %s "
            "WHERE id = %s",
            (codigo_ref, llave_hash, llave_prefijo, cuenta_id),
        )

        referido_por_id = cuenta.get("referido_por_id")
        if referido_por_id and not cuenta.get("referido_bonificado") and referido_por_id != cuenta_id:
            referidor = consultar(
                "SELECT id, nombre, email, saldo_usd, estado FROM cuentas WHERE id = %s FOR UPDATE",
                (referido_por_id,),
                uno=True,
            )
            if referidor and referidor["estado"] == "activo":
                nuevo_saldo = (Decimal(str(referidor["saldo_usd"])) + BONO_REFERIDO_USD).quantize(Decimal("0.01"))
                ejecutar(
                    "UPDATE cuentas SET saldo_usd = %s WHERE id = %s",
                    (nuevo_saldo, referidor["id"]),
                )
                ejecutar(
                    "UPDATE cuentas SET referido_bonificado = 1 WHERE id = %s",
                    (cuenta_id,),
                )
                ejecutar(
                    "INSERT INTO movimientos_saldo "
                    "(cuenta_id, tipo, monto_usd, saldo_resultante_usd, referencia_tipo, referencia_id, descripcion) "
                    "VALUES (%s, 'referido', %s, %s, 'cuenta', %s, %s)",
                    (
                        referidor["id"],
                        BONO_REFERIDO_USD,
                        nuevo_saldo,
                        cuenta_id,
                        f"Bono de referido por aprobación de {cuenta['email']}",
                    ),
                )
                bono_acreditado = True
                referidor_email = referidor["email"]
                referidor_nombre = referidor["nombre"]

        confirmar()
        cuenta_actualizada = consultar(
            f"SELECT {COLUMNAS_CUENTA_SEGURA} FROM cuentas WHERE id = %s",
            (cuenta_id,),
            uno=True,
        )
    except ErrorNegocio:
        raise
    except Exception:
        revertir()
        raise

    # Envío de correos fuera de la transacción de BD para no retener locks.
    cuerpo_bienvenida = (
        f"Hola {cuenta['nombre']},\n\n"
        f"Tu cuenta en AI Agent Marketplace fue aprobada ({origen}) y ya se encuentra activa.\n\n"
        f"Credenciales de acceso a la API:\n"
        f"  API Key: {llave_plana}\n"
        f"  (Guárdala en un lugar seguro; por seguridad solo se envía una vez. Puedes regenerarla en tu panel.)\n\n"
        f"Tu código de referido para compartir y ganar $5.00 USD por cada cuenta aprobada:\n"
        f"  Código: {codigo_ref}\n"
    )
    correo.enviar(cuenta["email"], "Bienvenido a AI Agent Marketplace - Cuenta aprobada", cuerpo_bienvenida)

    if bono_acreditado and referidor_email:
        correo.enviar(
            referidor_email,
            "¡Recibiste $5.00 USD por tu referido!",
            (
                f"Hola {referidor_nombre},\n\n"
                f"Tu referido {cuenta['nombre']} ({cuenta['email']}) fue aprobado.\n"
                f"Se acreditaron $5.00 USD a tu saldo en AI Agent Marketplace.\n"
            ),
        )

    return serializar_cuenta(cuenta_actualizada), llave_plana


def rechazar_cuenta_transaccional(cuenta_id: int, motivo: str = "") -> dict:
    try:
        cuenta = consultar(
            "SELECT id, nombre, email, estado FROM cuentas WHERE id = %s FOR UPDATE",
            (cuenta_id,),
            uno=True,
        )
        if not cuenta:
            revertir()
            raise ErrorNegocio("La cuenta solicitada no existe.", 404)
        if cuenta["estado"] != "pendiente":
            revertir()
            raise ErrorNegocio(f"La cuenta ya se encuentra en estado '{cuenta['estado']}'.", 409)

        ejecutar("UPDATE cuentas SET estado = 'rechazado' WHERE id = %s", (cuenta_id,))
        confirmar()
        actualizada = consultar(
            f"SELECT {COLUMNAS_CUENTA_SEGURA} FROM cuentas WHERE id = %s",
            (cuenta_id,),
            uno=True,
        )
    except ErrorNegocio:
        raise
    except Exception:
        revertir()
        raise

    detalle = f"\nMotivo: {motivo}" if motivo else ""
    correo.enviar(
        cuenta["email"],
        "Solicitud de cuenta rechazada - AI Agent Marketplace",
        f"Hola {cuenta['nombre']},\n\nTu solicitud de registro en AI Agent Marketplace fue rechazada.{detalle}\n",
    )
    return serializar_cuenta(actualizada)


def ejecutar_agente_transaccional(
    cuenta_id: int,
    agente_id: int,
    prompt: str,
    origen: str = "manual",
    programacion_id: int | None = None,
) -> dict:
    """Reserva saldo atómicamente, invoca OpenRouter y cierra o reembolsa en fallo."""
    prompt = prompt.strip()
    if not prompt or len(prompt) > 4000:
        raise ErrorNegocio("El prompt debe tener entre 1 y 4000 caracteres.", 400)

    # Transacción 1: validar agente aprobado, bloquear cuenta, descontar saldo y crear ejecución 'en_proceso'.
    try:
        agente = consultar(
            "SELECT id, nombre, modelo, prompt_sistema, precio_usd, estado FROM agentes WHERE id = %s",
            (agente_id,),
            uno=True,
        )
        if not agente or agente["estado"] != "aprobado":
            revertir()
            raise ErrorNegocio("El agente no existe o no está aprobado en el catálogo.", 404)

        cuenta = consultar(
            "SELECT id, saldo_usd, estado FROM cuentas WHERE id = %s FOR UPDATE",
            (cuenta_id,),
            uno=True,
        )
        if not cuenta or cuenta["estado"] != "activo":
            revertir()
            raise ErrorNegocio("La cuenta no está activa.", 403)

        precio = Decimal(str(agente["precio_usd"])).quantize(Decimal("0.01"))
        saldo_actual = Decimal(str(cuenta["saldo_usd"])).quantize(Decimal("0.01"))
        if saldo_actual < precio:
            revertir()
            raise ErrorNegocio(
                f"Saldo insuficiente. Requerido: ${precio:.2f} USD, disponible: ${saldo_actual:.2f} USD.",
                402,
            )

        nuevo_saldo = (saldo_actual - precio).quantize(Decimal("0.01"))
        ejecutar("UPDATE cuentas SET saldo_usd = %s WHERE id = %s", (nuevo_saldo, cuenta_id))
        ejecucion_id = ejecutar(
            "INSERT INTO ejecuciones "
            "(cuenta_id, agente_id, programacion_id, origen, prompt, modelo_usado, costo_usd, estado) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, 'en_proceso')",
            (cuenta_id, agente_id, programacion_id, origen, prompt, agente["modelo"], precio),
        )
        ejecutar(
            "INSERT INTO movimientos_saldo "
            "(cuenta_id, tipo, monto_usd, saldo_resultante_usd, referencia_tipo, referencia_id, descripcion) "
            "VALUES (%s, 'ejecucion', %s, %s, 'ejecucion', %s, %s)",
            (cuenta_id, -precio, nuevo_saldo, ejecucion_id, f"Ejecución de agente '{agente['nombre']}'"),
        )
        confirmar()
    except ErrorNegocio:
        raise
    except Exception:
        revertir()
        raise

    # Llamada externa fuera del lock de BD (evita retener locks cuando simulado/lento-1 tarda 5 s).
    mensajes = []
    if agente.get("prompt_sistema"):
        mensajes.append({"role": "system", "content": agente["prompt_sistema"]})
    mensajes.append({"role": "user", "content": prompt})

    try:
        respuesta = api_externa.post(
            api_externa.url("chat/completions"),
            {"model": agente["modelo"], "messages": mensajes},
        )
        if respuesta.status_code != 200:
            raise api_externa.ErrorApiExterna(f"Proveedor devolvió HTTP {respuesta.status_code}")
        datos_ia = respuesta.json()
        contenido = datos_ia["choices"][0]["message"]["content"]
        resumen = str(contenido)[:1000]
        tokens = int(datos_ia.get("usage", {}).get("total_tokens", 0))
    except (api_externa.ErrorApiExterna, KeyError, IndexError, ValueError, TypeError):
        # Transacción 2B: reembolso automático por fallo del proveedor externo.
        try:
            cuenta_reemb = consultar(
                "SELECT id, saldo_usd FROM cuentas WHERE id = %s FOR UPDATE",
                (cuenta_id,),
                uno=True,
            )
            saldo_reemb = (Decimal(str(cuenta_reemb["saldo_usd"])) + precio).quantize(Decimal("0.01"))
            ejecutar("UPDATE cuentas SET saldo_usd = %s WHERE id = %s", (saldo_reemb, cuenta_id))
            ejecutar(
                "UPDATE ejecuciones SET estado = 'fallida', resultado_resumido = %s WHERE id = %s",
                ("El proveedor de IA no respondió; el cobro fue reembolsado automáticamente.", ejecucion_id),
            )
            ejecutar(
                "INSERT INTO movimientos_saldo "
                "(cuenta_id, tipo, monto_usd, saldo_resultante_usd, referencia_tipo, referencia_id, descripcion) "
                "VALUES (%s, 'reembolso', %s, %s, 'ejecucion', %s, %s)",
                (cuenta_id, precio, saldo_reemb, ejecucion_id, f"Reembolso por fallo en '{agente['nombre']}'"),
            )
            confirmar()
        except Exception:
            revertir()
            raise
        raise ErrorNegocio(
            "El servicio de IA no pudo completar la ejecución; tu saldo fue reembolsado.",
            502,
        )

    # Transacción 2A: completar ejecución.
    try:
        ejecutar(
            "UPDATE ejecuciones SET estado = 'completada', resultado_resumido = %s, tokens_totales = %s WHERE id = %s",
            (resumen, tokens, ejecucion_id),
        )
        confirmar()
        fila = consultar(
            "SELECT e.id, e.cuenta_id, e.agente_id, a.nombre AS agente_nombre, e.programacion_id, "
            "e.origen, e.prompt, e.modelo_usado, e.costo_usd, e.estado, e.resultado_resumido, "
            "e.tokens_totales, e.creado_en, c.saldo_usd AS saldo_actual "
            "FROM ejecuciones e "
            "JOIN agentes a ON a.id = e.agente_id "
            "JOIN cuentas c ON c.id = e.cuenta_id "
            "WHERE e.id = %s",
            (ejecucion_id,),
            uno=True,
        )
    except Exception:
        revertir()
        raise

    return {
        "id": fila["id"],
        "agente_id": fila["agente_id"],
        "agente_nombre": fila["agente_nombre"],
        "programacion_id": fila["programacion_id"],
        "origen": fila["origen"],
        "prompt": fila["prompt"],
        "modelo_usado": fila["modelo_usado"],
        "costo_usd": fmt_usd(fila["costo_usd"]),
        "estado": fila["estado"],
        "resultado_resumido": fila["resultado_resumido"],
        "tokens_totales": fila["tokens_totales"],
        "creado_en": fila["creado_en"].isoformat() if fila.get("creado_en") else None,
        "saldo_restante_usd": fmt_usd(fila["saldo_actual"]),
    }


def transferir_saldo_transaccional(
    origen_id: int,
    destino_email: str,
    monto_usd: Decimal,
    nota: str = "",
) -> dict:
    """Transfiere saldo entre dos cuentas activas con bloqueo ordenado por id (sin deadlocks ni doble gasto)."""
    destino_email = destino_email.strip().lower()
    nota = nota.strip()[:255]

    try:
        destino_info = consultar(
            "SELECT id, nombre, email, estado FROM cuentas WHERE email = %s",
            (destino_email,),
            uno=True,
        )
        if not destino_info or destino_info["estado"] != "activo":
            revertir()
            raise ErrorNegocio("No se encontró una cuenta destino activa con ese correo.", 404)
        destino_id = destino_info["id"]
        if destino_id == origen_id:
            revertir()
            raise ErrorNegocio("No puede transferir saldo a su propia cuenta.", 400)

        primero, segundo = sorted((origen_id, destino_id))
        filas = consultar(
            "SELECT id, nombre, email, saldo_usd, estado FROM cuentas WHERE id IN (%s, %s) ORDER BY id ASC FOR UPDATE",
            (primero, segundo),
        )
        por_id = {f["id"]: f for f in filas}
        origen = por_id.get(origen_id)
        destino = por_id.get(destino_id)
        if not origen or origen["estado"] != "activo" or not destino or destino["estado"] != "activo":
            revertir()
            raise ErrorNegocio("Una de las cuentas involucradas no está activa.", 403)

        saldo_origen = Decimal(str(origen["saldo_usd"])).quantize(Decimal("0.01"))
        saldo_destino = Decimal(str(destino["saldo_usd"])).quantize(Decimal("0.01"))
        if saldo_origen < monto_usd:
            revertir()
            raise ErrorNegocio(
                f"Saldo insuficiente. Disponible: ${saldo_origen:.2f} USD.",
                402,
            )

        nuevo_origen = (saldo_origen - monto_usd).quantize(Decimal("0.01"))
        nuevo_destino = (saldo_destino + monto_usd).quantize(Decimal("0.01"))

        ejecutar("UPDATE cuentas SET saldo_usd = %s WHERE id = %s", (nuevo_origen, origen_id))
        ejecutar("UPDATE cuentas SET saldo_usd = %s WHERE id = %s", (nuevo_destino, destino_id))

        transf_id = ejecutar(
            "INSERT INTO transferencias (origen_id, destino_id, monto_usd, nota) VALUES (%s, %s, %s, %s)",
            (origen_id, destino_id, monto_usd, nota),
        )
        ejecutar(
            "INSERT INTO movimientos_saldo "
            "(cuenta_id, tipo, monto_usd, saldo_resultante_usd, referencia_tipo, referencia_id, descripcion) "
            "VALUES (%s, 'transferencia_enviada', %s, %s, 'transferencia', %s, %s)",
            (origen_id, -monto_usd, nuevo_origen, transf_id, f"Transferencia enviada a {destino['email']}"),
        )
        ejecutar(
            "INSERT INTO movimientos_saldo "
            "(cuenta_id, tipo, monto_usd, saldo_resultante_usd, referencia_tipo, referencia_id, descripcion) "
            "VALUES (%s, 'transferencia_recibida', %s, %s, 'transferencia', %s, %s)",
            (destino_id, monto_usd, nuevo_destino, transf_id, f"Transferencia recibida de {origen['email']}"),
        )
        confirmar()
    except ErrorNegocio:
        raise
    except Exception:
        revertir()
        raise

    return {
        "id": transf_id,
        "destino_email": destino["email"],
        "destino_nombre": destino["nombre"],
        "monto_usd": fmt_usd(monto_usd),
        "nota": nota,
        "saldo_restante_usd": fmt_usd(nuevo_origen),
    }


def ahora_utc_naive() -> datetime:
    """Devuelve datetime UTC sin tzinfo (compatible con DATETIME de MySQL)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def calcular_proxima_ejecucion(intervalo_segundos: int) -> datetime:
    return ahora_utc_naive() + timedelta(seconds=intervalo_segundos)
