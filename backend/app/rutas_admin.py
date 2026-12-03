"""Panel de administración: aprobación/rechazo de cuentas y agentes."""
from flask import Blueprint, abort, jsonify, request

from . import correo, servicios
from .db import confirmar, consultar, ejecutar
from .seguridad import COLUMNAS_CUENTA_SEGURA, fmt_usd, rol_requerido, serializar_cuenta

bp = Blueprint("admin", __name__, url_prefix="/api/admin")


@bp.get("/cuentas")
@rol_requerido("admin")
def listar_cuentas():
    estado = request.args.get("estado", "").strip().lower()
    if estado and estado not in {"pendiente", "activo", "rechazado", "suspendido"}:
        abort(400, description="Estado de filtro no válido.")

    if estado:
        filas = consultar(
            f"SELECT {COLUMNAS_CUENTA_SEGURA}, referido_por_id, referido_bonificado "
            "FROM cuentas WHERE estado = %s ORDER BY creado_en DESC",
            (estado,),
        )
    else:
        filas = consultar(
            f"SELECT {COLUMNAS_CUENTA_SEGURA}, referido_por_id, referido_bonificado "
            "FROM cuentas ORDER BY FIELD(estado, 'pendiente', 'activo', 'rechazado', 'suspendido'), creado_en DESC"
        )

    resultado = []
    for fila in filas:
        item = serializar_cuenta(fila)
        item["perfil_completo"] = servicios.perfil_completo_para_bot(fila)
        item["tiene_referidor"] = fila.get("referido_por_id") is not None
        item["referido_bonificado"] = bool(fila.get("referido_bonificado"))
        resultado.append(item)
    return jsonify(cuentas=resultado)


@bp.post("/cuentas/<int:cuenta_id>/aprobar")
@rol_requerido("admin")
def aprobar_cuenta(cuenta_id: int):
    try:
        cuenta, _llave = servicios.aprobar_cuenta_transaccional(cuenta_id, origen="panel de administración")
        return jsonify(
            mensaje="Cuenta aprobada. Se enviaron las credenciales API por correo.",
            cuenta=cuenta,
        )
    except servicios.ErrorNegocio as err:
        return jsonify(error=err.mensaje), err.codigo


@bp.post("/cuentas/<int:cuenta_id>/rechazar")
@rol_requerido("admin")
def rechazar_cuenta(cuenta_id: int):
    datos = request.get_json(silent=True) or {}
    motivo = str(datos.get("motivo", "")).strip()[:255]
    try:
        cuenta = servicios.rechazar_cuenta_transaccional(cuenta_id, motivo=motivo)
        return jsonify(mensaje="Cuenta rechazada.", cuenta=cuenta)
    except servicios.ErrorNegocio as err:
        return jsonify(error=err.mensaje), err.codigo


@bp.get("/agentes")
@rol_requerido("admin")
def listar_agentes_admin():
    estado = request.args.get("estado", "").strip().lower()
    if estado and estado not in {"pendiente", "aprobado", "rechazado"}:
        abort(400, description="Estado de filtro no válido.")

    base_sql = (
        "SELECT a.id, a.desarrollador_id, c.nombre AS desarrollador_nombre, c.email AS desarrollador_email, "
        "a.nombre, a.descripcion, a.categoria, a.modelo, a.prompt_sistema, a.precio_usd, "
        "a.endpoint_prueba, a.estado, a.nota_revision, a.creado_en "
        "FROM agentes a JOIN cuentas c ON c.id = a.desarrollador_id "
    )
    if estado:
        filas = consultar(base_sql + "WHERE a.estado = %s ORDER BY a.creado_en DESC", (estado,))
    else:
        filas = consultar(
            base_sql + "ORDER BY FIELD(a.estado, 'pendiente', 'aprobado', 'rechazado'), a.creado_en DESC"
        )

    agentes = [
        {
            "id": f["id"],
            "desarrollador_id": f["desarrollador_id"],
            "desarrollador_nombre": f["desarrollador_nombre"],
            "desarrollador_email": f["desarrollador_email"],
            "nombre": f["nombre"],
            "descripcion": f["descripcion"],
            "categoria": f["categoria"],
            "modelo": f["modelo"],
            "prompt_sistema": f["prompt_sistema"] or "",
            "precio_usd": fmt_usd(f["precio_usd"]),
            "endpoint_prueba": f["endpoint_prueba"],
            "estado": f["estado"],
            "nota_revision": f["nota_revision"] or "",
            "creado_en": f["creado_en"].isoformat() if f.get("creado_en") else None,
        }
        for f in filas
    ]
    return jsonify(agentes=agentes)


@bp.post("/agentes/<int:agente_id>/aprobar")
@rol_requerido("admin")
def aprobar_agente(agente_id: int):
    agente = consultar(
        "SELECT a.id, a.nombre, a.estado, c.email, c.nombre AS dev_nombre "
        "FROM agentes a JOIN cuentas c ON c.id = a.desarrollador_id WHERE a.id = %s",
        (agente_id,),
        uno=True,
    )
    if not agente:
        abort(404, description="Agente no encontrado.")

    datos = request.get_json(silent=True) or {}
    nota = str(datos.get("nota", "")).strip()[:255]
    ejecutar(
        "UPDATE agentes SET estado = 'aprobado', nota_revision = %s WHERE id = %s",
        (nota or None, agente_id),
    )
    confirmar()

    correo.enviar(
        agente["email"],
        f"Agente aprobado: {agente['nombre']}",
        f"Hola {agente['dev_nombre']},\n\nTu agente '{agente['nombre']}' fue aprobado y ya es visible en el catálogo.\n",
    )
    return jsonify(mensaje="Agente aprobado y publicado en el catálogo.")


@bp.post("/agentes/<int:agente_id>/rechazar")
@rol_requerido("admin")
def rechazar_agente(agente_id: int):
    agente = consultar(
        "SELECT a.id, a.nombre, a.estado, c.email, c.nombre AS dev_nombre "
        "FROM agentes a JOIN cuentas c ON c.id = a.desarrollador_id WHERE a.id = %s",
        (agente_id,),
        uno=True,
    )
    if not agente:
        abort(404, description="Agente no encontrado.")

    datos = request.get_json(silent=True) or {}
    nota = str(datos.get("nota", "")).strip()[:255]
    ejecutar(
        "UPDATE agentes SET estado = 'rechazado', nota_revision = %s WHERE id = %s",
        (nota or "No cumple las políticas del catálogo.", agente_id),
    )
    confirmar()

    correo.enviar(
        agente["email"],
        f"Agente rechazado: {agente['nombre']}",
        (
            f"Hola {agente['dev_nombre']},\n\n"
            f"Tu agente '{agente['nombre']}' fue rechazado.\n"
            f"Observación: {nota or 'No cumple las políticas del catálogo.'}\n"
        ),
    )
    return jsonify(mensaje="Agente rechazado.")
