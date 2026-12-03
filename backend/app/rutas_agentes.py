"""Catálogo de agentes de IA: consulta pública, publicación y edición por desarrolladores."""
from decimal import Decimal

from flask import Blueprint, abort, jsonify, request

from . import api_externa, servicios
from .db import confirmar, consultar, ejecutar
from .seguridad import (
    escapar_like,
    fmt_usd,
    parsear_monto_usd,
    rol_requerido,
    usuario_actual,
    validar_url_publica,
)

bp = Blueprint("agentes", __name__, url_prefix="/api/agentes")

CATEGORIAS_VALIDAS = {
    "Productividad",
    "Análisis de Datos",
    "Redacción",
    "Programación",
    "Atención al Cliente",
    "Traducción",
    "Otro",
}


def _serializar_agente(fila: dict) -> dict:
    return {
        "id": fila["id"],
        "desarrollador_id": fila["desarrollador_id"],
        "desarrollador_nombre": fila.get("desarrollador_nombre", ""),
        "nombre": fila["nombre"],
        "descripcion": fila["descripcion"],
        "categoria": fila["categoria"],
        "modelo": fila["modelo"],
        "prompt_sistema": fila.get("prompt_sistema") or "",
        "precio_usd": fmt_usd(fila["precio_usd"]),
        "endpoint_prueba": fila["endpoint_prueba"],
        "estado": fila["estado"],
        "nota_revision": fila.get("nota_revision") or "",
        "creado_en": fila["creado_en"].isoformat() if fila.get("creado_en") else None,
    }


def _modelos_permitidos() -> set[str]:
    try:
        modelos = servicios.obtener_modelos_disponibles()
        ids = {m["id"] for m in modelos if isinstance(m, dict) and m.get("id")}
        if ids:
            return ids
    except api_externa.ErrorApiExterna:
        pass
    return set(servicios.MODELOS_PERMITIDOS_DEFECTO)


def _validar_payload_agente(datos: dict) -> dict:
    nombre = str(datos.get("nombre", "")).strip()
    descripcion = str(datos.get("descripcion", "")).strip()
    categoria = str(datos.get("categoria", "")).strip()
    modelo = str(datos.get("modelo", "")).strip()
    prompt_sistema = str(datos.get("prompt_sistema", "")).strip()
    endpoint_crudo = str(datos.get("endpoint_prueba", "")).strip()

    if len(nombre) < 3 or len(nombre) > 120:
        abort(400, description="El nombre del agente debe tener entre 3 y 120 caracteres.")
    if len(descripcion) < 10 or len(descripcion) > 2000:
        abort(400, description="La descripción debe tener entre 10 y 2000 caracteres.")
    if categoria not in CATEGORIAS_VALIDAS:
        abort(400, description=f"Categoría inválida. Permitidas: {', '.join(sorted(CATEGORIAS_VALIDAS))}.")
    if modelo not in _modelos_permitidos():
        abort(400, description="El modelo seleccionado no está disponible en el proveedor configurado.")
    if len(prompt_sistema) > 2000:
        abort(400, description="El prompt de sistema no puede superar 2000 caracteres.")

    try:
        precio_usd = parsear_monto_usd(datos.get("precio_usd"), minimo=Decimal("0.01"), maximo=Decimal("1000.00"))
        endpoint_prueba = validar_url_publica(endpoint_crudo)
    except ValueError as err:
        abort(400, description=str(err))

    return {
        "nombre": nombre,
        "descripcion": descripcion,
        "categoria": categoria,
        "modelo": modelo,
        "prompt_sistema": prompt_sistema,
        "precio_usd": precio_usd,
        "endpoint_prueba": endpoint_prueba,
    }


@bp.get("")
def listar_catalogo():
    """Catálogo público: muestra únicamente agentes aprobados."""
    q = request.args.get("q", "").strip()[:100]
    categoria = request.args.get("categoria", "").strip()

    condiciones = ["a.estado = 'aprobado'"]
    params = []
    if q:
        patron = f"%{escapar_like(q)}%"
        condiciones.append("(a.nombre LIKE %s ESCAPE '\\\\' OR a.descripcion LIKE %s ESCAPE '\\\\')")
        params.extend([patron, patron])
    if categoria:
        condiciones.append("a.categoria = %s")
        params.append(categoria)

    sql = (
        "SELECT a.id, a.desarrollador_id, c.nombre AS desarrollador_nombre, a.nombre, a.descripcion, "
        "a.categoria, a.modelo, a.prompt_sistema, a.precio_usd, a.endpoint_prueba, a.estado, "
        "a.nota_revision, a.creado_en "
        "FROM agentes a JOIN cuentas c ON c.id = a.desarrollador_id "
        f"WHERE {' AND '.join(condiciones)} ORDER BY a.creado_en DESC LIMIT 100"
    )
    filas = consultar(sql, tuple(params))
    return jsonify(agentes=[_serializar_agente(f) for f in filas], categorias=sorted(CATEGORIAS_VALIDAS))


@bp.get("/mios")
@rol_requerido("desarrollador")
def mis_agentes():
    usuario = usuario_actual()
    filas = consultar(
        "SELECT a.id, a.desarrollador_id, c.nombre AS desarrollador_nombre, a.nombre, a.descripcion, "
        "a.categoria, a.modelo, a.prompt_sistema, a.precio_usd, a.endpoint_prueba, a.estado, "
        "a.nota_revision, a.creado_en "
        "FROM agentes a JOIN cuentas c ON c.id = a.desarrollador_id "
        "WHERE a.desarrollador_id = %s ORDER BY a.creado_en DESC",
        (usuario["id"],),
    )
    return jsonify(agentes=[_serializar_agente(f) for f in filas])


@bp.get("/<int:agente_id>")
def detalle_agente(agente_id: int):
    fila = consultar(
        "SELECT a.id, a.desarrollador_id, c.nombre AS desarrollador_nombre, a.nombre, a.descripcion, "
        "a.categoria, a.modelo, a.prompt_sistema, a.precio_usd, a.endpoint_prueba, a.estado, "
        "a.nota_revision, a.creado_en "
        "FROM agentes a JOIN cuentas c ON c.id = a.desarrollador_id WHERE a.id = %s",
        (agente_id,),
        uno=True,
    )
    if not fila:
        abort(404, description="Agente no encontrado.")

    if fila["estado"] != "aprobado":
        usuario = usuario_actual()
        if not usuario or (usuario["rol"] != "admin" and usuario["id"] != fila["desarrollador_id"]):
            abort(404, description="Agente no encontrado.")

    return jsonify(agente=_serializar_agente(fila))


@bp.post("")
@rol_requerido("desarrollador")
def publicar_agente():
    usuario = usuario_actual()
    datos = _validar_payload_agente(request.get_json(silent=True) or {})

    agente_id = ejecutar(
        "INSERT INTO agentes "
        "(desarrollador_id, nombre, descripcion, categoria, modelo, prompt_sistema, precio_usd, endpoint_prueba, estado) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'pendiente')",
        (
            usuario["id"],
            datos["nombre"],
            datos["descripcion"],
            datos["categoria"],
            datos["modelo"],
            datos["prompt_sistema"],
            datos["precio_usd"],
            datos["endpoint_prueba"],
        ),
    )
    confirmar()

    fila = consultar(
        "SELECT a.*, c.nombre AS desarrollador_nombre FROM agentes a "
        "JOIN cuentas c ON c.id = a.desarrollador_id WHERE a.id = %s",
        (agente_id,),
        uno=True,
    )
    return jsonify(
        mensaje="Agente enviado para revisión del administrador.",
        agente=_serializar_agente(fila),
    ), 201


@bp.put("/<int:agente_id>")
@rol_requerido("desarrollador")
def editar_agente(agente_id: int):
    usuario = usuario_actual()
    existente = consultar("SELECT id, desarrollador_id FROM agentes WHERE id = %s", (agente_id,), uno=True)
    if not existente:
        abort(404, description="Agente no encontrado.")
    if existente["desarrollador_id"] != usuario["id"]:
        abort(403, description="Solo el desarrollador propietario puede modificar este agente.")

    datos = _validar_payload_agente(request.get_json(silent=True) or {})
    ejecutar(
        "UPDATE agentes "
        "SET nombre = %s, descripcion = %s, categoria = %s, modelo = %s, prompt_sistema = %s, "
        "precio_usd = %s, endpoint_prueba = %s, estado = 'pendiente', nota_revision = NULL "
        "WHERE id = %s",
        (
            datos["nombre"],
            datos["descripcion"],
            datos["categoria"],
            datos["modelo"],
            datos["prompt_sistema"],
            datos["precio_usd"],
            datos["endpoint_prueba"],
            agente_id,
        ),
    )
    confirmar()

    fila = consultar(
        "SELECT a.*, c.nombre AS desarrollador_nombre FROM agentes a "
        "JOIN cuentas c ON c.id = a.desarrollador_id WHERE a.id = %s",
        (agente_id,),
        uno=True,
    )
    return jsonify(
        mensaje="Agente actualizado y enviado nuevamente a revisión.",
        agente=_serializar_agente(fila),
    )
