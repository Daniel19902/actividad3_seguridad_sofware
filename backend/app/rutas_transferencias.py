"""Transferencias de crédito en USD entre usuarios y movimientos de saldo."""
from decimal import Decimal

from flask import Blueprint, abort, jsonify, request

from . import servicios
from .db import consultar
from .seguridad import fmt_usd, login_requerido, parsear_monto_usd, rol_requerido, usuario_actual, validar_email

bp = Blueprint("transferencias", __name__, url_prefix="/api/transferencias")


@bp.get("")
@login_requerido
def listar_transferencias():
    usuario = usuario_actual()
    filas = consultar(
        "SELECT t.id, t.origen_id, o.nombre AS origen_nombre, o.email AS origen_email, "
        "t.destino_id, d.nombre AS destino_nombre, d.email AS destino_email, "
        "t.monto_usd, t.nota, t.creado_en "
        "FROM transferencias t "
        "JOIN cuentas o ON o.id = t.origen_id "
        "JOIN cuentas d ON d.id = t.destino_id "
        "WHERE t.origen_id = %s OR t.destino_id = %s "
        "ORDER BY t.creado_en DESC LIMIT 100",
        (usuario["id"], usuario["id"]),
    )
    transferencias = [
        {
            "id": f["id"],
            "direccion": "enviada" if f["origen_id"] == usuario["id"] else "recibida",
            "contraparte_nombre": f["destino_nombre"] if f["origen_id"] == usuario["id"] else f["origen_nombre"],
            "contraparte_email": f["destino_email"] if f["origen_id"] == usuario["id"] else f["origen_email"],
            "monto_usd": fmt_usd(f["monto_usd"]),
            "nota": f["nota"],
            "creado_en": f["creado_en"].isoformat() if f.get("creado_en") else None,
        }
        for f in filas
    ]

    movs = consultar(
        "SELECT id, tipo, monto_usd, saldo_resultante_usd, descripcion, creado_en "
        "FROM movimientos_saldo WHERE cuenta_id = %s ORDER BY creado_en DESC, id DESC LIMIT 100",
        (usuario["id"],),
    )
    movimientos = [
        {
            "id": m["id"],
            "tipo": m["tipo"],
            "monto_usd": fmt_usd(m["monto_usd"]),
            "saldo_resultante_usd": fmt_usd(m["saldo_resultante_usd"]),
            "descripcion": m["descripcion"],
            "creado_en": m["creado_en"].isoformat() if m.get("creado_en") else None,
        }
        for m in movs
    ]

    return jsonify(
        saldo_usd=usuario["saldo_usd"],
        transferencias=transferencias,
        movimientos=movimientos,
    )


@bp.post("")
@rol_requerido("desarrollador", "empresa")
def crear_transferencia():
    usuario = usuario_actual()
    datos = request.get_json(silent=True) or {}
    destino_email = str(datos.get("destino_email", "")).strip().lower()
    nota = str(datos.get("nota", "")).strip()

    if not validar_email(destino_email):
        abort(400, description="Debe indicar un correo electrónico destino válido.")
    if len(nota) > 255:
        abort(400, description="La nota no puede superar 255 caracteres.")

    try:
        monto_usd = parsear_monto_usd(datos.get("monto_usd"), minimo=Decimal("0.01"), maximo=Decimal("100000.00"))
    except ValueError as err:
        abort(400, description=str(err))

    try:
        resultado = servicios.transferir_saldo_transaccional(
            origen_id=usuario["id"],
            destino_email=destino_email,
            monto_usd=monto_usd,
            nota=nota,
        )
        return jsonify(mensaje="Transferencia realizada con éxito.", transferencia=resultado), 201
    except servicios.ErrorNegocio as err:
        return jsonify(error=err.mensaje), err.codigo
