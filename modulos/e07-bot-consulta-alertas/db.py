"""Adaptador de compatibilidad E07 hacia el DatabaseManager unificado (E06 + E07)."""

from __future__ import annotations

import sys
from pathlib import Path

E06_DIR = Path(__file__).resolve().parent.parent / "e06-bot-reporte"
if str(E06_DIR) not in sys.path:
    sys.path.insert(0, str(E06_DIR))

import config  # noqa: E402
from database.db_manager import DatabaseManager  # noqa: E402

DB_NAME = config.DB_PATH


def _manager() -> DatabaseManager:
    return DatabaseManager(DB_NAME)


def init_db() -> None:
    """Inicializa la base de datos SQLite unificada (tablas reportes y suscripciones)."""
    _manager().inicializar_bd()


def crear_suscripcion(
    chat_id: str,
    lat: float,
    lon: float,
    radio_m: int,
    colonia: str = "San Luis Potosí",
) -> int:
    """Registra una suscripción en la base unificada y devuelve su ID numérico."""
    sub = _manager().crear_suscripcion(chat_id, lat, lon, radio_m, colonia=colonia)
    return int(sub["id"])


def listar_suscripciones(chat_id: str) -> list[dict]:
    """Devuelve las suscripciones activas para un chat_id."""
    return _manager().listar_suscripciones(chat_id)


def eliminar_suscripcion(sub_id: int, chat_id: str) -> bool:
    """Elimina la suscripción indicada si pertenece al chat_id."""
    return _manager().eliminar_suscripcion(sub_id, chat_id)
