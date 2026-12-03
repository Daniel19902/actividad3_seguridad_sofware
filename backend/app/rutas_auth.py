"""Registro, inicio y cierre de sesión con controles de seguridad."""
from flask import Blueprint, abort, current_app, jsonify, request, session

from . import correo
from .db import confirmar, consultar, ejecutar
from .seguridad import (
    COLUMNAS_CUENTA_SEGURA,
    cliente_ip,
    excede_rate_limit,
    hash_password,
    limpiar_intentos,
    login_requerido,
    registrar_intento,
    serializar_cuenta,
    usuario_actual,
    validar_email,
    verificar_password,
)

bp = Blueprint("auth", __name__, url_prefix="/api/auth")


def _datos() -> dict:
    return request.get_json(silent=True) or {}


@bp.post("/registro")
def registro():
    clave_rl = f"registro:{cliente_ip()}"
    if excede_rate_limit(clave_rl, max_intentos=20, ventana_seg=600):
        abort(429, description="Demasiados intentos de registro. Intente nuevamente en unos minutos.")
    registrar_intento(clave_rl, ventana_seg=600)

    datos = _datos()
    nombre = str(datos.get("nombre", "")).strip()
    email = str(datos.get("email", "")).strip().lower()
    password = str(datos.get("password", ""))
    rol = str(datos.get("rol", "")).strip().lower()
    organizacion = str(datos.get("organizacion", "")).strip()
    descripcion_perfil = str(datos.get("descripcion_perfil", "")).strip()
    codigo_referido = str(datos.get("codigo_referido", "")).strip().upper()

    if len(nombre) < 2 or len(nombre) > 120:
        abort(400, description="El nombre debe tener entre 2 y 120 caracteres.")
    if not validar_email(email):
        abort(400, description="Debe ingresar un correo electrónico válido.")
    if len(password) < 8 or len(password) > 128:
        abort(400, description="La contraseña debe tener entre 8 y 128 caracteres.")
    if len(organizacion) > 120:
        abort(400, description="La organización no puede superar 120 caracteres.")
    if len(descripcion_perfil) > 1000:
        abort(400, description="La descripción del perfil no puede superar 1000 caracteres.")

    roles_caso = current_app.config["CASO"]["roles"]
    config_rol = roles_caso.get(rol)
    if not config_rol or not config_rol.get("registro_publico"):
        abort(400, description="Tipo de cuenta no permitido para registro público.")

    if consultar("SELECT id FROM cuentas WHERE email = %s", (email,), uno=True):
        return jsonify(error="El correo ya está registrado."), 409

    referido_por_id = None
    if codigo_referido:
        referidor = consultar(
            "SELECT id, estado FROM cuentas WHERE codigo_referido = %s",
            (codigo_referido,),
            uno=True,
        )
        if not referidor or referidor["estado"] != "activo":
            abort(400, description="El código de referido no es válido o no pertenece a una cuenta activa.")
        referido_por_id = referidor["id"]

    estado = "pendiente" if config_rol.get("requiere_aprobacion", True) else "activo"
    ejecutar(
        "INSERT INTO cuentas "
        "(nombre, email, password_hash, rol, estado, organizacion, descripcion_perfil, referido_por_id) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        (
            nombre,
            email,
            hash_password(password),
            rol,
            estado,
            organizacion,
            descripcion_perfil,
            referido_por_id,
        ),
    )
    confirmar()

    texto = (
        "Su cuenta fue creada y quedó pendiente de aprobación. "
        "Recibirá un correo con sus credenciales API cuando sea activada."
    )
    correo.enviar(email, "Registro recibido - AI Agent Marketplace", f"Hola {nombre},\n\n{texto}\n")
    return jsonify(mensaje=texto, estado=estado), 201


@bp.post("/ingresar")
def ingresar():
    datos = _datos()
    email = str(datos.get("email", "")).strip().lower()
    password = str(datos.get("password", ""))

    clave_rl = f"login:{cliente_ip()}:{email}"
    if excede_rate_limit(clave_rl, max_intentos=10, ventana_seg=300):
        abort(429, description="Demasiados intentos fallidos. Espere unos minutos antes de reintentar.")

    if not email or not password:
        registrar_intento(clave_rl, ventana_seg=300)
        return jsonify(error="Correo o contraseña incorrectos."), 401

    cuenta = consultar(
        f"SELECT {COLUMNAS_CUENTA_SEGURA}, password_hash FROM cuentas WHERE email = %s",
        (email,),
        uno=True,
    )
    if not cuenta or not verificar_password(cuenta.get("password_hash", ""), password):
        registrar_intento(clave_rl, ventana_seg=300)
        return jsonify(error="Correo o contraseña incorrectos."), 401

    if cuenta["estado"] != "activo":
        return jsonify(error=f"La cuenta se encuentra en estado '{cuenta['estado']}'."), 403

    limpiar_intentos(clave_rl)
    session.clear()
    session.permanent = True
    session["id_cuenta"] = cuenta["id"]
    return jsonify(usuario=serializar_cuenta(cuenta))


@bp.post("/salir")
def salir():
    session.clear()
    return jsonify(mensaje="Sesión cerrada.")


@bp.get("/yo")
@login_requerido
def yo():
    return jsonify(usuario=usuario_actual())
