"""Rutas generales: salud, configuración pública, directorio, perfil, referidos y modelos."""
from flask import Blueprint, abort, current_app, jsonify, request

from . import api_externa, correo, servicios
from .db import confirmar, consultar, ejecutar
from .seguridad import (
    COLUMNAS_CUENTA_SEGURA,
    escapar_like,
    fmt_usd,
    generar_api_key,
    login_requerido,
    rol_requerido,
    serializar_cuenta,
    usuario_actual,
)

bp = Blueprint("general", __name__, url_prefix="/api")


@bp.get("/salud")
def salud():
    consultar("SELECT 1 AS ok", uno=True)
    return jsonify(estado="ok")


@bp.get("/config")
def config_publica():
    caso = current_app.config["CASO"]
    roles_publicos = {
        clave: {
            "etiqueta": datos["etiqueta"],
            "registro_publico": bool(datos.get("registro_publico")),
            "requiere_aprobacion": bool(datos.get("requiere_aprobacion")),
        }
        for clave, datos in caso["roles"].items()
    }
    return jsonify(
        caso=caso["clave"],
        nombre=caso["nombre"],
        roles=roles_publicos,
    )


# ----------------------------------------------------------------- Directorio
@bp.get("/directorio")
def directorio():
    """Busca cuentas activas por nombre u organización usando consulta parametrizada."""
    termino = request.args.get("q", "").strip()[:100]
    patron = f"%{escapar_like(termino)}%"
    resultados = consultar(
        "SELECT id, nombre, rol, organizacion FROM cuentas "
        "WHERE estado = 'activo' AND (nombre LIKE %s ESCAPE '\\\\' OR organizacion LIKE %s ESCAPE '\\\\') "
        "ORDER BY nombre LIMIT 100",
        (patron, patron),
    )
    return jsonify(resultados=resultados)


# --------------------------------------------------------------------- Perfil
@bp.get("/perfil")
@login_requerido
def ver_perfil():
    return jsonify(cuenta=usuario_actual())


@bp.put("/perfil")
@login_requerido
def actualizar_perfil():
    usuario = usuario_actual()
    datos = request.get_json(silent=True) or {}
    nombre = str(datos.get("nombre", usuario["nombre"])).strip()
    organizacion = str(datos.get("organizacion", usuario["organizacion"])).strip()
    descripcion = str(datos.get("descripcion_perfil", usuario["descripcion_perfil"])).strip()

    if len(nombre) < 2 or len(nombre) > 120:
        abort(400, description="El nombre debe tener entre 2 y 120 caracteres.")
    if len(organizacion) > 120:
        abort(400, description="La organización no puede superar 120 caracteres.")
    if len(descripcion) > 1000:
        abort(400, description="La descripción del perfil no puede superar 1000 caracteres.")

    ejecutar(
        "UPDATE cuentas SET nombre = %s, organizacion = %s, descripcion_perfil = %s WHERE id = %s",
        (nombre, organizacion, descripcion, usuario["id"]),
    )
    confirmar()

    actualizada = consultar(
        f"SELECT {COLUMNAS_CUENTA_SEGURA} FROM cuentas WHERE id = %s",
        (usuario["id"],),
        uno=True,
    )
    return jsonify(cuenta=serializar_cuenta(actualizada))


@bp.get("/cuentas/<int:id_cuenta>")
@login_requerido
def ver_cuenta_propia(id_cuenta: int):
    """Compatibilidad segura: solo el propietario o un administrador puede ver el detalle."""
    usuario = usuario_actual()
    if usuario["id"] != id_cuenta and usuario["rol"] != "admin":
        abort(403, description="No tiene permisos para consultar esta cuenta.")
    cuenta = consultar(
        f"SELECT {COLUMNAS_CUENTA_SEGURA} FROM cuentas WHERE id = %s",
        (id_cuenta,),
        uno=True,
    )
    if not cuenta:
        abort(404, description="Cuenta no encontrada.")
    return jsonify(cuenta=serializar_cuenta(cuenta))


@bp.put("/cuentas/<int:id_cuenta>")
@login_requerido
def actualizar_cuenta_propia(id_cuenta: int):
    """Compatibilidad segura sin IDOR ni Mass Assignment: solo campos editables propios."""
    usuario = usuario_actual()
    if usuario["id"] != id_cuenta:
        abort(403, description="Solo puede modificar su propio perfil.")
    return actualizar_perfil()


@bp.post("/perfil/regenerar-api-key")
@rol_requerido("desarrollador", "empresa")
def regenerar_api_key():
    """Rota la API key del usuario autenticado (guardando solo el hash SHA-256)."""
    usuario = usuario_actual()
    llave_plana, llave_hash, llave_prefijo = generar_api_key()
    ejecutar(
        "UPDATE cuentas SET api_key_hash = %s, api_key_prefijo = %s WHERE id = %s",
        (llave_hash, llave_prefijo, usuario["id"]),
    )
    confirmar()

    correo.enviar(
        usuario["email"],
        "API Key regenerada - AI Agent Marketplace",
        (
            f"Hola {usuario['nombre']},\n\n"
            f"Se generó una nueva API key para tu cuenta y la anterior quedó revocada.\n"
            f"Nueva API Key: {llave_plana}\n"
        ),
    )
    return jsonify(
        mensaje="API key regenerada. La llave anterior quedó revocada.",
        api_key=llave_plana,
        api_key_prefijo=llave_prefijo,
    )


# ------------------------------------------------------------------ Referidos
@bp.get("/referidos")
@login_requerido
def mis_referidos():
    usuario = usuario_actual()
    referidos = consultar(
        "SELECT id, nombre, email, rol, estado, referido_bonificado, creado_en "
        "FROM cuentas WHERE referido_por_id = %s ORDER BY creado_en DESC",
        (usuario["id"],),
    )
    bonificados = sum(1 for r in referidos if r["referido_bonificado"])
    total_ganado = bonificados * servicios.BONO_REFERIDO_USD
    lista = [
        {
            "id": r["id"],
            "nombre": r["nombre"],
            "email": r["email"],
            "rol": r["rol"],
            "estado": r["estado"],
            "bonificado": bool(r["referido_bonificado"]),
            "creado_en": r["creado_en"].isoformat() if r.get("creado_en") else None,
        }
        for r in referidos
    ]
    return jsonify(
        codigo_referido=usuario["codigo_referido"],
        bono_por_referido_usd=fmt_usd(servicios.BONO_REFERIDO_USD),
        total_referidos=len(lista),
        referidos_bonificados=bonificados,
        total_ganado_usd=fmt_usd(total_ganado),
        referidos=lista,
    )


# -------------------------------------------------------- Modelos API externa
@bp.get("/modelos")
@login_requerido
def listar_modelos():
    """Consulta únicamente la ruta fija /models de la API externa configurada (sin SSRF)."""
    try:
        modelos = servicios.obtener_modelos_disponibles()
        return jsonify(modelos=modelos)
    except api_externa.ErrorApiExterna:
        return jsonify(error="No fue posible consultar los modelos del proveedor de IA."), 502
