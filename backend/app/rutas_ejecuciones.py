"""Ejecución de agentes con API Key y consulta de historial propio."""
from flask import Blueprint, jsonify, request

from . import servicios
from .db import consultar
from .seguridad import (
    api_key_requerida,
    fmt_usd,
    sesion_o_api_key_requerida,
    usuario_actual,
    usuario_por_api_key,
)

bp = Blueprint("ejecuciones", __name__, url_prefix="/api")


@bp.post("/agentes/<int:agente_id>/ejecutar")
@api_key_requerida
def ejecutar_agente(agente_id: int):
    """Invoca un agente aprobado autenticando obligatoriamente mediante API Key."""
    usuario = usuario_por_api_key()
    datos = request.get_json(silent=True) or {}
    prompt = str(datos.get("prompt", ""))

    try:
        resultado = servicios.ejecutar_agente_transaccional(
            cuenta_id=usuario["id"],
            agente_id=agente_id,
            prompt=prompt,
            origen="manual",
        )
        return jsonify(ejecucion=resultado), 201
    except servicios.ErrorNegocio as err:
        return jsonify(error=err.mensaje), err.codigo


@bp.get("/ejecuciones")
@sesion_o_api_key_requerida
def historial_ejecuciones():
    """Devuelve únicamente el historial de ejecuciones del usuario autenticado."""
    usuario = usuario_actual() or usuario_por_api_key()
    filas = consultar(
        "SELECT e.id, e.agente_id, a.nombre AS agente_nombre, e.programacion_id, e.origen, "
        "e.prompt, e.modelo_usado, e.costo_usd, e.estado, e.resultado_resumido, "
        "e.tokens_totales, e.creado_en "
        "FROM ejecuciones e "
        "JOIN agentes a ON a.id = e.agente_id "
        "WHERE e.cuenta_id = %s "
        "ORDER BY e.creado_en DESC LIMIT 100",
        (usuario["id"],),
    )
    lista = [
        {
            "id": f["id"],
            "agente_id": f["agente_id"],
            "agente_nombre": f["agente_nombre"],
            "programacion_id": f["programacion_id"],
            "origen": f["origen"],
            "prompt": f["prompt"],
            "modelo_usado": f["modelo_usado"],
            "costo_usd": fmt_usd(f["costo_usd"]),
            "estado": f["estado"],
            "resultado_resumido": f["resultado_resumido"] or "",
            "tokens_totales": f["tokens_totales"],
            "creado_en": f["creado_en"].isoformat() if f.get("creado_en") else None,
        }
        for f in filas
    ]
    return jsonify(ejecuciones=lista)
