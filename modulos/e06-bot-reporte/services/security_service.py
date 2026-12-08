"""Servicio de privacidad criptográfica (SHA-256 + Salt) y control anti-spam local."""

import hashlib
import re
from datetime import datetime, timezone, timedelta

import config

FOLIO_REGEX = re.compile(r"^(VSLP-TG-\d{4,}|VS-[0-9A-F]{10}|E08-DEMO-\d{3})$")


def hash_user(telegram_user_id: int | str, salt: str | None = None) -> str:
    """Genera un identificador irreversible SHA-256 con sal para el usuario de Telegram."""
    secreto = salt if salt is not None else config.HASH_SALT
    carga = f"{secreto}:{telegram_user_id}".encode("utf-8")
    return hashlib.sha256(carga).hexdigest()


def validar_formato_folio(folio: str) -> bool:
    """Valida que el folio cumpla el patrón VSLP-TG-XXXX o VS-XXXXXXXXXX (E01)."""
    if not folio:
        return False
    return bool(FOLIO_REGEX.match(folio.strip().upper()))


def verificar_antispam(
    db_manager,
    user_hash: str,
    descripcion: str,
    ventana_segundos: int | None = None,
) -> bool:
    """Retorna True si el usuario puede enviar el reporte; False si hay duplicado reciente."""
    ventana = (
        ventana_segundos
        if ventana_segundos is not None
        else config.ANTI_SPAM_WINDOW_SECONDS
    )
    ultimo = db_manager.obtener_ultimo_reporte_usuario(user_hash)
    if not ultimo:
        return True

    descripcion_actual = descripcion.strip().lower()
    descripcion_previa = str(ultimo.get("descripcion", "")).strip().lower()
    if descripcion_actual != descripcion_previa:
        return True

    try:
        fecha_previa = datetime.fromisoformat(ultimo["fecha_registro"])
        ahora = datetime.now(timezone(timedelta(hours=-6)))
        if fecha_previa.tzinfo is None:
            fecha_previa = fecha_previa.replace(tzinfo=timezone(timedelta(hours=-6)))
        diferencia = (ahora - fecha_previa).total_seconds()
        return diferencia >= ventana
    except (KeyError, ValueError):
        return True
