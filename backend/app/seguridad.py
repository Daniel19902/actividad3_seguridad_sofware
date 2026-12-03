"""Utilidades de autenticación, autorización, criptografía y validación segura."""
import hashlib
import hmac
import ipaddress
import re
import secrets
import threading
import time
from collections import defaultdict, deque
from decimal import Decimal, InvalidOperation
from functools import wraps
from urllib.parse import urlparse

from flask import abort, g, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from .db import consultar

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
_HOST_INTERNOS = {
    "localhost",
    "backend",
    "db",
    "mailpit",
    "mock-api",
    "worker",
    "worker-aprobacion",
    "worker-despacho",
    "web",
    "seed",
}
_SUFIJOS_INTERNOS = (".local", ".internal", ".localhost", ".lan", ".home")

_RATE_LOCK = threading.Lock()
_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)

COLUMNAS_CUENTA_SEGURA = (
    "id, nombre, email, rol, estado, organizacion, descripcion_perfil, "
    "saldo_usd, codigo_referido, api_key_prefijo, creado_en"
)


# --------------------------------------------------------------- Contraseñas
def hash_password(password: str) -> str:
    return generate_password_hash(password, method="scrypt")


def verificar_password(hash_guardado: str, password: str) -> bool:
    if not hash_guardado or not password:
        return False
    return check_password_hash(hash_guardado, password)


# ------------------------------------------------------------------ API Keys
def hash_api_key(llave: str) -> str:
    return hashlib.sha256(llave.encode("utf-8")).hexdigest()


def generar_api_key() -> tuple[str, str, str]:
    """Devuelve (llave_plana, sha256_hex, prefijo_visible)."""
    llave = f"mk_{secrets.token_urlsafe(32)}"
    return llave, hash_api_key(llave), llave[:12]


def generar_codigo_referido() -> str:
    return f"REF{secrets.token_hex(4).upper()}"


# ------------------------------------------------------------ Serialización
def fmt_usd(valor) -> str:
    if valor is None:
        return "0.00"
    return f"{Decimal(str(valor)):.2f}"


def serializar_cuenta(fila: dict | None) -> dict | None:
    if not fila:
        return None
    return {
        "id": fila["id"],
        "nombre": fila["nombre"],
        "email": fila["email"],
        "rol": fila["rol"],
        "estado": fila["estado"],
        "organizacion": fila.get("organizacion", ""),
        "descripcion_perfil": fila.get("descripcion_perfil") or "",
        "saldo_usd": fmt_usd(fila.get("saldo_usd", 0)),
        "codigo_referido": fila.get("codigo_referido"),
        "api_key_prefijo": fila.get("api_key_prefijo"),
        "creado_en": fila["creado_en"].isoformat() if fila.get("creado_en") else None,
    }


# -------------------------------------------------------------- Validaciones
def validar_email(email: str) -> bool:
    return bool(email) and len(email) <= 254 and bool(_EMAIL_RE.match(email))


def parsear_monto_usd(valor, minimo: Decimal = Decimal("0.01"), maximo: Decimal = Decimal("100000.00")) -> Decimal:
    if isinstance(valor, bool) or valor is None:
        raise ValueError("El monto debe ser un número válido.")
    texto = str(valor).strip()
    if not texto:
        raise ValueError("El monto es obligatorio.")
    try:
        monto = Decimal(texto)
    except InvalidOperation as exc:
        raise ValueError("El monto debe ser un número decimal válido.") from exc
    if not monto.is_finite():
        raise ValueError("El monto no puede ser infinito ni NaN.")
    if monto < minimo or monto > maximo:
        raise ValueError(f"El monto debe estar entre {minimo:.2f} y {maximo:.2f} USD.")
    if monto != monto.quantize(Decimal("0.01")):
        raise ValueError("El monto admite como máximo 2 decimales.")
    return monto.quantize(Decimal("0.01"))


def validar_url_publica(url: str) -> str:
    """Valida que una URL sea HTTP(S) pública (bloquea destinos internos/privados anti-SSRF)."""
    url = url.strip()
    if not url or len(url) > 255:
        raise ValueError("El endpoint de prueba debe tener entre 1 y 255 caracteres.")
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("El endpoint de prueba debe iniciar con http:// o https://.")
    if parsed.username or parsed.password:
        raise ValueError("El endpoint de prueba no puede contener credenciales incrustadas.")
    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise ValueError("El endpoint de prueba debe tener un host válido.")
    if host in _HOST_INTERNOS or any(host.endswith(suf) for suf in _SUFIJOS_INTERNOS):
        raise ValueError("No se permiten direcciones internas o locales en el endpoint de prueba.")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified:
            raise ValueError("No se permiten direcciones IP privadas o reservadas en el endpoint de prueba.")
    except ValueError as err:
        if "No se permiten" in str(err):
            raise
        # No es una IP literal: exigir un nombre de dominio con punto válido
        if "." not in host or host.startswith(".") or host.endswith("."):
            raise ValueError("El endpoint de prueba debe usar un dominio público válido.")
    return url


def escapar_like(termino: str) -> str:
    return termino.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# ------------------------------------------------------------- Rate limiting
def cliente_ip() -> str:
    return (request.remote_addr or "desconocida").strip()


def excede_rate_limit(clave: str, max_intentos: int, ventana_seg: int) -> bool:
    ahora = time.monotonic()
    with _RATE_LOCK:
        bucket = _RATE_BUCKETS[clave]
        while bucket and ahora - bucket[0] > ventana_seg:
            bucket.popleft()
        return len(bucket) >= max_intentos


def registrar_intento(clave: str, ventana_seg: int) -> None:
    ahora = time.monotonic()
    with _RATE_LOCK:
        bucket = _RATE_BUCKETS[clave]
        while bucket and ahora - bucket[0] > ventana_seg:
            bucket.popleft()
        bucket.append(ahora)


def limpiar_intentos(clave: str) -> None:
    with _RATE_LOCK:
        _RATE_BUCKETS.pop(clave, None)


# ---------------------------------------------------- Autenticación / Sesión
def usuario_actual() -> dict | None:
    """Revalida la sesión contra el estado vigente en BD (cacheado por request en flask.g)."""
    if "usuario_actual_resuelto" in g:
        return g.usuario_actual_resuelto

    id_cuenta = session.get("id_cuenta")
    if not id_cuenta:
        g.usuario_actual_resuelto = None
        return None

    cuenta = consultar(
        f"SELECT {COLUMNAS_CUENTA_SEGURA} FROM cuentas WHERE id = %s",
        (id_cuenta,),
        uno=True,
    )
    if not cuenta or cuenta["estado"] != "activo":
        session.clear()
        g.usuario_actual_resuelto = None
        return None

    usuario = serializar_cuenta(cuenta)
    g.usuario_actual_resuelto = usuario
    return usuario


def extraer_api_key_request() -> str:
    llave = request.headers.get("X-API-Key", "").strip()
    if llave:
        return llave
    auth = request.headers.get("Authorization", "").strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return ""


def usuario_por_api_key() -> dict | None:
    """Autentica una cuenta activa a partir de su API Key (hash SHA-256 + compare_digest)."""
    if "usuario_api_key_resuelto" in g:
        return g.usuario_api_key_resuelto

    llave = extraer_api_key_request()
    if not llave or len(llave) > 128:
        g.usuario_api_key_resuelto = None
        return None

    digest = hash_api_key(llave)
    cuenta = consultar(
        f"SELECT {COLUMNAS_CUENTA_SEGURA}, api_key_hash FROM cuentas WHERE api_key_hash = %s",
        (digest,),
        uno=True,
    )
    if not cuenta or not cuenta.get("api_key_hash"):
        g.usuario_api_key_resuelto = None
        return None
    if not hmac.compare_digest(cuenta["api_key_hash"], digest):
        g.usuario_api_key_resuelto = None
        return None
    if cuenta["estado"] != "activo":
        g.usuario_api_key_resuelto = None
        return None

    usuario = serializar_cuenta(cuenta)
    g.usuario_api_key_resuelto = usuario
    return usuario


def login_requerido(vista):
    @wraps(vista)
    def envoltura(*args, **kwargs):
        if usuario_actual() is None:
            abort(401, description="Debe iniciar sesión para acceder a este recurso.")
        return vista(*args, **kwargs)

    return envoltura


def rol_requerido(*roles):
    """Uso: @rol_requerido("admin") debajo de la definición de la ruta."""

    def decorador(vista):
        @wraps(vista)
        def envoltura(*args, **kwargs):
            usuario = usuario_actual()
            if usuario is None:
                abort(401, description="Debe iniciar sesión para acceder a este recurso.")
            if usuario["rol"] not in roles:
                abort(403, description="No tiene permisos para realizar esta acción.")
            return vista(*args, **kwargs)

        return envoltura

    return decorador


def api_key_requerida(vista):
    @wraps(vista)
    def envoltura(*args, **kwargs):
        if usuario_por_api_key() is None:
            abort(401, description="API key inválida, ausente o cuenta inactiva.")
        return vista(*args, **kwargs)

    return envoltura


def sesion_o_api_key_requerida(vista):
    @wraps(vista)
    def envoltura(*args, **kwargs):
        if usuario_actual() is None and usuario_por_api_key() is None:
            abort(401, description="Debe autenticarse con sesión o API key válida.")
        return vista(*args, **kwargs)

    return envoltura
