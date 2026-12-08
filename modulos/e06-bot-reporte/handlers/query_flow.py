"""Manejador del comando /mireporte para consulta de estado por folio (RF-06.8)."""

from telegram import Update
from telegram.ext import CommandHandler, ContextTypes

import config
from database.api_adapter import E01ApiClient
from database.db_manager import DatabaseManager
from services.security_service import hash_user, validar_formato_folio


def obtener_handler_consulta(
    db_manager: DatabaseManager,
    api_client: E01ApiClient | None = None,
) -> CommandHandler:
    """Construye el CommandHandler de /mireporte inyectando DatabaseManager y E01ApiClient."""
    cliente_e01 = api_client or E01ApiClient(
        config.E01_API_URL, config.E01_TIMEOUT_SEGUNDOS
    )

    async def mireporte_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not update.message:
            return

        if update.effective_user:
            # Se calcula en memoria sin almacenar PII (cumplimiento RF-06.9)
            _ = hash_user(update.effective_user.id)

        if not context.args:
            await update.message.reply_text(
                "🔎 Debes indicar el folio a consultar.\n"
                "Ejemplo: `/mireporte VSLP-TG-0001`",
                parse_mode="Markdown",
            )
            return

        folio = context.args[0].strip().upper()
        if not validar_formato_folio(folio):
            await update.message.reply_text(
                "⚠️ Formato de folio inválido.\n"
                "El formato correcto es `VSLP-TG-XXXX` o `VS-XXXXXXXXXX` "
                "(ejemplo: `/mireporte VSLP-TG-0001`).",
                parse_mode="Markdown",
            )
            return

        registro = db_manager.buscar_por_folio(folio)

        remoto = None
        if cliente_e01.habilitado:
            folio_remoto = (
                (registro.get("folio_e01") or registro["folio"]) if registro else folio
            )
            remoto = cliente_e01.consultar_reporte_por_folio(folio_remoto)

        if registro:
            estado_actual = registro["estado"]
            if remoto and isinstance(remoto.get("estado"), str):
                estado_remoto = remoto["estado"]
                etiqueta = remoto.get("estado_etiqueta")
                if isinstance(etiqueta, str) and etiqueta.strip():
                    db_manager.actualizar_estado_folio(registro["folio"], etiqueta)
                    estado_actual = f"{etiqueta} — {estado_remoto} (API Central E01)"
                else:
                    estado_actual = f"{registro['estado']} / {estado_remoto} (API Central E01)"

            linea_e01 = (
                f"• *Folio E01:* `{registro['folio_e01']}`\n"
                if registro.get("folio_e01")
                else ""
            )
            respuesta = (
                f"📋 *Estado del Reporte {registro['folio']}*\n\n"
                f"{linea_e01}"
                f"• *Categoría:* {registro['categoria_nombre']} (`{registro['categoria_clave']}`)\n"
                f"• *Colonia:* {registro['colonia']}\n"
                f"• *Fecha del incidente:* {registro['fecha_incidente']}\n"
                f"• *Estado actual:* *{estado_actual}*"
            )
            await update.message.reply_text(respuesta, parse_mode="Markdown")
            return

        if remoto:
            estado_remoto = remoto.get("estado", "pendiente")
            etiqueta = remoto.get("estado_etiqueta")
            estado_texto = (
                f"{etiqueta} — {estado_remoto}"
                if isinstance(etiqueta, str) and etiqueta.strip()
                else str(estado_remoto)
            )
            linea_cat = (
                f"• *Categoría:* `{remoto['tipo']}`\n" if remoto.get("tipo") else ""
            )
            linea_fecha = (
                f"• *Fecha del hecho:* {remoto['fecha_hecho']}\n"
                if remoto.get("fecha_hecho")
                else ""
            )
            respuesta = (
                f"📋 *Estado del Reporte {remoto.get('folio', folio)}*\n\n"
                f"{linea_cat}"
                f"{linea_fecha}"
                f"• *Estado actual:* *{estado_texto}* (API Central E01)"
            )
            await update.message.reply_text(respuesta, parse_mode="Markdown")
            return

        await update.message.reply_text(
            f"❌ No se encontró ningún reporte registrado con el folio `{folio}`.",
            parse_mode="Markdown",
        )

    return CommandHandler("mireporte", mireporte_command)
