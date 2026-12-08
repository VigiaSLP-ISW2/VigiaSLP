"""Punto de entrada principal del Bot Unificado de Telegram VigíaSLP — Módulos E06 + E07."""

import asyncio
import logging
import time
from telegram import BotCommand
from telegram.ext import Application

import config
from database.api_adapter import E01ApiClient
from database.db_manager import DatabaseManager
from handlers.alerts_flow import (
    construir_conversation_handler_alertas,
    obtener_handlers_alertas_consulta,
    revisar_nuevos_reportes_suscripciones,
)
from handlers.query_flow import obtener_handler_consulta
from handlers.report_flow import construir_conversation_handler
from handlers.start_help import obtener_handlers_inicio_ayuda

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

COMANDOS_TELEGRAM: list[BotCommand] = [
    BotCommand("start", "Bienvenida y menú principal"),
    BotCommand("reportar", "Registrar un nuevo reporte ciudadano (E06)"),
    BotCommand("mireporte", "Consultar estado de un folio (E06)"),
    BotCommand("alertas", "Suscribirte a alertas por zona (E07)"),
    BotCommand("misalertas", "Ver tus zonas suscritas (E07)"),
    BotCommand("novedades", "Ver reportes recientes en tus zonas (E07)"),
    BotCommand("baja", "Eliminar una suscripción por ID (E07)"),
    BotCommand("delitos", "Consultar catálogo de tipos de delito (E07)"),
    BotCommand("cancelar", "Cancelar operación en curso"),
    BotCommand("ayuda", "Guía rápida y líneas de emergencia"),
]


async def _registrar_menu_comandos(application: Application) -> None:
    """Publica el menú de comandos unificado E06 + E07 en el cliente de Telegram."""
    try:
        await application.bot.set_my_commands(COMANDOS_TELEGRAM)
    except Exception as exc:  # pragma: no cover - red/offline
        logger.warning("No se pudo registrar el menú de comandos en Telegram: %s", exc)


async def _bucle_monitor_alertas(
    application: Application,
    db_manager: DatabaseManager,
    api_client: E01ApiClient,
) -> None:
    """Tarea en segundo plano que sondea E01 y despacha alertas push E07 de reportes validados."""
    intervalo = max(5, int(getattr(config, "ALERTAS_POLL_INTERVAL_SEGUNDOS", 15)))
    arranque_ts = time.time()
    logger.info(
        "Monitor automático de alertas E07 iniciado (intervalo=%ss contra %s, corte_arranque=%.0f).",
        intervalo,
        config.E01_API_URL,
        arranque_ts,
    )
    # Pasada inicial de arranque: sellar todos los reportes ya existentes en el servidor sin enviar históricos
    try:
        await revisar_nuevos_reportes_suscripciones(
            application.bot,
            db_manager,
            api_client,
            solo_sincronizar_baseline=True,
            corte_minimo_ts=arranque_ts,
        )
        logger.info("Baseline inicial E07 sellado al arranque sin envío retroactivo.")
    except asyncio.CancelledError:
        raise
    except Exception as exc:  # pragma: no cover - resiliencia red/arranque
        logger.warning("No se pudo sellar baseline inicial E07 al arranque (corte por timestamp activo): %s", exc)

    while True:
        await asyncio.sleep(intervalo)
        try:
            enviadas = await revisar_nuevos_reportes_suscripciones(
                application.bot,
                db_manager,
                api_client,
                corte_minimo_ts=arranque_ts,
            )
            if enviadas:
                logger.info("Monitor E07 despachó %d alerta(s) automática(s).", enviadas)
        except asyncio.CancelledError:
            logger.info("Monitor automático de alertas E07 detenido limpiamente.")
            raise
        except Exception as exc:  # pragma: no cover - resiliencia red/runtime
            logger.warning("Error en ciclo del monitor automático E07: %s", exc)


def construir_aplicacion(
    token: str,
    db_manager: DatabaseManager,
    api_client: E01ApiClient | None = None,
) -> Application:
    """Construye y registra todos los manejadores unificados (E06 + E07) en la Application."""
    cliente_e01 = api_client or E01ApiClient(
        config.E01_API_URL, config.E01_TIMEOUT_SEGUNDOS
    )

    async def _post_init(application: Application) -> None:
        await _registrar_menu_comandos(application)
        if cliente_e01.habilitado:
            application.bot_data["monitor_alertas_task"] = asyncio.create_task(
                _bucle_monitor_alertas(application, db_manager, cliente_e01)
            )

    async def _post_shutdown(application: Application) -> None:
        tarea = application.bot_data.pop("monitor_alertas_task", None)
        if tarea is not None and not tarea.done():
            tarea.cancel()
            try:
                await tarea
            except asyncio.CancelledError:
                pass

    app = (
        Application.builder()
        .token(token)
        .post_init(_post_init)
        .post_shutdown(_post_shutdown)
        .build()
    )

    # Menú general (/start, /ayuda)
    for handler in obtener_handlers_inicio_ayuda():
        app.add_handler(handler)

    # Flujos de Reporte Ciudadano (Módulo E06)
    app.add_handler(construir_conversation_handler(db_manager, api_client=cliente_e01))
    app.add_handler(obtener_handler_consulta(db_manager, api_client=cliente_e01))

    # Flujos de Consulta y Alertas por Zona (Módulo E07)
    app.add_handler(construir_conversation_handler_alertas(db_manager, api_client=cliente_e01))
    for handler in obtener_handlers_alertas_consulta(db_manager, api_client=cliente_e01):
        app.add_handler(handler)

    return app


def main() -> None:
    """Inicializa la base SQLite unificada, sincroniza pendientes con E01 y arranca Polling."""
    config.validar_configuracion()

    db_manager = DatabaseManager(config.DB_PATH)
    db_manager.inicializar_bd()
    logger.info("Base de datos SQLite unificada (E06+E07) inicializada en: %s", config.DB_PATH)

    api_client = E01ApiClient(config.E01_API_URL, config.E01_TIMEOUT_SEGUNDOS)
    if api_client.habilitado:
        if api_client.verificar_salud():
            enviados = api_client.sincronizar_pendientes(db_manager)
            logger.info(
                "Conectado a API E01 (%s). Reportes pendientes sincronizados: %d",
                config.E01_API_URL,
                enviados,
            )
        else:
            logger.warning(
                "API E01 configurada (%s) pero no responde; operando en modo autónomo SQLite.",
                config.E01_API_URL,
            )

    logger.info("Iniciando Bot Unificado VigíaSLP (Módulos E06 + E07) en modo Polling...")
    app = construir_aplicacion(config.TELEGRAM_BOT_TOKEN, db_manager, api_client=api_client)
    try:
        asyncio.get_event_loop()
    except RuntimeError:
        asyncio.set_event_loop(asyncio.new_event_loop())
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
