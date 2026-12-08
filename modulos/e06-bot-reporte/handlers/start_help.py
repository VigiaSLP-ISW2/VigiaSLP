"""Manejadores de /start y /ayuda del Bot Unificado VigíaSLP (Módulos E06 + E07)."""

from telegram import Update
from telegram.ext import CommandHandler, ContextTypes

import config


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Envía el mensaje de bienvenida unificado (E06 + E07), aviso de privacidad y emergencias."""
    if not update.message:
        return

    origen = (context.args[0].strip().lower() if getattr(context, "args", None) else "")
    prefijo_portal = ""
    if origen == "reportar":
        prefijo_portal = (
            "🌐 _Llegaste desde el Portal Web VigíaSLP._\n"
            "👉 Toca o envía /reportar para comenzar tu reporte ciudadano anónimo.\n\n"
        )
    elif origen == "alertas":
        prefijo_portal = (
            "🌐 _Llegaste desde el Portal Web VigíaSLP._\n"
            "👉 Toca o envía /alertas para suscribirte a notificaciones de tu zona en SLP.\n\n"
        )
    elif origen == "novedades":
        prefijo_portal = (
            "🌐 _Llegaste desde el Portal Web VigíaSLP._\n"
            "👉 Envía /novedades para ver reportes recientes o /alertas para registrar tu zona.\n\n"
        )

    mensaje = (
        f"{prefijo_portal}"
        "👋 *Bienvenido a VigíaSLP (Bot Ciudadano Unificado E06 + E07)*\n\n"
        "Desde este mismo bot puedes *reportar incidentes* de forma anónima y "
        "*suscribirte a alertas* de zonas en San Luis Potosí capital.\n\n"
        "🔒 *Aviso de Privacidad:*\n"
        "No almacenamos tu nombre, alias ni número telefónico en los reportes. Tu identificador "
        "de Telegram se transforma mediante un hash criptográfico irreversible (SHA-256 con sal).\n\n"
        "🚨 *¿Es una emergencia en curso?*\n"
        "• Llama de inmediato al *911* (Emergencias)\n"
        "• O marca al *089* (Denuncia Anónima)\n\n"
        "📝 *Reportes Ciudadanos (E06):*\n"
        "• /reportar — Iniciar un nuevo reporte ciudadano\n"
        "• /mireporte `<folio>` — Consultar el estado de un folio existente\n"
        "• /cancelar — Cancelar la operación en curso\n\n"
        "🔔 *Consultas y Alertas por Zona (E07):*\n"
        "• /alertas — Suscribirte a una zona con tu ubicación o colonia\n"
        "• /misalertas — Ver tus zonas suscritas\n"
        "• /novedades — Revisar reportes recientes en tus zonas\n"
        "• /baja `<id>` — Eliminar una suscripción (ej. `/baja 1`)\n"
        "• /delitos — Ver el catálogo oficial de tipos de delito\n\n"
        "ℹ️ Usa /ayuda para ver la guía rápida y líneas oficiales de atención.\n\n"
        f"{config.AVISO_LEGAL_INFORMATIVO}"
    )
    await update.message.reply_text(mensaje, parse_mode="Markdown")


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Envía la guía detallada de comandos unificados E06 + E07 y líneas de atención."""
    if not update.message:
        return

    mensaje = (
        "ℹ️ *Guía Rápida de VigíaSLP (Reportes y Alertas)*\n\n"
        "📝 *Para reportar un incidente (E06):*\n"
        "1️⃣ Envía /reportar para comenzar.\n"
        "2️⃣ Comparte tu *ubicación GPS* o selecciona tu *colonia* de SLP capital.\n"
        "3️⃣ Describe brevemente lo ocurrido y confirma la categoría sugerida.\n"
        "4️⃣ Indica cuándo sucedió el incidente y confirma el resumen.\n"
        "5️⃣ Recibirás un *folio único* (`VSLP-TG-0001` / `VS-...`) para dar seguimiento con "
        "`/mireporte <folio>`.\n\n"
        "🔔 *Para consultar y recibir alertas por zona (E07):*\n"
        "1️⃣ Usa /alertas y comparte un pin GPS o elige una colonia.\n"
        "2️⃣ Selecciona tu radio de cobertura (*250 m*, *500 m* o *1000 m*).\n"
        "3️⃣ Recibirás avisos ante nuevos incidentes en tu zona y podrás consultar en cualquier "
        "momento con /novedades, /misalertas, `/baja <id>` o /delitos.\n\n"
        "🆘 *Líneas Oficiales de Atención (SLP):*\n"
        "• *Emergencias:* 911\n"
        "• *Denuncia Anónima:* 089\n"
        "• *Violencia contra las Mujeres:* 800 911 2000 / IMES 444 814 1400\n\n"
        "⏱️ Por seguridad, las sesiones inactivas expiran automáticamente tras 10 minutos.\n\n"
        f"{config.AVISO_LEGAL_INFORMATIVO}"
    )
    await update.message.reply_text(mensaje, parse_mode="Markdown")


def obtener_handlers_inicio_ayuda() -> list[CommandHandler]:
    """Retorna la lista de CommandHandlers para /start y /ayuda."""
    return [
        CommandHandler("start", start_command),
        CommandHandler("ayuda", help_command),
    ]
