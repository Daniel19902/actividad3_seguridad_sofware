"""Ejecuciones programadas (recurrentes y condicionales por saldo)."""
from decimal import Decimal

from flask import Blueprint, abort, jsonify, request

from . import servicios
from .db import confirmar, consultar, ejecutar
from .seguridad import fmt_usd, login_requerido, parsear_monto_usd, rol_requerido, usuario_actual

bp = Blueprint("programaciones", __name__, url_prefix="/api/programaciones")

MIN_INTERVALO_SEG = 60
MAX_INTERVALO_SEG = 30 * 86400  # 30 días


def _serializar(fila: dict) -> dict:
    return {
        "id": fila["id"],
        "agente_id": fila["agente_id"],
        "agente_nombre": fila.get("agente_nombre", ""),
        "agente_precio_usd": fmt_usd(fila.get("agente_precio_usd", 0)),
        "nombre": fila["nombre"],
        "prompt": fila["prompt"],
        "tipo_disparo": fila["tipo_disparo"],
        "intervalo_segundos": fila["intervalo_segundos"],
        "umbral_saldo_usd": fmt_usd(fila["umbral_saldo_usd"]) if fila.get("umbral_saldo_usd") is not None else None,
        "cooldown_segundos": fila["cooldown_segundos"],
        "activa": bool(fila["activa"]),
        "en_ejecucion": bool(fila["en_ejecucion"]),
        "ultima_ejecucion": fila["ultima_ejecucion"].isoformat() if fila.get("ultima_ejecucion") else None,
        "proxima_ejecucion": fila["proxima_ejecucion"].isoformat() if fila.get("proxima_ejecucion") else None,
        "creado_en": fila["creado_en"].isoformat() if fila.get("creado_en") else None,
    }


@bp.get("")
@login_requerido
def listar_programaciones():
    usuario = usuario_actual()
    filas = consultar(
        "SELECT p.*, a.nombre AS agente_nombre, a.precio_usd AS agente_precio_usd "
        "FROM programaciones p JOIN agentes a ON a.id = p.agente_id "
        "WHERE p.cuenta_id = %s ORDER BY p.creado_en DESC",
        (usuario["id"],),
    )
    return jsonify(programaciones=[_serializar(f) for f in filas])


@bp.post("")
@rol_requerido("desarrollador", "empresa")
def crear_programacion():
    usuario = usuario_actual()
    datos = request.get_json(silent=True) or {}

    try:
        agente_id = int(datos.get("agente_id"))
    except (TypeError, ValueError):
        abort(400, description="Debe seleccionar un agente válido.")

    agente = consultar(
        "SELECT id, nombre, estado, precio_usd FROM agentes WHERE id = %s",
        (agente_id,),
        uno=True,
    )
    if not agente or agente["estado"] != "aprobado":
        abort(404, description="El agente seleccionado no existe o no está aprobado.")

    nombre = str(datos.get("nombre", "")).strip()
    prompt = str(datos.get("prompt", "")).strip()
    tipo_disparo = str(datos.get("tipo_disparo", "")).strip().lower()
    activa = bool(datos.get("activa", True))

    if len(nombre) < 3 or len(nombre) > 120:
        abort(400, description="El nombre de la programación debe tener entre 3 y 120 caracteres.")
    if len(prompt) < 1 or len(prompt) > 4000:
        abort(400, description="El prompt debe tener entre 1 y 4000 caracteres.")
    if tipo_disparo not in {"recurrente", "condicional"}:
        abort(400, description="El tipo de disparo debe ser 'recurrente' o 'condicional'.")

    intervalo_segundos = None
    umbral_saldo_usd = None
    cooldown_segundos = 300
    proxima_ejecucion = None

    if tipo_disparo == "recurrente":
        try:
            intervalo_segundos = int(datos.get("intervalo_segundos"))
        except (TypeError, ValueError):
            abort(400, description="Debe especificar un intervalo válido en segundos.")
        if intervalo_segundos < MIN_INTERVALO_SEG or intervalo_segundos > MAX_INTERVALO_SEG:
            abort(400, description=f"El intervalo debe estar entre {MIN_INTERVALO_SEG} y {MAX_INTERVALO_SEG} segundos.")
        # Permitir disparo inmediato opcional para pruebas rápidas, o al primer intervalo.
        if bool(datos.get("ejecutar_inmediatamente", False)):
            proxima_ejecucion = servicios.ahora_utc_naive()
        else:
            proxima_ejecucion = servicios.calcular_proxima_ejecucion(intervalo_segundos)
    else:
        try:
            umbral_saldo_usd = parsear_monto_usd(
                datos.get("umbral_saldo_usd"),
                minimo=Decimal("0.01"),
                maximo=Decimal("100000.00"),
            )
        except ValueError as err:
            abort(400, description=str(err))
        try:
            cooldown_segundos = int(datos.get("cooldown_segundos", 300))
        except (TypeError, ValueError):
            abort(400, description="El cooldown debe ser un entero en segundos.")
        if cooldown_segundos < MIN_INTERVALO_SEG or cooldown_segundos > MAX_INTERVALO_SEG:
            abort(400, description=f"El cooldown debe estar entre {MIN_INTERVALO_SEG} y {MAX_INTERVALO_SEG} segundos.")

    prog_id = ejecutar(
        "INSERT INTO programaciones "
        "(cuenta_id, agente_id, nombre, prompt, tipo_disparo, intervalo_segundos, umbral_saldo_usd, "
        "cooldown_segundos, activa, proxima_ejecucion) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            usuario["id"],
            agente_id,
            nombre,
            prompt,
            tipo_disparo,
            intervalo_segundos,
            umbral_saldo_usd,
            cooldown_segundos,
            1 if activa else 0,
            proxima_ejecucion,
        ),
    )
    confirmar()

    fila = consultar(
        "SELECT p.*, a.nombre AS agente_nombre, a.precio_usd AS agente_precio_usd "
        "FROM programaciones p JOIN agentes a ON a.id = p.agente_id WHERE p.id = %s",
        (prog_id,),
        uno=True,
    )
    return jsonify(mensaje="Ejecución programada creada.", programacion=_serializar(fila)), 201


@bp.patch("/<int:prog_id>")
@rol_requerido("desarrollador", "empresa")
def actualizar_programacion(prog_id: int):
    usuario = usuario_actual()
    prog = consultar("SELECT * FROM programaciones WHERE id = %s", (prog_id,), uno=True)
    if not prog:
        abort(404, description="Programación no encontrada.")
    if prog["cuenta_id"] != usuario["id"]:
        abort(403, description="No tiene permisos sobre esta programación.")

    datos = request.get_json(silent=True) or {}
    activa = bool(datos["activa"]) if "activa" in datos else bool(prog["activa"])
    prompt = str(datos.get("prompt", prog["prompt"])).strip()
    if len(prompt) < 1 or len(prompt) > 4000:
        abort(400, description="El prompt debe tener entre 1 y 4000 caracteres.")

    proxima = prog["proxima_ejecucion"]
    if activa and not prog["activa"] and prog["tipo_disparo"] == "recurrente":
        # Al reactivar una programación pausada, programar según su intervalo o inmediato si se solicita.
        if bool(datos.get("ejecutar_inmediatamente", False)):
            proxima = servicios.ahora_utc_naive()
        else:
            proxima = servicios.calcular_proxima_ejecucion(prog["intervalo_segundos"] or 3600)

    ejecutar(
        "UPDATE programaciones SET activa = %s, prompt = %s, proxima_ejecucion = %s WHERE id = %s",
        (1 if activa else 0, prompt, proxima, prog_id),
    )
    confirmar()

    fila = consultar(
        "SELECT p.*, a.nombre AS agente_nombre, a.precio_usd AS agente_precio_usd "
        "FROM programaciones p JOIN agentes a ON a.id = p.agente_id WHERE p.id = %s",
        (prog_id,),
        uno=True,
    )
    return jsonify(mensaje="Programación actualizada.", programacion=_serializar(fila))


@bp.delete("/<int:prog_id>")
@rol_requerido("desarrollador", "empresa")
def eliminar_programacion(prog_id: int):
    usuario = usuario_actual()
    prog = consultar("SELECT id, cuenta_id FROM programaciones WHERE id = %s", (prog_id,), uno=True)
    if not prog:
        abort(404, description="Programación no encontrada.")
    if prog["cuenta_id"] != usuario["id"]:
        abort(403, description="No tiene permisos para eliminar esta programación.")

    ejecutar("DELETE FROM programaciones WHERE id = %s", (prog_id,))
    confirmar()
    return jsonify(mensaje="Programación eliminada.")
