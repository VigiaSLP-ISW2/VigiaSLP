"""Máquina de estados conversacional principal (ConversationHandler) para /reportar."""

from datetime import datetime, timezone, timedelta
from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    Update,
)
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

import config
from database.api_adapter import E01ApiClient
from database.db_manager import DatabaseManager
from handlers.alerts_flow import notificar_suscriptores_zona
from services.classifier_service import (
    cargar_catalogo,
    clasificar_incidente,
    obtener_categoria_por_clave,
    obtener_mensaje_protocolo_vfs,
)
from services.geo_service import (
    cargar_colonias,
    obtener_colonia_mas_cercana,
    obtener_colonia_por_id,
    validar_bounding_box_slp,
)
from services.security_service import hash_user, verificar_antispam

# Definición formal de estados UML (Sección 5.1)
(
    ESPERANDO_UBICACION,
    SELECCIONANDO_COLONIA,
    CONFIRMANDO_COLONIA,
    ESPERANDO_DESCRIPCION,
    CONFIRMANDO_CATEGORIA,
    SELECCIONANDO_CAT_MAN,
    ESPERANDO_FECHA_HORA,
    INGRESANDO_FECHA_MAN,
    CONFIRMANDO_RESUMEN,
) = range(1, 10)

COLONIAS_POR_PAGINA = 8
TZ_SLP = timezone(timedelta(hours=-6))


def _teclado_colonias_paginado(pagina: int = 0) -> InlineKeyboardMarkup:
    colonias = cargar_colonias()
    inicio = pagina * COLONIAS_POR_PAGINA
    fin = inicio + COLONIAS_POR_PAGINA
    sublista = colonias[inicio:fin]

    filas = [
        [InlineKeyboardButton(f"{c['nombre']} ({c['zona']})", callback_data=f"col_{c['id']}")]
        for c in sublista
    ]

    nav = []
    if pagina > 0:
        nav.append(InlineKeyboardButton("⬅️ Anterior", callback_data=f"colpage_{pagina - 1}"))
    if fin < len(colonias):
        nav.append(InlineKeyboardButton("Siguiente ➡️", callback_data=f"colpage_{pagina + 1}"))
    if nav:
        filas.append(nav)

    return InlineKeyboardMarkup(filas)


def _teclado_categorias_manual() -> InlineKeyboardMarkup:
    catalogo = cargar_catalogo()
    filas = []
    fila_actual = []
    for clave, info in catalogo.items():
        boton = InlineKeyboardButton(f"{clave}: {info['nombre']}", callback_data=f"cat_{clave}")
        fila_actual.append(boton)
        if len(fila_actual) == 2:
            filas.append(fila_actual)
            fila_actual = []
    if fila_actual:
        filas.append(fila_actual)
    return InlineKeyboardMarkup(filas)


def _formatear_resumen(datos: dict) -> str:
    return (
        "📝 *Resumen del Reporte Ciudadano*\n\n"
        f"• *Colonia:* {datos['colonia']} (`{datos['precision_ubicacion']}`)\n"
        f"• *Coordenadas:* {datos['latitud']:.4f}, {datos['longitud']:.4f}\n"
        f"• *Categoría:* {datos['categoria_nombre']} (`{datos['categoria_clave']}`)\n"
        f"• *Fecha/Hora incidente:* {datos['fecha_incidente']}\n"
        f"• *Descripción:* {datos['descripcion']}\n\n"
        "¿Confirmas el envío de este reporte?"
    )


def construir_conversation_handler(
    db_manager: DatabaseManager,
    api_client: E01ApiClient | None = None,
) -> ConversationHandler:
    """Construye y retorna el ConversationHandler completo del flujo /reportar."""
    cliente_e01 = api_client or E01ApiClient(
        config.E01_API_URL, config.E01_TIMEOUT_SEGUNDOS
    )

    async def iniciar_reporte(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        if not update.message:
            return ConversationHandler.END

        context.user_data.clear()
        teclado_ubicacion = ReplyKeyboardMarkup(
            [[KeyboardButton("📍 Compartir mi ubicación GPS", request_location=True)]],
            resize_keyboard=True,
            one_time_keyboard=True,
        )
        teclado_inline = InlineKeyboardMarkup(
            [[InlineKeyboardButton("🏘️ Elegir colonia manualmente", callback_data="ubic_manual")]]
        )

        await update.message.reply_text(
            "📍 *Paso 1 de 4 — Ubicación del incidente*\n\n"
            "Comparte tu ubicación GPS con el botón inferior o selecciona la colonia "
            "manualmente dentro de San Luis Potosí capital.\n"
            "_(Usa /cancelar en cualquier momento para salir)_",
            reply_markup=teclado_ubicacion,
            parse_mode="Markdown",
        )
        await update.message.reply_text(
            "Si prefieres no compartir GPS, elige desde el catálogo:",
            reply_markup=teclado_inline,
        )
        return ESPERANDO_UBICACION

    async def recibir_gps(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        if not update.message or not update.message.location:
            return ESPERANDO_UBICACION

        lat = update.message.location.latitude
        lon = update.message.location.longitude

        if not validar_bounding_box_slp(lat, lon):
            context.user_data.clear()
            await update.message.reply_text(
                "🚫 *Ubicación fuera de cobertura*\n\n"
                "VigíaSLP cubre únicamente la zona metropolitana de la capital de "
                "San Luis Potosí. El reporte ha sido cerrado.",
                reply_markup=ReplyKeyboardRemove(),
                parse_mode="Markdown",
            )
            return ConversationHandler.END

        colonia_cercana, dist_km = obtener_colonia_mas_cercana(lat, lon)
        context.user_data.update(
            {
                "latitud": lat,
                "longitud": lon,
                "colonia": colonia_cercana["nombre"],
                "precision_ubicacion": "gps_exacta",
            }
        )

        teclado = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("✅ Sí, confirmar colonia", callback_data="col_confirmar"),
                    InlineKeyboardButton("🔄 Cambiar colonia", callback_data="col_cambiar"),
                ]
            ]
        )
        await update.message.reply_text(
            f"📌 Colonia detectada: *{colonia_cercana['nombre']}* (a ~{dist_km} km del centroide).\n"
            "¿Es correcta esta colonia?",
            reply_markup=ReplyKeyboardRemove(),
            parse_mode="Markdown",
        )
        await update.message.reply_text("Confirma la ubicación:", reply_markup=teclado)
        return CONFIRMANDO_COLONIA

    async def abrir_seleccion_manual_colonia(
        update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        query = update.callback_query
        if not query:
            return ESPERANDO_UBICACION
        await query.answer()
        await query.edit_message_text(
            "🏘️ Selecciona la colonia de San Luis Potosí donde ocurrió el incidente:",
            reply_markup=_teclado_colonias_paginado(0),
        )
        return SELECCIONANDO_COLONIA

    async def paginar_colonias(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        query = update.callback_query
        if not query or not query.data:
            return SELECCIONANDO_COLONIA
        await query.answer()
        pagina = int(query.data.split("_")[1])
        await query.edit_message_reply_markup(reply_markup=_teclado_colonias_paginado(pagina))
        return SELECCIONANDO_COLONIA

    async def seleccionar_colonia_manual(
        update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        query = update.callback_query
        if not query or not query.data:
            return SELECCIONANDO_COLONIA
        await query.answer()

        col_id = query.data.replace("col_", "", 1)
        colonia = obtener_colonia_por_id(col_id)
        if not colonia:
            await query.edit_message_text("⚠️ Colonia no encontrada. Intenta de nuevo.")
            return SELECCIONANDO_COLONIA

        context.user_data.update(
            {
                "latitud": float(colonia["lat"]),
                "longitud": float(colonia["lon"]),
                "colonia": colonia["nombre"],
                "precision_ubicacion": "aproximada_colonia",
            }
        )

        teclado = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("✅ Sí, confirmar colonia", callback_data="col_confirmar"),
                    InlineKeyboardButton("🔄 Cambiar colonia", callback_data="col_cambiar"),
                ]
            ]
        )
        await query.edit_message_text(
            f"📌 Colonia seleccionada: *{colonia['nombre']}* (Zona {colonia['zona']}).\n"
            "¿Confirmas esta ubicación?",
            reply_markup=teclado,
            parse_mode="Markdown",
        )
        return CONFIRMANDO_COLONIA

    async def gestionar_confirmacion_colonia(
        update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        query = update.callback_query
        if not query or not query.data:
            return CONFIRMANDO_COLONIA
        await query.answer()

        if query.data == "col_cambiar":
            await query.edit_message_text(
                "🏘️ Elige nuevamente la colonia del incidente:",
                reply_markup=_teclado_colonias_paginado(0),
            )
            return SELECCIONANDO_COLONIA

        await query.edit_message_text(
            "✍️ *Paso 2 de 4 — Descripción del incidente*\n\n"
            "Describe qué sucedió (mínimo 10 caracteres, sin incluir datos personales):",
            parse_mode="Markdown",
        )
        return ESPERANDO_DESCRIPCION

    async def recibir_descripcion(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        if not update.message or not update.message.text:
            return ESPERANDO_DESCRIPCION

        texto = update.message.text.strip()
        if len(texto) < config.MIN_DESCRIPCION_LENGTH:
            await update.message.reply_text(
                f"⚠️ La descripción es muy breve. Escribe al menos {config.MIN_DESCRIPCION_LENGTH} caracteres."
            )
            return ESPERANDO_DESCRIPCION

        resultado = clasificar_incidente(texto)
        context.user_data["descripcion"] = texto
        context.user_data["categoria_clave"] = resultado["clave"]
        context.user_data["categoria_nombre"] = resultado["nombre"]
        context.user_data["publicable_mapa"] = resultado["publicable_mapa"]

        teclado = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("✅ Confirmar delito", callback_data="cat_confirmar"),
                    InlineKeyboardButton("🔄 Cambiar categoría", callback_data="cat_cambiar"),
                ]
            ]
        )
        await update.message.reply_text(
            f"🏷️ Categoría sugerida: *{resultado['nombre']}* (`{resultado['clave']}`)\n"
            "¿Es correcta esta clasificación?",
            reply_markup=teclado,
            parse_mode="Markdown",
        )
        return CONFIRMANDO_CATEGORIA

    async def gestionar_confirmacion_categoria(
        update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        query = update.callback_query
        if not query or not query.data:
            return CONFIRMANDO_CATEGORIA
        await query.answer()

        if query.data == "cat_cambiar":
            await query.edit_message_text(
                "📂 Selecciona la categoría oficial correspondiente:",
                reply_markup=_teclado_categorias_manual(),
            )
            return SELECCIONANDO_CAT_MAN

        if context.user_data.get("categoria_clave") == "VFS":
            context.user_data["publicable_mapa"] = False
            if query.message:
                await query.message.reply_text(
                    obtener_mensaje_protocolo_vfs(), parse_mode="Markdown"
                )

        teclado_fecha = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("🕒 Ahora", callback_data="fecha_ahora"),
                    InlineKeyboardButton("📅 Hoy (hace 1 h)", callback_data="fecha_hoy"),
                ],
                [
                    InlineKeyboardButton("📆 Ayer", callback_data="fecha_ayer"),
                    InlineKeyboardButton("⌨️ Otra fecha/hora", callback_data="fecha_manual"),
                ],
            ]
        )
        await query.edit_message_text(
            "🗓️ *Paso 3 de 4 — Fecha y hora del incidente*\n\n"
            "Selecciona cuándo ocurrió el hecho:",
            reply_markup=teclado_fecha,
            parse_mode="Markdown",
        )
        return ESPERANDO_FECHA_HORA

    async def seleccionar_categoria_manual(
        update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        query = update.callback_query
        if not query or not query.data:
            return SELECCIONANDO_CAT_MAN
        await query.answer()

        clave = query.data.replace("cat_", "", 1)
        info = obtener_categoria_por_clave(clave)
        if not info:
            await query.edit_message_text("⚠️ Categoría no válida.")
            return SELECCIONANDO_CAT_MAN

        context.user_data["categoria_clave"] = info["clave"]
        context.user_data["categoria_nombre"] = info["nombre"]
        context.user_data["publicable_mapa"] = info["publicable_mapa"]

        teclado = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("✅ Confirmar delito", callback_data="cat_confirmar"),
                    InlineKeyboardButton("🔄 Cambiar categoría", callback_data="cat_cambiar"),
                ]
            ]
        )
        await query.edit_message_text(
            f"🏷️ Categoría elegida: *{info['nombre']}* (`{info['clave']}`)\n"
            "¿Confirmas esta categoría?",
            reply_markup=teclado,
            parse_mode="Markdown",
        )
        return CONFIRMANDO_CATEGORIA

    async def seleccionar_fecha_rapida(
        update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        query = update.callback_query
        if not query or not query.data:
            return ESPERANDO_FECHA_HORA
        await query.answer()

        if query.data == "fecha_manual":
            await query.edit_message_text(
                "⌨️ Escribe la fecha y hora exacta en formato `DD/MM/AAAA HH:MM`\n"
                "Ejemplo: `01/12/2026 14:30`",
                parse_mode="Markdown",
            )
            return INGRESANDO_FECHA_MAN

        ahora = datetime.now(TZ_SLP)
        if query.data == "fecha_hoy":
            fecha_obj = ahora - timedelta(hours=1)
        elif query.data == "fecha_ayer":
            fecha_obj = ahora - timedelta(days=1)
        else:
            fecha_obj = ahora

        context.user_data["fecha_incidente"] = fecha_obj.isoformat(timespec="seconds")

        teclado_final = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("🚀 Enviar reporte", callback_data="rep_enviar"),
                    InlineKeyboardButton("❌ Cancelar", callback_data="rep_cancelar"),
                ]
            ]
        )
        await query.edit_message_text(
            _formatear_resumen(context.user_data),
            reply_markup=teclado_final,
            parse_mode="Markdown",
        )
        return CONFIRMANDO_RESUMEN

    async def recibir_fecha_manual(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        if not update.message or not update.message.text:
            return INGRESANDO_FECHA_MAN

        entrada = update.message.text.strip()
        try:
            fecha_naive = datetime.strptime(entrada, "%d/%m/%Y %H:%M")
            fecha_obj = fecha_naive.replace(tzinfo=TZ_SLP)
        except ValueError:
            await update.message.reply_text(
                "⚠️ Formato inválido. Usa exactamente `DD/MM/AAAA HH:MM` (ejemplo: `01/12/2026 14:30`).",
                parse_mode="Markdown",
            )
            return INGRESANDO_FECHA_MAN

        if fecha_obj > datetime.now(TZ_SLP):
            await update.message.reply_text(
                "⚠️ La fecha del incidente no puede ser futura. Ingresa una fecha y hora válida."
            )
            return INGRESANDO_FECHA_MAN

        context.user_data["fecha_incidente"] = fecha_obj.isoformat(timespec="seconds")

        teclado_final = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("🚀 Enviar reporte", callback_data="rep_enviar"),
                    InlineKeyboardButton("❌ Cancelar", callback_data="rep_cancelar"),
                ]
            ]
        )
        await update.message.reply_text(
            _formatear_resumen(context.user_data),
            reply_markup=teclado_final,
            parse_mode="Markdown",
        )
        return CONFIRMANDO_RESUMEN

    async def confirmar_envio_reporte(
        update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        query = update.callback_query
        if not query or not query.data:
            return CONFIRMANDO_RESUMEN
        await query.answer()

        if query.data == "rep_cancelar":
            context.user_data.clear()
            await query.edit_message_text("🛑 Reporte cancelado. Ningún dato fue guardado.")
            return ConversationHandler.END

        # Evitar doble inserción ante doble clic rápido sobre el botón de envío en Telegram
        if context.user_data.get("_enviando_reporte") or "descripcion" not in context.user_data:
            return ConversationHandler.END
        context.user_data["_enviando_reporte"] = True

        user_id = update.effective_user.id if update.effective_user else 0
        user_hash = hash_user(user_id)
        descripcion = context.user_data["descripcion"]

        if not verificar_antispam(db_manager, user_hash, descripcion):
            context.user_data.clear()
            await query.edit_message_text(
                "⏳ Ya enviaste un reporte idéntico hace menos de 60 segundos. "
                "Por favor espera un momento antes de reintentar."
            )
            return ConversationHandler.END

        payload_bd = {
            "user_hash": user_hash,
            "categoria_clave": context.user_data["categoria_clave"],
            "categoria_nombre": context.user_data["categoria_nombre"],
            "descripcion": descripcion,
            "latitud": context.user_data["latitud"],
            "longitud": context.user_data["longitud"],
            "colonia": context.user_data["colonia"],
            "precision_ubicacion": context.user_data["precision_ubicacion"],
            "fecha_incidente": context.user_data["fecha_incidente"],
            "publicable_mapa": context.user_data.get("publicable_mapa", True),
        }

        registro = db_manager.insertar_reporte(payload_bd)
        context.user_data.clear()

        linea_e01 = ""
        sincronizado_en_e01 = False
        if cliente_e01.habilitado:
            res_e01 = cliente_e01.enviar_reporte(registro)
            if res_e01.get("conectado"):
                if res_e01.get("registrado") and res_e01.get("folio"):
                    sincronizado_en_e01 = True
                    actualizado = db_manager.marcar_sincronizado(
                        registro["folio"], folio_e01=res_e01["folio"]
                    )
                    if actualizado:
                        registro = actualizado
                    linea_e01 = f"• *Folio API Central (E01):* `{res_e01['folio']}`\n"
                else:
                    actualizado = db_manager.marcar_sincronizado(
                        registro["folio"], estado="orientado_vfs"
                    )
                    if actualizado:
                        registro = actualizado
                    linea_e01 = f"• *API Central (E01):* {res_e01.get('mensaje', 'Orientación VFS')}\n"
            elif res_e01.get("rate_limited"):
                linea_e01 = (
                    "• *API Central (E01):* Límite temporal de envíos alcanzado; "
                    "tu reporte quedó guardado localmente para sincronización automática.\n"
                )

        await query.edit_message_text(
            "✅ *¡Reporte registrado exitosamente!*\n\n"
            f"• *Folio único:* `{registro['folio']}`\n"
            f"{linea_e01}"
            f"• *Estado:* {registro['estado']}\n\n"
            f"Puedes consultar su seguimiento en cualquier momento con:\n"
            f"`/mireporte {registro['folio']}`",
            parse_mode="Markdown",
        )

        raw_chat_id = (
            getattr(query.message, "chat_id", None)
            if query.message is not None
            else None
        )
        if not isinstance(raw_chat_id, (int, str)):
            eff_chat = getattr(update, "effective_chat", None)
            raw_chat_id = getattr(eff_chat, "id", None) if eff_chat is not None else None
        chat_id_reportante = (
            str(raw_chat_id) if isinstance(raw_chat_id, (int, str)) else None
        )
        # En modo autónomo sin E01, despachar alerta local directa; con E01 activo,
        # el monitor automático E07 notificará en cuanto moderación E08 valide el reporte.
        bot = getattr(context, "bot", None)
        if bot is not None and not sincronizado_en_e01:
            await notificar_suscriptores_zona(
                bot,
                db_manager,
                registro,
                chat_id_reportante=chat_id_reportante,
            )

        return ConversationHandler.END

    async def cancelar_reporte(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        context.user_data.clear()
        if update.message:
            await update.message.reply_text(
                "🛑 Reporte cancelado. Ningún dato fue guardado.",
                reply_markup=ReplyKeyboardRemove(),
            )
        return ConversationHandler.END

    async def interrumpir_para_alertas(
        update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        context.user_data.clear()
        if update.message:
            await update.message.reply_text(
                "🛑 Reporte en curso cancelado. Envía /alertas nuevamente para configurar tu zona.",
                reply_markup=ReplyKeyboardRemove(),
            )
        return ConversationHandler.END

    async def timeout_reporte(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        context.user_data.clear()
        if update and update.effective_message:
            await update.effective_message.reply_text(
                "⏱️ Sesión expirada por inactividad (10 minutos). Usa /reportar para iniciar nuevamente.",
                reply_markup=ReplyKeyboardRemove(),
            )
        return ConversationHandler.END

    return ConversationHandler(
        entry_points=[CommandHandler("reportar", iniciar_reporte)],
        states={
            ESPERANDO_UBICACION: [
                MessageHandler(filters.LOCATION, recibir_gps),
                CallbackQueryHandler(abrir_seleccion_manual_colonia, pattern="^ubic_manual$"),
            ],
            SELECCIONANDO_COLONIA: [
                CallbackQueryHandler(paginar_colonias, pattern=r"^colpage_\d+$"),
                CallbackQueryHandler(seleccionar_colonia_manual, pattern=r"^col_col_\d+$"),
            ],
            CONFIRMANDO_COLONIA: [
                CallbackQueryHandler(
                    gestionar_confirmacion_colonia, pattern=r"^col_(confirmar|cambiar)$"
                ),
            ],
            ESPERANDO_DESCRIPCION: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, recibir_descripcion),
            ],
            CONFIRMANDO_CATEGORIA: [
                CallbackQueryHandler(
                    gestionar_confirmacion_categoria, pattern=r"^cat_(confirmar|cambiar)$"
                ),
            ],
            SELECCIONANDO_CAT_MAN: [
                CallbackQueryHandler(seleccionar_categoria_manual, pattern=r"^cat_[A-Z]{3}$"),
            ],
            ESPERANDO_FECHA_HORA: [
                CallbackQueryHandler(
                    seleccionar_fecha_rapida, pattern=r"^fecha_(ahora|hoy|ayer|manual)$"
                ),
            ],
            INGRESANDO_FECHA_MAN: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, recibir_fecha_manual),
            ],
            CONFIRMANDO_RESUMEN: [
                CallbackQueryHandler(
                    confirmar_envio_reporte, pattern=r"^rep_(enviar|cancelar)$"
                ),
            ],
            ConversationHandler.TIMEOUT: [
                MessageHandler(filters.ALL, timeout_reporte),
                CallbackQueryHandler(timeout_reporte),
            ],
        },
        fallbacks=[
            CommandHandler("cancelar", cancelar_reporte),
            CommandHandler("alertas", interrumpir_para_alertas),
        ],
        conversation_timeout=config.CONVERSATION_TIMEOUT_SECONDS,
        allow_reentry=True,
    )
