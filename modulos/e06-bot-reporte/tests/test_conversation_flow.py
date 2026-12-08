"""Pruebas de integración sobre la máquina de estados conversacional (ConversationHandler)."""

import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from telegram.ext import ConversationHandler

from database.db_manager import DatabaseManager
from handlers.query_flow import obtener_handler_consulta
from handlers.report_flow import (
    CONFIRMANDO_CATEGORIA,
    CONFIRMANDO_COLONIA,
    CONFIRMANDO_RESUMEN,
    ESPERANDO_DESCRIPCION,
    ESPERANDO_FECHA_HORA,
    ESPERANDO_UBICACION,
    construir_conversation_handler,
)


def _crear_contexto() -> MagicMock:
    ctx = MagicMock()
    ctx.user_data = {}
    ctx.args = []
    return ctx


def _crear_update_mensaje(texto: str | None = None, location=None, user_id: int = 555001):
    msg = MagicMock()
    msg.text = texto
    msg.location = location
    msg.reply_text = AsyncMock()
    return SimpleNamespace(
        message=msg,
        effective_message=msg,
        effective_user=SimpleNamespace(id=user_id),
        callback_query=None,
    )


def _crear_update_callback(data: str, user_id: int = 555001):
    msg = MagicMock()
    msg.reply_text = AsyncMock()
    query = MagicMock()
    query.data = data
    query.message = msg
    query.answer = AsyncMock()
    query.edit_message_text = AsyncMock()
    query.edit_message_reply_markup = AsyncMock()
    return SimpleNamespace(
        message=None,
        effective_message=msg,
        effective_user=SimpleNamespace(id=user_id),
        callback_query=query,
    )


def test_recorrido_completo_y_consulta_folio(tmp_path: Path) -> None:
    """Simula el recorrido íntegro desde /reportar hasta /mireporte VSLP-TG-0001."""

    async def ejecutar() -> None:
        db = DatabaseManager(str(tmp_path / "flow.db"))
        db.inicializar_bd()
        conv = construir_conversation_handler(db)
        ctx = _crear_contexto()

        # 1. /reportar -> ESPERANDO_UBICACION
        upd_start = _crear_update_mensaje("/reportar")
        estado = await conv.entry_points[0].callback(upd_start, ctx)
        assert estado == ESPERANDO_UBICACION

        # 2. Envío de GPS en Centro Histórico SLP -> CONFIRMANDO_COLONIA
        loc = SimpleNamespace(latitude=22.1515, longitude=-100.9763)
        upd_gps = _crear_update_mensaje(location=loc)
        estado = await conv.states[ESPERANDO_UBICACION][0].callback(upd_gps, ctx)
        assert estado == CONFIRMANDO_COLONIA
        assert ctx.user_data["colonia"] == "Centro Histórico"

        # 3. Confirmar colonia -> ESPERANDO_DESCRIPCION
        upd_col = _crear_update_callback("col_confirmar")
        estado = await conv.states[CONFIRMANDO_COLONIA][0].callback(upd_col, ctx)
        assert estado == ESPERANDO_DESCRIPCION

        # 4. Enviar descripción -> CONFIRMANDO_CATEGORIA
        upd_desc = _crear_update_mensaje("Me robaron el celular caminando por la calle")
        estado = await conv.states[ESPERANDO_DESCRIPCION][0].callback(upd_desc, ctx)
        assert estado == CONFIRMANDO_CATEGORIA
        assert ctx.user_data["categoria_clave"] == "RTR"

        # 5. Confirmar categoría -> ESPERANDO_FECHA_HORA
        upd_cat = _crear_update_callback("cat_confirmar")
        estado = await conv.states[CONFIRMANDO_CATEGORIA][0].callback(upd_cat, ctx)
        assert estado == ESPERANDO_FECHA_HORA

        # 6. Seleccionar 'Ahora' -> CONFIRMANDO_RESUMEN
        upd_fecha = _crear_update_callback("fecha_ahora")
        estado = await conv.states[ESPERANDO_FECHA_HORA][0].callback(upd_fecha, ctx)
        assert estado == CONFIRMANDO_RESUMEN

        # 7. Confirmar envío -> ConversationHandler.END y memoria limpia
        upd_env = _crear_update_callback("rep_enviar")
        estado = await conv.states[CONFIRMANDO_RESUMEN][0].callback(upd_env, ctx)
        assert estado == ConversationHandler.END
        assert ctx.user_data == {}

        # 8. Consultar folio con /mireporte VSLP-TG-0001
        query_handler = obtener_handler_consulta(db)
        upd_q = _crear_update_mensaje("/mireporte VSLP-TG-0001")
        ctx.args = ["VSLP-TG-0001"]
        await query_handler.callback(upd_q, ctx)
        texto_respuesta = upd_q.message.reply_text.call_args[0][0]
        assert "VSLP-TG-0001" in texto_respuesta
        assert "Recibido - Pendiente de validación" in texto_respuesta

    asyncio.run(ejecutar())


def test_cancelar_y_timeout_limpian_memoria(tmp_path: Path) -> None:
    """Verifica que /cancelar y TIMEOUT liberen user_data y cierren la sesión."""

    async def ejecutar() -> None:
        db = DatabaseManager(str(tmp_path / "cancel.db"))
        db.inicializar_bd()
        conv = construir_conversation_handler(db)
        ctx = _crear_contexto()

        upd_start = _crear_update_mensaje("/reportar")
        await conv.entry_points[0].callback(upd_start, ctx)
        ctx.user_data["colonia"] = "Tequisquiapan"

        # Probar /cancelar
        upd_cancel = _crear_update_mensaje("/cancelar")
        estado = await conv.fallbacks[0].callback(upd_cancel, ctx)
        assert estado == ConversationHandler.END
        assert ctx.user_data == {}

        # Probar TIMEOUT
        ctx.user_data["colonia"] = "Lomas 1a Sección"
        upd_timeout = _crear_update_mensaje("cualquier texto")
        estado_t = await conv.states[ConversationHandler.TIMEOUT][0].callback(upd_timeout, ctx)
        assert estado_t == ConversationHandler.END
        assert ctx.user_data == {}

    asyncio.run(ejecutar())
