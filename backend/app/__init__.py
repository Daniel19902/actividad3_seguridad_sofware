"""Fábrica de la aplicación Flask endurecida para AI Agent Marketplace."""
import logging

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException

from . import (
    db,
    rutas_admin,
    rutas_agentes,
    rutas_auth,
    rutas_ejecuciones,
    rutas_generales,
    rutas_internas,
    rutas_programaciones,
    rutas_transferencias,
)
from .config import cargar_configuracion


def create_app() -> Flask:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    app = Flask(__name__)
    app.config.update(cargar_configuracion())

    app.register_blueprint(rutas_generales.bp)
    app.register_blueprint(rutas_auth.bp)
    app.register_blueprint(rutas_admin.bp)
    app.register_blueprint(rutas_agentes.bp)
    app.register_blueprint(rutas_ejecuciones.bp)
    app.register_blueprint(rutas_programaciones.bp)
    app.register_blueprint(rutas_transferencias.bp)
    app.register_blueprint(rutas_internas.bp)
    app.teardown_appcontext(db.cerrar)

    @app.after_request
    def cabeceras_seguridad_y_cors(respuesta):
        origen = (request.headers.get("Origin") or "").rstrip("/")
        permitidos = app.config["CORS_ALLOWED_ORIGINS"]
        if origen and origen in permitidos:
            respuesta.headers["Access-Control-Allow-Origin"] = origen
            respuesta.headers["Access-Control-Allow-Credentials"] = "true"
            respuesta.headers["Access-Control-Allow-Headers"] = "Content-Type, X-API-Key, Authorization"
            respuesta.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
            respuesta.headers.add("Vary", "Origin")

        respuesta.headers["X-Content-Type-Options"] = "nosniff"
        respuesta.headers["X-Frame-Options"] = "DENY"
        respuesta.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        if request.path.startswith("/api/"):
            respuesta.headers["Cache-Control"] = "no-store"
        return respuesta

    @app.errorhandler(HTTPException)
    def error_http(error):
        return jsonify(error=error.description or error.name), error.code

    @app.errorhandler(Exception)
    def error_inesperado(_error):
        app.logger.exception("Error interno no controlado")
        return jsonify(error="Error interno del servidor."), 500

    return app
