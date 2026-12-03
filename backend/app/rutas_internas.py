"""Endpoints internos para los robots C++ (servicios worker-aprobacion y worker-despacho).

Bloqueados en nginx para el exterior; autenticados mediante X-Internal-Token
con comparación en tiempo constante (hmac.compare_digest).
"""
import hmac
from decimal import Decimal

from flask import Blueprint, Response, abort, current_app, jsonify, request

from . import servicios
from .db import confirmar, consultar, ejecutar, revertir

bp = Blueprint("interno", __name__, url_prefix="/api/internal")


@bp.before_request
def verificar_token():
    recibido = request.headers.get("X-Internal-Token", "")
    esperado = current_app.config.get("WORKER_TOKEN", "")
    if not esperado or not hmac.compare_digest(recibido, esperado):
        abort(401, description="Token interno inválido.")


def _limpiar_campo_linea(texto: str) -> str:
    return (texto or "").replace("|", " ").replace("\r", " ").replace("\n", " ").strip()


@bp.get("/pendientes")
def pendientes():
    """Lista cuentas pendientes (una por línea): id|nombre|email|completo(1/0)."""
    cuentas = consultar(
        "SELECT id, nombre, email, organizacion, descripcion_perfil "
        "FROM cuentas WHERE estado = 'pendiente' ORDER BY id ASC"
    )
    lineas = []
    for c in cuentas:
        completo = "1" if servicios.perfil_completo_para_bot(c) else "0"
        lineas.append(
            f"{c['id']}|{_limpiar_campo_linea(c['nombre'])}|{_limpiar_campo_linea(c['email'])}|{completo}"
        )
    return Response("\n".join(lineas) + ("\n" if lineas else ""), mimetype="text/plain")


@bp.post("/cuentas/<int:cuenta_id>/aprobar")
def aprobar_por_bot(cuenta_id: int):
    """Aprueba una cuenta pendiente si cumple los criterios de completitud del bot."""
    cuenta = consultar(
        "SELECT id, nombre, email, organizacion, descripcion_perfil, estado FROM cuentas WHERE id = %s",
        (cuenta_id,),
        uno=True,
    )
    if not cuenta:
        return jsonify(error="Cuenta no encontrada."), 404
    if cuenta["estado"] != "pendiente":
        return jsonify(estado="omitida", motivo="Ya no está pendiente."), 200
    if not servicios.perfil_completo_para_bot(cuenta):
        return jsonify(estado="omitida", motivo="Perfil incompleto."), 200

    try:
        aprobada, _llave = servicios.aprobar_cuenta_transaccional(cuenta_id, origen="bot automático")
        return jsonify(estado="aprobada", cuenta_id=aprobada["id"]), 200
    except servicios.ErrorNegocio as err:
        return jsonify(error=err.mensaje), err.codigo


@bp.get("/programaciones/listas")
def programaciones_listas():
    """Devuelve IDs de programaciones listas para despachar, una por línea: id|tipo|cuenta_id|agente_id."""
    filas = consultar(
        "SELECT p.id, p.tipo_disparo, p.cuenta_id, p.agente_id "
        "FROM programaciones p "
        "JOIN cuentas c ON c.id = p.cuenta_id "
        "JOIN agentes a ON a.id = p.agente_id "
        "WHERE p.activa = 1 "
        "  AND p.en_ejecucion = 0 "
        "  AND c.estado = 'activo' "
        "  AND a.estado = 'aprobado' "
        "  AND c.saldo_usd >= a.precio_usd "
        "  AND ("
        "    (p.tipo_disparo = 'recurrente' AND (p.proxima_ejecucion IS NULL OR p.proxima_ejecucion <= UTC_TIMESTAMP())) "
        "    OR "
        "    (p.tipo_disparo = 'condicional' AND c.saldo_usd > p.umbral_saldo_usd "
        "       AND (p.ultima_ejecucion IS NULL OR TIMESTAMPDIFF(SECOND, p.ultima_ejecucion, UTC_TIMESTAMP()) >= p.cooldown_segundos))"
        "  ) "
        "ORDER BY p.id ASC LIMIT 20"
    )
    lineas = [f"{f['id']}|{f['tipo_disparo']}|{f['cuenta_id']}|{f['agente_id']}" for f in filas]
    return Response("\n".join(lineas) + ("\n" if lineas else ""), mimetype="text/plain")


@bp.post("/programaciones/<int:prog_id>/despachar")
def despachar_programacion(prog_id: int):
    """Bloquea atómicamente una programación, ejecuta su agente y actualiza la próxima fecha."""
    ahora = servicios.ahora_utc_naive()

    # Paso 1: tomar lock exclusivo y marcar en_ejecucion=1 solo si sigue siendo elegible.
    try:
        prog = consultar(
            "SELECT p.*, c.saldo_usd, c.estado AS cuenta_estado, a.precio_usd, a.estado AS agente_estado "
            "FROM programaciones p "
            "JOIN cuentas c ON c.id = p.cuenta_id "
            "JOIN agentes a ON a.id = p.agente_id "
            "WHERE p.id = %s FOR UPDATE",
            (prog_id,),
            uno=True,
        )
        if not prog:
            revertir()
            return jsonify(estado="omitida", motivo="No encontrada."), 404
        if not prog["activa"] or prog["en_ejecucion"]:
            revertir()
            return jsonify(estado="omitida", motivo="Inactiva o ya en ejecución."), 200
        if prog["cuenta_estado"] != "activo" or prog["agente_estado"] != "aprobado":
            revertir()
            return jsonify(estado="omitida", motivo="Cuenta o agente no disponible."), 200

        saldo = Decimal(str(prog["saldo_usd"]))
        precio = Decimal(str(prog["precio_usd"]))
        if saldo < precio:
            revertir()
            return jsonify(estado="omitida", motivo="Saldo insuficiente."), 200

        if prog["tipo_disparo"] == "recurrente":
            if prog["proxima_ejecucion"] and prog["proxima_ejecucion"] > ahora:
                revertir()
                return jsonify(estado="omitida", motivo="Aún no llega la hora programada."), 200
        else:
            umbral = Decimal(str(prog["umbral_saldo_usd"] or 0))
            if saldo <= umbral:
                revertir()
                return jsonify(estado="omitida", motivo="Saldo no supera el umbral."), 200
            if prog["ultima_ejecucion"]:
                transcurrido = (ahora - prog["ultima_ejecucion"]).total_seconds()
                if transcurrido < (prog["cooldown_segundos"] or 60):
                    revertir()
                    return jsonify(estado="omitida", motivo="En cooldown."), 200

        ejecutar("UPDATE programaciones SET en_ejecucion = 1 WHERE id = %s", (prog_id,))
        confirmar()
    except Exception:
        revertir()
        raise

    # Paso 2: ejecutar agente y garantizar liberación de en_ejecucion=0 en finally.
    estado_salida = "despachada"
    ejecucion_id = None
    detalle_error = None
    try:
        resultado = servicios.ejecutar_agente_transaccional(
            cuenta_id=prog["cuenta_id"],
            agente_id=prog["agente_id"],
            prompt=prog["prompt"],
            origen="programada",
            programacion_id=prog_id,
        )
        ejecucion_id = resultado["id"]
    except servicios.ErrorNegocio as err:
        estado_salida = "error"
        detalle_error = err.mensaje
    finally:
        fin = servicios.ahora_utc_naive()
        proxima = (
            servicios.calcular_proxima_ejecucion(prog["intervalo_segundos"] or 3600)
            if prog["tipo_disparo"] == "recurrente"
            else None
        )
        try:
            ejecutar(
                "UPDATE programaciones SET en_ejecucion = 0, ultima_ejecucion = %s, proxima_ejecucion = %s WHERE id = %s",
                (fin, proxima, prog_id),
            )
            confirmar()
        except Exception:
            revertir()
            raise

    return jsonify(estado=estado_salida, ejecucion_id=ejecucion_id, error=detalle_error), 200
