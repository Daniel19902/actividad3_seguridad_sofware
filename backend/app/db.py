"""Acceso a la base de datos MySQL con transacciones explícitas."""
import mysql.connector
from flask import current_app, g


def conexion():
    if "db" not in g:
        g.db = mysql.connector.connect(**current_app.config["DB"], autocommit=False)
    return g.db


def cerrar(_excepcion=None):
    db = g.pop("db", None)
    if db is not None:
        try:
            if db.in_transaction:
                db.rollback()
        except mysql.connector.Error:
            pass
        db.close()


def consultar(sql: str, parametros: tuple = (), uno: bool = False):
    cursor = conexion().cursor(dictionary=True)
    try:
        cursor.execute(sql, parametros)
        return cursor.fetchone() if uno else cursor.fetchall()
    finally:
        cursor.close()


def ejecutar(sql: str, parametros: tuple = ()) -> int:
    """Ejecuta INSERT/UPDATE/DELETE. Devuelve el id insertado (si aplica)."""
    cursor = conexion().cursor()
    try:
        cursor.execute(sql, parametros)
        return cursor.lastrowid
    finally:
        cursor.close()


def ejecutar_con_conteo(sql: str, parametros: tuple = ()) -> int:
    """Ejecuta UPDATE/DELETE y devuelve el número de filas afectadas."""
    cursor = conexion().cursor()
    try:
        cursor.execute(sql, parametros)
        return cursor.rowcount
    finally:
        cursor.close()


def confirmar():
    conexion().commit()


def revertir():
    db = g.get("db")
    if db is not None:
        db.rollback()
