"""Manejadores del Módulo E07 integrados en el Bot Unificado VigíaSLP (Consultas y Alertas)."""

from __future__ import annotations

import asyncio
import inspect
import logging
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Any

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
from services.classifier_service import cargar_catalogo, obtener_categoria_por_clave
from services.geo_service import (
    cargar_colonias,
    obtener_colonia_mas_cercana,
    obtener_colonia_por_id,
    validar_bounding_box_slp,
)

logger = logging.getLogger(__name__)

# Estados exclusivos del flujo /alertas (sin colisión con los estados 0..8 de report_flow)
(
    ALERTA_ESPERANDO_UBICACION,
    ALERTA_SELECCIONANDO_COLONIA,
    ALERTA_ESPERANDO_RADIO,
    ALERTA_CONFIRMANDO_MOD_RADIO,
) = range(10, 14)

COLONIAS_POR_PAGINA = 6
KEY_TMP_ALERTA = "alerta_tmp"


def _construir_teclado_colonias_alerta(pagina: int = 0) -> InlineKeyboardMarkup:
    """Genera el teclado paginado de colonias de SLP para suscripciones /alertas."""
    colonias = cargar_colonias()
    total_paginas = max(1, (len(colonias) + COLONIAS_POR_PAGINA - 1) // COLONIAS_POR_PAGINA)
    pagina = max(0, min(pagina, total_paginas - 1))

    inicio = pagina * COLONIAS_POR_PAGINA
    fin = inicio + COLONIAS_POR_PAGINA
    bloque = colonias[inicio:fin]

    filas: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(bloque), 2):
        fila = [
            InlineKeyboardButton(
                col["nombre"], callback_data=f"alerta_col_{col['id']}"
            )
            for col in bloque[i : i + 2]
        ]
        filas.append(fila)

    nav: list[InlineKeyboardButton] = []
    if pagina > 0:
        nav.append(
            InlineKeyboardButton("⬅️ Anterior", callback_data=f"alerta_colpage_{pagina - 1}")
        )
    nav.append(
        InlineKeyboardButton(
            f"Página {pagina + 1}/{total_paginas}", callback_data=f"alerta_colpage_{pagina}"
        )
    )
    if pagina < total_paginas - 1:
        nav.append(
            InlineKeyboardButton("Siguiente ➡️", callback_data=f"alerta_colpage_{pagina + 1}")
        )
    filas.append(nav)
    return InlineKeyboardMarkup(filas)


def _teclado_radios(
    radio_actual: int | None = None,
    prefijo: str = "alerta_radio_",
    incluir_volver: bool = False,
) -> InlineKeyboardMarkup:
    """Genera los botones de perímetro/radio permitidos (250, 500, 1000 m)."""
    fila_radios = [
        InlineKeyboardButton(
            f"{r} m ✓" if radio_actual == r else f"{r} m",
            callback_data=f"{prefijo}{r}",
        )
        for r in config.RADIOS_ALERTA_PERMITIDOS
    ]
    filas = [fila_radios]
    if incluir_volver:
        filas.append(
            [InlineKeyboardButton("⬅️ Volver a mis colonias", callback_data="misalertas_volver")]
        )
    return InlineKeyboardMarkup(filas)


def _teclado_confirmar_modificar_perimetro(radio_actual: int) -> InlineKeyboardMarkup:
    """Teclado de confirmación cuando el usuario ya está suscrito a la colonia seleccionada."""
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "✏️ Sí, modificar perímetro",
                    callback_data="alerta_mod_si",
                )
            ],
            [
                InlineKeyboardButton(
                    f"❌ No, conservar ({radio_actual} m)",
                    callback_data="alerta_mod_no",
                )
            ],
        ]
    )


def _formatear_mis_alertas(subs: list[dict[str, Any]]) -> tuple[str, InlineKeyboardMarkup]:
    """Genera el texto y los botones interactivos de /misalertas para editar perímetros."""
    lineas = ["🔔 *Tus colonias suscritas activas:*\n"]
    botones: list[list[InlineKeyboardButton]] = []
    for s in subs:
        lineas.append(
            f"• *ID #{s['id']}* — {s['colonia']} | "
            f"Zona aprox: `{round(s['lat'], 3)}, {round(s['lon'], 3)}` | "
            f"Perímetro: *{s['radio_m']} m*"
        )
        botones.append(
            [
                InlineKeyboardButton(
                    f"✏️ Modificar perímetro: #{s['id']} — {s['colonia']} ({s['radio_m']} m)",
                    callback_data=f"misalertas_edit_{s['id']}",
                )
            ]
        )
    lineas.append(
        "\nPulsa un botón para *modificar el perímetro* de cualquier colonia activa, "
        "usa /novedades para revisar reportes recientes o `/baja <ID>` para eliminar una suscripción."
    )
    return "\n".join(lineas), InlineKeyboardMarkup(botones)


def _formatear_nombre_colonia(nombre_raw: str) -> str:
    """Convierte nombres de colonias E05 en MAYÚSCULAS a formato legible en español."""
    texto = " ".join(str(nombre_raw or "").strip().split())
    if not texto or not texto.isupper():
        return texto
    minusculas = {"de", "del", "la", "las", "los", "y", "el", "en", "a"}
    palabras = texto.lower().split(" ")
    return " ".join(
        p if (i > 0 and p in minusculas) else p.capitalize()
        for i, p in enumerate(palabras)
    )


def _resolver_colonia_e05(
    api_client: E01ApiClient | None,
    lat: float,
    lon: float,
) -> tuple[int | None, str | None]:
    """Resuelve el polígono oficial de colonia E05 vía GET /api/v1/geo/inversa."""
    if api_client is None or not api_client.habilitado:
        return None, None
    geo = api_client.geocodificacion_inversa(lat, lon)
    if not isinstance(geo, dict):
        return None, None
    col = geo.get("colonia")
    if not isinstance(col, dict) or col.get("id") is None:
        return None, None
    try:
        col_id = int(col["id"])
    except (TypeError, ValueError):
        return None, None
    nombre_raw = str(col.get("nombre") or "").strip()
    nombre = _formatear_nombre_colonia(nombre_raw) if nombre_raw else None
    return col_id, nombre


def _consultar_reportes_suscripcion(
    api_client: E01ApiClient,
    sub: dict[str, Any],
    por_pagina: int = 100,
) -> tuple[list[dict[str, Any]] | None, int]:
    """Combina reportes validados del radio suscrito y del polígono real de colonia E05 sin duplicados."""
    remoto_radio = api_client.consultar_reportes_radio(
        lat=float(sub["lat"]),
        lon=float(sub["lon"]),
        metros=int(sub["radio_m"]),
        por_pagina=por_pagina,
    )
    col_id_e05 = sub.get("colonia_id_e05")
    remoto_colonia = (
        api_client.consultar_reportes_colonia(int(col_id_e05), por_pagina=por_pagina)
        if col_id_e05 is not None
        else None
    )

    if remoto_radio is None and remoto_colonia is None:
        return None, 0

    unicos: list[dict[str, Any]] = []
    vistos: set[str] = set()
    for fuente in (remoto_radio, remoto_colonia):
        if fuente is None:
            continue
        for rep in fuente.get("datos", []):
            folio = str(rep.get("folio", "")).strip().upper()
            if not folio or folio in vistos:
                continue
            vistos.add(folio)
            unicos.append(rep)

    if remoto_colonia is None and remoto_radio is not None:
        return unicos, int(remoto_radio.get("total", len(unicos)))
    if remoto_radio is None and remoto_colonia is not None:
        return unicos, int(remoto_colonia.get("total", len(unicos)))

    total_radio = int((remoto_radio or {}).get("total", 0))
    total_col = int((remoto_colonia or {}).get("total", 0))
    len_radio = len((remoto_radio or {}).get("datos", []))
    len_col = len((remoto_colonia or {}).get("datos", []))
    if total_radio <= len_radio and total_col <= len_col:
        return unicos, len(unicos)
    return unicos, max(len(unicos), total_radio, total_col)


TZ_SLP = timezone(timedelta(hours=-6))


def _parsear_timestamp_utc(valor: Any) -> float | None:
    """Convierte un timestamp numérico (epoch UTC) o fecha ISO/SQL a segundos epoch UTC."""
    if valor is None or isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        v = float(valor)
        return v if v > 0 else None
    texto = str(valor).strip()
    if not texto:
        return None
    if re.fullmatch(r"\d+(?:\.\d+)?", texto):
        v = float(texto)
        return v if v > 0 else None
    iso = texto.replace("Z", "+00:00").replace("z", "+00:00")
    try:
        dt = datetime.fromisoformat(iso)
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                dt = datetime.strptime(texto[:19], fmt)
                break
            except ValueError:
                dt = None
        if dt is None:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TZ_SLP)
    return dt.timestamp()


def _obtener_timestamp_reporte(rep: dict[str, Any]) -> float | None:
    """Obtiene la marca de tiempo efectiva del reporte (publicación/registro > fecha_hecho)."""
    for campo in ("publicado_ts", "publicado_en", "creado_en", "fecha_registro", "fecha_hecho", "fecha_incidente"):
        ts = _parsear_timestamp_utc(rep.get(campo))
        if ts is not None:
            return ts
    return None


def _es_reporte_semilla(rep: dict[str, Any]) -> bool:
    """Identifica filas históricas semilla de seed.sql (VS-0000000001..0500) que nunca deben disparar alertas push."""
    if rep.get("es_semilla") is True:
        return True
    folio = str(rep.get("folio", "")).strip().upper()
    if re.fullmatch(r"VS-0{6,}\d+", folio):
        return True
    desc = str(rep.get("descripcion", "")).strip()
    if desc and re.match(r"^(dato sint[eé]tico|reporte sint[eé]tico)", desc, flags=re.IGNORECASE):
        return True
    return False


def _es_posterior_a_registro_suscripcion(
    rep: dict[str, Any],
    sub: dict[str, Any],
    *,
    permitir_igual: bool = False,
    corte_minimo_ts: float | None = None,
) -> bool:
    """Devuelve True solo si la marca de tiempo del reporte es superior a la de registro y al corte de arranque."""
    sub_ts = _parsear_timestamp_utc(sub.get("creada_en"))
    umbral: float | None = sub_ts
    if corte_minimo_ts is not None:
        umbral = max(umbral, float(corte_minimo_ts)) if umbral is not None else float(corte_minimo_ts)
    if umbral is None:
        return True
    rep_ts = _obtener_timestamp_reporte(rep)
    if rep_ts is None:
        return False
    return rep_ts >= umbral if permitir_igual else rep_ts > umbral


def _escapar_markdown_telegram(texto: str) -> str:
    """Escapa caracteres especiales de Markdown clásico en texto libre para evitar fallos HTTP 400."""
    limpio = str(texto or "")
    for ch in ("\\", "_", "*", "`", "["):
        limpio = limpio.replace(ch, f"\\{ch}")
    return limpio


def _normalizar_comparacion(texto: str) -> str:
    sin_acentos = "".join(
        c for c in unicodedata.normalize("NFKD", texto.lower()) if not unicodedata.combining(c)
    )
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", "", sin_acentos)).strip()


def _redactar_resumen_incidente(
    categoria_nombre: str,
    descripcion: str | None = None,
    resumen_api: str | None = None,
) -> str:
    """Genera un breve resumen automático seguro (sin PII) combinando categoría y descripción."""
    if isinstance(resumen_api, str) and resumen_api.strip():
        return " ".join(resumen_api.strip().split())

    cat = (categoria_nombre or "Incidente ciudadano").strip()
    txt = str(descripcion or "").strip()
    if not txt or re.match(r"^(dato sint[eé]tico|reporte sint[eé]tico)", txt, flags=re.IGNORECASE):
        return f"Incidente reportado de {cat} en la zona."

    txt = re.sub(r"https?://\S+", "[enlace]", txt, flags=re.IGNORECASE)
    txt = re.sub(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", "[correo]", txt, flags=re.IGNORECASE)
    txt = re.sub(r"\b(?:\+?\d[\d\s\-()]{7,}\d)\b", "[teléfono]", txt)
    txt = re.sub(
        r"\b(?=[A-Z0-9\-]{5,10}\b)(?=.*\d)(?=.*[A-Z])[A-Z]{2,3}[-\s]?\d{2,4}[-\s]?[A-Z0-9]{0,2}\b",
        "[placas]",
        txt,
    )
    txt = re.sub(r"\s+", " ", txt).strip(" .;-:")

    norm_desc = _normalizar_comparacion(txt)
    norm_cat = _normalizar_comparacion(cat)
    if not norm_desc or norm_desc == norm_cat or (norm_cat and norm_desc in norm_cat and len(norm_desc) < 28):
        return f"Incidente reportado de {cat} en la zona."

    m_oracion = re.match(r"^(.{25,150}?)[.!?](?:\s|$)", txt)
    if m_oracion:
        extracto = m_oracion.group(1).strip()
    elif len(txt) > 150:
        corte = txt[:149]
        esp = corte.rfind(" ")
        extracto = (corte[:esp] if esp > 40 else corte).rstrip(" ,;:-") + "…"
    else:
        extracto = txt

    if len(extracto) >= 2 and extracto[1].islower():
        extracto = extracto[0].lower() + extracto[1:]
    if not extracto.endswith((".", "…")):
        extracto += "."
    return f"{cat}: {extracto}"


def _extraer_chat_id(update: Update) -> str:
    """Obtiene el chat_id en texto desde effective_chat o callback_query.message."""
    if getattr(update, "effective_chat", None) and getattr(update.effective_chat, "id", None) is not None:
        return str(update.effective_chat.id)
    query = getattr(update, "callback_query", None)
    if query and getattr(query, "message", None) and getattr(query.message, "chat_id", None) is not None:
        return str(query.message.chat_id)
    if getattr(update, "effective_user", None) and getattr(update.effective_user, "id", None) is not None:
        return str(update.effective_user.id)
    return ""


async def notificar_suscriptores_zona(
    bot: Any,
    db_manager: DatabaseManager,
    registro: dict[str, Any],
    chat_id_reportante: str | None = None,
) -> int:
    """Despacha alertas anónimas en tiempo real (E06 -> E07) a chats suscritos en la zona."""
    if not registro.get("publicable_mapa"):
        return 0
    if str(registro.get("categoria_clave", "")).upper() == "VFS":
        return 0
    if bot is None or not callable(getattr(bot, "send_message", None)):
        return 0

    lat = float(registro["latitud"])
    lon = float(registro["longitud"])
    coincidencias = db_manager.obtener_suscripciones_cercanas(
        lat, lon, excluir_chat_id=chat_id_reportante
    )
    if not coincidencias:
        return 0

    # Evitar notificaciones duplicadas si un chat tiene varias zonas superpuestas
    mejor_por_chat: dict[str, dict[str, Any]] = {}
    for sub in coincidencias:
        cid = str(sub["chat_id"])
        actual = mejor_por_chat.get(cid)
        if actual is None or sub["distancia_m"] < actual["distancia_m"]:
            mejor_por_chat[cid] = sub

    folio_mostrar = registro.get("folio_e01") or registro["folio"]
    fecha_mostrar = str(registro.get("fecha_incidente", ""))[:16].replace("T", " ")
    resumen_txt = _escapar_markdown_telegram(
        _redactar_resumen_incidente(
            str(registro.get("categoria_nombre", "")),
            descripcion=registro.get("descripcion"),
            resumen_api=registro.get("resumen"),
        )
    )
    enviadas = 0

    for cid, sub in mejor_por_chat.items():
        if not _es_posterior_a_registro_suscripcion(registro, sub, permitir_igual=True):
            continue
        mensaje = (
            "🔔 *Alerta de Nuevo Incidente en tu Zona Suscrita*\n\n"
            f"• *Suscripción:* #{sub['id']} — {sub['colonia']} (radio {sub['radio_m']} m)\n"
            f"• *Categoría:* {registro['categoria_nombre']} (`{registro['categoria_clave']}`)\n"
            f"• *Resumen:* {resumen_txt}\n"
            f"• *Colonia aproximada:* {registro['colonia']}\n"
            f"• *Ubicación aproximada:* `{round(lat, 3)}, {round(lon, 3)}`\n"
            f"• *Fecha del hecho:* {fecha_mostrar}\n"
            f"• *Folio:* `{folio_mostrar}`\n\n"
            f"{config.AVISO_LEGAL_INFORMATIVO}"
        )
        try:
            chat_destino: int | str = int(cid) if cid.lstrip("-").isdigit() else cid
            res = bot.send_message(
                chat_id=chat_destino,
                text=mensaje,
                parse_mode="Markdown",
            )
            if inspect.isawaitable(res):
                await res
            db_manager.registrar_alerta_enviada(int(sub["id"]), str(folio_mostrar))
            enviadas += 1
        except Exception as exc:  # pragma: no cover - red/bloqueo Telegram
            logger.warning("No se pudo enviar alerta de zona al chat %s: %s", cid, exc)

    return enviadas


async def revisar_nuevos_reportes_suscripciones(
    bot: Any,
    db_manager: DatabaseManager,
    api_client: E01ApiClient | None,
    *,
    solo_sincronizar_baseline: bool = False,
    corte_minimo_ts: float | None = None,
) -> int:
    """Consulta periódicamente E01 (radio + polígono real de colonia E05) y envía alertas push de nuevos validados."""
    if not solo_sincronizar_baseline and (bot is None or not callable(getattr(bot, "send_message", None))):
        return 0
    if api_client is None or not api_client.habilitado:
        return 0

    suscripciones = db_manager.listar_todas_suscripciones()
    if not suscripciones:
        return 0

    enviadas = 0
    notificados_ciclo: set[tuple[str, str]] = set()

    for sub in suscripciones:
        sub_id = int(sub["id"])
        cid = str(sub["chat_id"])

        backfill_colonia_pendiente = False
        if sub.get("colonia_id_e05") is None:
            col_id_e05, _ = await asyncio.to_thread(
                _resolver_colonia_e05,
                api_client,
                float(sub["lat"]),
                float(sub["lon"]),
            )
            if col_id_e05 is not None:
                sub["colonia_id_e05"] = col_id_e05
                db_manager.actualizar_colonia_e05_suscripcion(sub_id, col_id_e05)
                if int(sub.get("baseline_inicializado", 0)):
                    backfill_colonia_pendiente = True

        datos_remotos, _ = await asyncio.to_thread(
            _consultar_reportes_suscripcion,
            api_client,
            sub,
            100,
        )
        if datos_remotos is None:
            continue

        reportes_validos: list[dict[str, Any]] = []
        folios_actuales: list[str] = []
        for rep in datos_remotos:
            clave = str(rep.get("tipo", "")).strip().upper()
            folio = str(rep.get("folio", "")).strip().upper()
            estado = str(rep.get("estado", "validado")).strip().lower()
            if not folio or clave == "VFS":
                continue
            if estado and estado not in {"validado", "publicado"}:
                continue
            folios_actuales.append(folio)
            reportes_validos.append(rep)

        # Al arranque del servidor o primera pasada sin baseline / al vincular polígono E05:
        # sellar todos los folios ya existentes sin enviar spam retroactivo.
        if solo_sincronizar_baseline or not int(sub.get("baseline_inicializado", 0)) or backfill_colonia_pendiente:
            db_manager.marcar_baseline_suscripcion(sub_id, folios_actuales)
            continue

        ya_enviados = db_manager.obtener_folios_notificados(sub_id)
        nuevos: list[dict[str, Any]] = []
        historicos_para_sellar: list[str] = []
        for rep in reportes_validos:
            folio_rep = str(rep.get("folio", "")).strip().upper()
            if folio_rep in ya_enviados:
                continue
            # Triple candado: excluir filas semilla y exigir timestamp estrictamente superior al registro y al arranque
            if _es_reporte_semilla(rep) or not _es_posterior_a_registro_suscripcion(
                rep, sub, corte_minimo_ts=corte_minimo_ts
            ):
                historicos_para_sellar.append(folio_rep)
                continue
            nuevos.append(rep)

        if historicos_para_sellar:
            db_manager.marcar_baseline_suscripcion(sub_id, historicos_para_sellar)

        if not nuevos:
            continue

        for rep in nuevos:
            folio = str(rep.get("folio", "")).strip().upper()
            clave = str(rep.get("tipo", "SOS")).strip().upper()
            cat = obtener_categoria_por_clave(clave) if clave else None
            tipo_nombre = rep.get("tipo_nombre") or (cat["nombre"] if cat else clave)
            lat_rep = rep.get("lat")
            lon_rep = rep.get("lon")
            coords_txt = (
                f"`{round(float(lat_rep), 3)}, {round(float(lon_rep), 3)}`"
                if lat_rep is not None and lon_rep is not None
                else f"Colonia {sub['colonia']} (aprox. `{round(float(sub['lat']), 3)}, {round(float(sub['lon']), 3)}`)"
            )
            fecha_txt = str(rep.get("fecha_hecho", ""))[:16].replace("T", " ") or "Reciente"
            resumen_txt = _escapar_markdown_telegram(
                _redactar_resumen_incidente(
                    str(tipo_nombre),
                    descripcion=rep.get("descripcion"),
                    resumen_api=rep.get("resumen"),
                )
            )

            # Si el mismo chat tiene 2 zonas superpuestas, marcar en ambas y enviar 1 sola vez
            if (cid, folio) in notificados_ciclo:
                db_manager.registrar_alerta_enviada(sub_id, folio)
                continue

            mensaje = (
                "🔔 *Alerta Automática en tu Zona Suscrita*\n\n"
                f"• *Suscripción:* #{sub_id} — {sub['colonia']} (colonia y radio {sub['radio_m']} m)\n"
                f"• *Categoría:* {tipo_nombre} (`{clave}`)\n"
                f"• *Resumen:* {resumen_txt}\n"
                f"• *Ubicación aproximada:* {coords_txt}\n"
                f"• *Fecha del hecho:* {fecha_txt}\n"
                f"• *Folio validado:* `{folio}`\n\n"
                f"{config.AVISO_LEGAL_INFORMATIVO}"
            )
            try:
                chat_destino: int | str = int(cid) if cid.lstrip("-").isdigit() else cid
                res = bot.send_message(
                    chat_id=chat_destino,
                    text=mensaje,
                    parse_mode="Markdown",
                )
                if inspect.isawaitable(res):
                    await res
                db_manager.registrar_alerta_enviada(sub_id, folio)
                notificados_ciclo.add((cid, folio))
                enviadas += 1
            except Exception as exc:  # pragma: no cover - red/bloqueo Telegram
                logger.warning("No se pudo enviar alerta automática al chat %s: %s", cid, exc)

    return enviadas


def obtener_handler_delitos(api_client: E01ApiClient | None = None) -> CommandHandler:
    """Construye el CommandHandler de /delitos (API E01 con respaldo al catálogo local)."""
    cliente_e01 = api_client or E01ApiClient(
        config.E01_API_URL, config.E01_TIMEOUT_SEGUNDOS
    )

    async def delitos_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not update.message:
            return

        items: list[dict[str, Any]] = []
        origen = "API Central E01"
        if cliente_e01.habilitado:
            items = cliente_e01.obtener_catalogo_delitos()

        if not items:
            origen = "Catálogo local VigíaSLP"
            catalogo_local = cargar_catalogo()
            items = [
                {
                    "clave": clave,
                    "nombre": info["nombre"],
                    "publicacion": "punto" if info.get("publicable_mapa", True) and clave != "VFS" else "no",
                }
                for clave, info in catalogo_local.items()
            ]

        lineas = [f"📋 *Catálogo de Tipos de Delito VigíaSLP* _({origen})_\n"]
        for d in items:
            clave = str(d.get("clave", "")).upper()
            nombre = str(d.get("nombre", ""))
            no_publicable = clave == "VFS" or d.get("publicacion") == "no" or d.get("publicable_mapa") is False
            if no_publicable:
                lineas.append(
                    f"• *{clave}* — {nombre} _(No publicable en mapa; se canaliza al 911/089)_"
                )
            else:
                lineas.append(f"• *{clave}* — {nombre}")

        lineas.append(f"\n{config.AVISO_LEGAL_INFORMATIVO}")
        await update.message.reply_text("\n".join(lineas), parse_mode="Markdown")

    return CommandHandler("delitos", delitos_command)


def construir_conversation_handler_alertas(
    db_manager: DatabaseManager,
    api_client: E01ApiClient | None = None,
) -> ConversationHandler:
    """Construye el ConversationHandler de /alertas para suscripción por zona (E07)."""
    cliente_e01 = api_client if api_client is not None else E01ApiClient(
        config.E01_API_URL, config.E01_TIMEOUT_SEGUNDOS
    )

    async def iniciar_alerta(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        if not update.message:
            return ConversationHandler.END

        context.user_data.pop(KEY_TMP_ALERTA, None)

        teclado_gps = ReplyKeyboardMarkup(
            [[KeyboardButton("📍 Enviar mi ubicación para alerta", request_location=True)]],
            resize_keyboard=True,
            one_time_keyboard=True,
        )
        await update.message.reply_text(
            "🔔 *Nueva Suscripción de Alertas por Zona (E07)*\n\n"
            "Comparte un *pin de ubicación GPS* dentro de San Luis Potosí capital usando "
            "el botón de abajo, o elige una colonia manualmente.\n"
            "_(Puedes cancelar en cualquier momento con /cancelar)_",
            reply_markup=teclado_gps,
            parse_mode="Markdown",
        )
        await update.message.reply_text(
            "¿Prefieres monitorear una colonia del catálogo oficial?",
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "🏘️ Elegir colonia manualmente",
                            callback_data="alerta_ubic_manual",
                        )
                    ]
                ]
            ),
        )
        return ALERTA_ESPERANDO_UBICACION

    async def recibir_ubicacion_alerta(
        update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        if not update.message or not update.message.location:
            return ALERTA_ESPERANDO_UBICACION

        lat = float(update.message.location.latitude)
        lon = float(update.message.location.longitude)

        if not validar_bounding_box_slp(lat, lon):
            await update.message.reply_text(
                "🚫 La ubicación enviada está *fuera de San Luis Potosí capital*.\n"
                "Envía un pin dentro de la capital o elige una colonia manualmente.",
                parse_mode="Markdown",
                reply_markup=InlineKeyboardMarkup(
                    [
                        [
                            InlineKeyboardButton(
                                "🏘️ Elegir colonia manualmente",
                                callback_data="alerta_ubic_manual",
                            )
                        ]
                    ]
                ),
            )
            return ALERTA_ESPERANDO_UBICACION

        colonia, dist_km = obtener_colonia_mas_cercana(lat, lon)
        col_id_e05, col_nombre_e05 = await asyncio.to_thread(
            _resolver_colonia_e05, cliente_e01, lat, lon
        )
        nombre_zona = col_nombre_e05 or colonia["nombre"]
        chat_id = _extraer_chat_id(update)
        existente = db_manager.buscar_suscripcion_por_colonia(
            chat_id, nombre_zona, colonia_id_e05=col_id_e05
        )
        if existente is not None:
            context.user_data[KEY_TMP_ALERTA] = {
                "lat": float(existente["lat"]),
                "lon": float(existente["lon"]),
                "colonia": existente["colonia"],
                "colonia_id_e05": existente.get("colonia_id_e05") or col_id_e05,
                "editar_sub_id": int(existente["id"]),
                "radio_anterior": int(existente["radio_m"]),
            }
            await update.message.reply_text(
                f"📍 Ubicación detectada en *{existente['colonia']}*.",
                reply_markup=ReplyKeyboardRemove(),
                parse_mode="Markdown",
            )
            await update.message.reply_text(
                f"⚠️ *Ya estás suscrito a la colonia {existente['colonia']}*\n\n"
                f"• *Suscripción activa:* #{existente['id']}\n"
                f"• *Perímetro actual:* *{existente['radio_m']} metros*\n\n"
                "Solo se permite una suscripción por colonia. ¿Deseas modificar su perímetro?",
                reply_markup=_teclado_confirmar_modificar_perimetro(int(existente["radio_m"])),
                parse_mode="Markdown",
            )
            return ALERTA_CONFIRMANDO_MOD_RADIO

        context.user_data[KEY_TMP_ALERTA] = {
            "lat": lat,
            "lon": lon,
            "colonia": nombre_zona,
            "colonia_id_e05": col_id_e05,
        }

        aviso_zona = (
            f"✅ Ubicación recibida en la colonia *{nombre_zona}*."
            if col_nombre_e05
            else f"✅ Ubicación recibida cerca de *{colonia['nombre']}* (~{dist_km:.2f} km)."
        )
        await update.message.reply_text(
            aviso_zona,
            reply_markup=ReplyKeyboardRemove(),
            parse_mode="Markdown",
        )
        await update.message.reply_text(
            "📏 Ahora selecciona el *perímetro de monitoreo* para recibir alertas:",
            reply_markup=_teclado_radios(),
            parse_mode="Markdown",
        )
        return ALERTA_ESPERANDO_RADIO

    async def abrir_colonias_alerta(
        update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        query = update.callback_query
        if not query:
            return ALERTA_ESPERANDO_UBICACION
        await query.answer()
        await query.edit_message_text(
            "🏘️ Selecciona la *colonia de San Luis Potosí* que deseas monitorear:",
            reply_markup=_construir_teclado_colonias_alerta(0),
            parse_mode="Markdown",
        )
        return ALERTA_SELECCIONANDO_COLONIA

    async def paginar_colonias_alerta(
        update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        query = update.callback_query
        if not query or not query.data:
            return ALERTA_SELECCIONANDO_COLONIA
        await query.answer()
        pagina = int(query.data.split("_")[-1])
        await query.edit_message_reply_markup(
            reply_markup=_construir_teclado_colonias_alerta(pagina)
        )
        return ALERTA_SELECCIONANDO_COLONIA

    async def seleccionar_colonia_alerta(
        update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        query = update.callback_query
        if not query or not query.data:
            return ALERTA_SELECCIONANDO_COLONIA
        await query.answer()

        colonia_id = query.data.replace("alerta_col_", "", 1)
        colonia = obtener_colonia_por_id(colonia_id)
        if not colonia:
            await query.edit_message_text(
                "⚠️ Colonia no encontrada. Selecciona una opción válida:",
                reply_markup=_construir_teclado_colonias_alerta(0),
            )
            return ALERTA_SELECCIONANDO_COLONIA

        lat_col = float(colonia["lat"])
        lon_col = float(colonia["lon"])
        col_id_e05, _ = await asyncio.to_thread(
            _resolver_colonia_e05, cliente_e01, lat_col, lon_col
        )
        chat_id = _extraer_chat_id(update)
        existente = db_manager.buscar_suscripcion_por_colonia(
            chat_id, colonia["nombre"], colonia_id_e05=col_id_e05
        )
        if existente is not None:
            context.user_data[KEY_TMP_ALERTA] = {
                "lat": float(existente["lat"]),
                "lon": float(existente["lon"]),
                "colonia": existente["colonia"],
                "colonia_id_e05": existente.get("colonia_id_e05") or col_id_e05,
                "editar_sub_id": int(existente["id"]),
                "radio_anterior": int(existente["radio_m"]),
            }
            await query.edit_message_text(
                f"⚠️ *Ya estás suscrito a la colonia {existente['colonia']}*\n\n"
                f"• *Suscripción activa:* #{existente['id']}\n"
                f"• *Perímetro actual:* *{existente['radio_m']} metros*\n\n"
                "Solo se permite una suscripción por colonia. ¿Deseas modificar su perímetro?",
                reply_markup=_teclado_confirmar_modificar_perimetro(int(existente["radio_m"])),
                parse_mode="Markdown",
            )
            return ALERTA_CONFIRMANDO_MOD_RADIO

        context.user_data[KEY_TMP_ALERTA] = {
            "lat": lat_col,
            "lon": lon_col,
            "colonia": colonia["nombre"],
            "colonia_id_e05": col_id_e05,
        }
        await query.edit_message_text(
            f"📍 Colonia seleccionada: *{colonia['nombre']}*.\n\n"
            "📏 Ahora elige el *perímetro de monitoreo*:",
            reply_markup=_teclado_radios(),
            parse_mode="Markdown",
        )
        return ALERTA_ESPERANDO_RADIO

    async def responder_modificar_perimetro(
        update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        query = update.callback_query
        if not query or not query.data:
            return ALERTA_CONFIRMANDO_MOD_RADIO
        await query.answer()

        datos = context.user_data.get(KEY_TMP_ALERTA)
        if not datos or not datos.get("editar_sub_id"):
            context.user_data.pop(KEY_TMP_ALERTA, None)
            await query.edit_message_text(
                "⚠️ Tu sesión de alerta expiró. Envía /alertas para configurar nuevamente."
            )
            return ConversationHandler.END

        if query.data == "alerta_mod_no":
            context.user_data.pop(KEY_TMP_ALERTA, None)
            await query.edit_message_text(
                f"✅ Se conservó tu suscripción *#{datos['editar_sub_id']}* "
                f"(*{datos['colonia']}*) con perímetro de *{datos['radio_anterior']} metros* sin cambios.\n\n"
                "Usa /misalertas cuando quieras revisar o ajustar tus colonias activas.",
                parse_mode="Markdown",
            )
            return ConversationHandler.END

        radio_actual = int(datos["radio_anterior"])
        await query.edit_message_text(
            f"✏️ *Modificar perímetro — {datos['colonia']}* (Suscripción #{datos['editar_sub_id']})\n\n"
            f"• *Perímetro actual:* *{radio_actual} metros*\n\n"
            "📏 Selecciona el *nuevo perímetro de monitoreo*:",
            reply_markup=_teclado_radios(radio_actual=radio_actual),
            parse_mode="Markdown",
        )
        return ALERTA_ESPERANDO_RADIO

    async def recibir_radio_alerta(
        update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        query = update.callback_query
        if not query or not query.data:
            return ALERTA_ESPERANDO_RADIO
        await query.answer()

        radio = int(query.data.split("_")[-1])
        if radio not in config.RADIOS_ALERTA_PERMITIDOS:
            await query.edit_message_text(
                "⚠️ Radio inválido. Selecciona una opción permitida:",
                reply_markup=_teclado_radios(),
            )
            return ALERTA_ESPERANDO_RADIO

        datos = context.user_data.pop(KEY_TMP_ALERTA, None)
        if not datos:
            await query.edit_message_text(
                "⚠️ Tu sesión de alerta expiró. Envía /alertas para configurar nuevamente."
            )
            return ConversationHandler.END

        chat_id = _extraer_chat_id(update)
        editar_sub_id = datos.get("editar_sub_id")
        radio_anterior = datos.get("radio_anterior")

        # Respaldo de unicidad: si llegó sin pasar por el warning, actualizar la existente sin duplicar
        if editar_sub_id is None:
            existente = db_manager.buscar_suscripcion_por_colonia(
                chat_id, datos["colonia"], colonia_id_e05=datos.get("colonia_id_e05")
            )
            if existente is not None:
                editar_sub_id = int(existente["id"])
                radio_anterior = int(existente["radio_m"])

        if editar_sub_id is not None:
            sub = db_manager.actualizar_radio_suscripcion(
                int(editar_sub_id), chat_id, radio
            )
            if sub is None:
                await query.edit_message_text(
                    "⚠️ No se encontró la suscripción activa. Usa /misalertas para verificar tus colonias."
                )
                return ConversationHandler.END
            # Si el perímetro creció, registrar baseline del nuevo anillo para evitar spam histórico
            if cliente_e01.habilitado and radio_anterior is not None and radio > int(radio_anterior):
                reportes_base, _ = await asyncio.to_thread(
                    _consultar_reportes_suscripcion,
                    cliente_e01,
                    sub,
                    100,
                )
                if reportes_base is not None:
                    folios_base = [
                        str(r.get("folio", "")).strip().upper()
                        for r in reportes_base
                        if r.get("folio")
                    ]
                    db_manager.marcar_baseline_suscripcion(int(sub["id"]), folios_base)

            if radio_anterior is not None and radio == int(radio_anterior):
                await query.edit_message_text(
                    f"ℹ️ Tu suscripción *#{sub['id']}* (*{sub['colonia']}*) ya tenía un perímetro de "
                    f"*{radio} metros*. No se creó ninguna suscripción duplicada.\n\n"
                    "Usa /misalertas para consultar o modificar tus colonias activas.",
                    parse_mode="Markdown",
                )
            else:
                await query.edit_message_text(
                    f"✅ *Perímetro actualizado — Suscripción #{sub['id']}*\n\n"
                    f"• *Colonia:* {sub['colonia']}\n"
                    f"• *Perímetro anterior:* {radio_anterior} metros\n"
                    f"• *Nuevo perímetro:* *{sub['radio_m']} metros*\n\n"
                    "Seguirás recibiendo alertas automáticas en tu colonia con este nuevo perímetro.\n"
                    "Usa /misalertas para ver tus colonias activas.",
                    parse_mode="Markdown",
                )
            return ConversationHandler.END

        sub = db_manager.crear_suscripcion(
            chat_id=chat_id,
            lat=datos["lat"],
            lon=datos["lon"],
            radio_m=radio,
            colonia=datos["colonia"],
            colonia_id_e05=datos.get("colonia_id_e05"),
        )
        # Inicializar baseline inmediatamente contra E01 (radio + polígono de colonia) para notificar solo NUEVOS validados
        folios_base: list[str] = []
        if cliente_e01.habilitado:
            reportes_base, _ = await asyncio.to_thread(
                _consultar_reportes_suscripcion,
                cliente_e01,
                sub,
                100,
            )
            if reportes_base is not None:
                folios_base = [
                    str(r.get("folio", "")).strip().upper()
                    for r in reportes_base
                    if r.get("folio")
                ]
        # Marcar baseline inicializado siempre; el filtro estricto por timestamp (creada_en) impide cualquier spam histórico
        db_manager.marcar_baseline_suscripcion(int(sub["id"]), folios_base)

        cobertura_txt = (
            f"Colonia *{sub['colonia']}* + radio de *{sub['radio_m']} metros*"
            if sub.get("colonia_id_e05") is not None
            else f"Radio de *{sub['radio_m']} metros*"
        )
        await query.edit_message_text(
            f"✅ *Suscripción #{sub['id']} registrada*\n\n"
            f"• *Zona:* {sub['colonia']}\n"
            f"• *Ubicación aproximada:* `{round(sub['lat'], 3)}, {round(sub['lon'], 3)}`\n"
            f"• *Cobertura:* {cobertura_txt}\n\n"
            f"Recibirás notificaciones automáticas en cuanto se validen nuevos reportes en tu colonia o radio "
            f"(tanto del portal web como de Telegram), o puedes consultar manualmente con /novedades.\n"
            f"Para eliminarla usa `/baja {sub['id']}`.\n\n"
            f"{config.AVISO_LEGAL_INFORMATIVO}",
            parse_mode="Markdown",
        )
        return ConversationHandler.END

    async def cancelar_alerta(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        context.user_data.pop(KEY_TMP_ALERTA, None)
        if update.message:
            await update.message.reply_text(
                "🛑 Configuración de alerta cancelada.",
                reply_markup=ReplyKeyboardRemove(),
            )
        return ConversationHandler.END

    async def interrumpir_para_reporte(
        update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        context.user_data.pop(KEY_TMP_ALERTA, None)
        if update.message:
            await update.message.reply_text(
                "🛑 Se canceló la configuración de alerta en curso.\n"
                "Envía /reportar nuevamente para iniciar tu reporte ciudadano.",
                reply_markup=ReplyKeyboardRemove(),
            )
        return ConversationHandler.END

    async def timeout_alerta(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        context.user_data.pop(KEY_TMP_ALERTA, None)
        if update and update.effective_message:
            await update.effective_message.reply_text(
                "⏱️ Sesión de alertas expirada por inactividad (10 minutos). "
                "Usa /alertas para iniciar nuevamente.",
                reply_markup=ReplyKeyboardRemove(),
            )
        return ConversationHandler.END

    return ConversationHandler(
        entry_points=[CommandHandler("alertas", iniciar_alerta)],
        states={
            ALERTA_ESPERANDO_UBICACION: [
                MessageHandler(filters.LOCATION, recibir_ubicacion_alerta),
                CallbackQueryHandler(abrir_colonias_alerta, pattern=r"^alerta_ubic_manual$"),
            ],
            ALERTA_SELECCIONANDO_COLONIA: [
                CallbackQueryHandler(paginar_colonias_alerta, pattern=r"^alerta_colpage_\d+$"),
                CallbackQueryHandler(seleccionar_colonia_alerta, pattern=r"^alerta_col_col_\d+$"),
            ],
            ALERTA_ESPERANDO_RADIO: [
                CallbackQueryHandler(recibir_radio_alerta, pattern=r"^alerta_radio_\d+$"),
            ],
            ALERTA_CONFIRMANDO_MOD_RADIO: [
                CallbackQueryHandler(
                    responder_modificar_perimetro, pattern=r"^alerta_mod_(si|no)$"
                ),
            ],
            ConversationHandler.TIMEOUT: [
                MessageHandler(filters.ALL, timeout_alerta),
                CallbackQueryHandler(timeout_alerta),
            ],
        },
        fallbacks=[
            CommandHandler("cancelar", cancelar_alerta),
            CommandHandler("reportar", interrumpir_para_reporte),
        ],
        conversation_timeout=config.CONVERSATION_TIMEOUT_SECONDS,
        allow_reentry=True,
    )


def obtener_handler_mis_alertas(db_manager: DatabaseManager) -> CommandHandler:
    """Construye el CommandHandler de /misalertas con botones para modificar perímetro."""

    async def mis_alertas_command(
        update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        if not update.message:
            return
        chat_id = _extraer_chat_id(update)
        subs = db_manager.listar_suscripciones(chat_id)
        if not subs:
            await update.message.reply_text(
                "🔔 No tienes suscripciones activas. Usa /alertas para registrar una colonia."
            )
            return

        texto, teclado = _formatear_mis_alertas(subs)
        await update.message.reply_text(
            texto, reply_markup=teclado, parse_mode="Markdown"
        )

    return CommandHandler("misalertas", mis_alertas_command)


def obtener_handlers_editar_perimetro(
    db_manager: DatabaseManager,
    api_client: E01ApiClient | None = None,
) -> list[CallbackQueryHandler]:
    """Construye los CallbackQueryHandlers para modificar perímetro desde /misalertas."""
    cliente_e01 = api_client if api_client is not None else E01ApiClient(
        config.E01_API_URL, config.E01_TIMEOUT_SEGUNDOS
    )

    async def abrir_editor_perimetro(
        update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        query = update.callback_query
        if not query or not query.data:
            return
        await query.answer()

        m = re.match(r"^misalertas_edit_(\d+)$", query.data)
        if not m:
            return
        sub_id = int(m.group(1))
        chat_id = _extraer_chat_id(update)
        sub = db_manager.obtener_suscripcion_por_id(sub_id, chat_id)
        if sub is None:
            await query.edit_message_text(
                f"⚠️ No se encontró la suscripción *#{sub_id}* en tu cuenta. Usa /misalertas para actualizar.",
                parse_mode="Markdown",
            )
            return

        radio_actual = int(sub["radio_m"])
        await query.edit_message_text(
            f"✏️ *Modificar perímetro — {sub['colonia']}* (ID #{sub['id']})\n\n"
            f"• *Perímetro actual:* *{radio_actual} metros*\n\n"
            "📏 Selecciona el nuevo perímetro de monitoreo:",
            reply_markup=_teclado_radios(
                radio_actual=radio_actual,
                prefijo=f"misalertas_setradio_{sub['id']}_",
                incluir_volver=True,
            ),
            parse_mode="Markdown",
        )

    async def aplicar_nuevo_perimetro(
        update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        query = update.callback_query
        if not query or not query.data:
            return
        await query.answer()

        m = re.match(r"^misalertas_setradio_(\d+)_(\d+)$", query.data)
        if not m:
            return
        sub_id = int(m.group(1))
        nuevo_radio = int(m.group(2))
        if nuevo_radio not in config.RADIOS_ALERTA_PERMITIDOS:
            await query.edit_message_text("⚠️ Perímetro inválido. Usa /misalertas para reintentar.")
            return

        chat_id = _extraer_chat_id(update)
        anterior = db_manager.obtener_suscripcion_por_id(sub_id, chat_id)
        if anterior is None:
            await query.edit_message_text(
                f"⚠️ No se encontró la suscripción *#{sub_id}* en tu cuenta.",
                parse_mode="Markdown",
            )
            return

        radio_prev = int(anterior["radio_m"])
        actualizada = db_manager.actualizar_radio_suscripcion(sub_id, chat_id, nuevo_radio)
        if actualizada is None:
            await query.edit_message_text("⚠️ No se pudo actualizar el perímetro. Intenta con /misalertas.")
            return

        if cliente_e01.habilitado and nuevo_radio > radio_prev:
            reportes_base, _ = await asyncio.to_thread(
                _consultar_reportes_suscripcion,
                cliente_e01,
                actualizada,
                100,
            )
            if reportes_base is not None:
                folios_base = [
                    str(r.get("folio", "")).strip().upper()
                    for r in reportes_base
                    if r.get("folio")
                ]
                db_manager.marcar_baseline_suscripcion(int(actualizada["id"]), folios_base)

        teclado_volver = InlineKeyboardMarkup(
            [[InlineKeyboardButton("⬅️ Ver mis colonias suscritas", callback_data="misalertas_volver")]]
        )
        if nuevo_radio == radio_prev:
            await query.edit_message_text(
                f"ℹ️ La colonia *{actualizada['colonia']}* (ID #{actualizada['id']}) ya tiene un "
                f"perímetro de *{nuevo_radio} metros*.",
                reply_markup=teclado_volver,
                parse_mode="Markdown",
            )
        else:
            await query.edit_message_text(
                f"✅ *Perímetro actualizado — {actualizada['colonia']}* (ID #{actualizada['id']})\n\n"
                f"• *Perímetro anterior:* {radio_prev} metros\n"
                f"• *Nuevo perímetro:* *{actualizada['radio_m']} metros*",
                reply_markup=teclado_volver,
                parse_mode="Markdown",
            )

    async def volver_a_mis_alertas(
        update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        query = update.callback_query
        if not query:
            return
        await query.answer()
        chat_id = _extraer_chat_id(update)
        subs = db_manager.listar_suscripciones(chat_id)
        if not subs:
            await query.edit_message_text(
                "🔔 No tienes suscripciones activas. Usa /alertas para registrar una colonia."
            )
            return
        texto, teclado = _formatear_mis_alertas(subs)
        await query.edit_message_text(
            texto, reply_markup=teclado, parse_mode="Markdown"
        )

    return [
        CallbackQueryHandler(abrir_editor_perimetro, pattern=r"^misalertas_edit_\d+$"),
        CallbackQueryHandler(aplicar_nuevo_perimetro, pattern=r"^misalertas_setradio_\d+_\d+$"),
        CallbackQueryHandler(volver_a_mis_alertas, pattern=r"^misalertas_volver$"),
    ]


def obtener_handler_baja_alerta(db_manager: DatabaseManager) -> CommandHandler:
    """Construye el CommandHandler de /baja <id> para eliminar una suscripción."""

    async def baja_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not update.message:
            return
        if not context.args or not context.args[0].isdigit():
            await update.message.reply_text(
                "Uso correcto: `/baja <ID>` (ejemplo: `/baja 1`).\n"
                "Revisa tus IDs activos con /misalertas.",
                parse_mode="Markdown",
            )
            return

        sub_id = int(context.args[0])
        chat_id = _extraer_chat_id(update)
        if db_manager.eliminar_suscripcion(sub_id, chat_id):
            await update.message.reply_text(
                f"🗑️ Suscripción *#{sub_id}* eliminada correctamente.",
                parse_mode="Markdown",
            )
        else:
            await update.message.reply_text(
                f"⚠️ No se encontró la suscripción *#{sub_id}* en tu cuenta.",
                parse_mode="Markdown",
            )

    return CommandHandler("baja", baja_command)


def obtener_handler_novedades(
    db_manager: DatabaseManager,
    api_client: E01ApiClient | None = None,
) -> CommandHandler:
    """Construye el CommandHandler de /novedades (API E01 /reportes/radio + fallback SQLite)."""
    cliente_e01 = api_client or E01ApiClient(
        config.E01_API_URL, config.E01_TIMEOUT_SEGUNDOS
    )

    async def novedades_command(
        update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        if not update.message:
            return
        chat_id = _extraer_chat_id(update)
        subs = db_manager.listar_suscripciones(chat_id)
        if not subs:
            await update.message.reply_text(
                "📢 No tienes zonas suscritas. Usa /alertas para configurar una zona primero."
            )
            return

        lineas = ["📢 *Novedades en tus zonas suscritas:*\n"]
        uso_fallback_local = False

        for s in subs:
            if cliente_e01.habilitado:
                reportes_rem, total_rem = await asyncio.to_thread(
                    _consultar_reportes_suscripcion,
                    cliente_e01,
                    s,
                    20,
                )
            else:
                reportes_rem, total_rem = None, 0

            if reportes_rem is not None:
                reportes = reportes_rem
                total = total_rem
                etiqueta_fuente = "API Central E01"
            else:
                uso_fallback_local = True
                reportes, total = db_manager.buscar_reportes_en_radio(
                    lat=s["lat"], lon=s["lon"], metros=s["radio_m"]
                )
                etiqueta_fuente = "Registro local"

            lineas.append(
                f"📍 *Zona #{s['id']} — {s['colonia']} (radio {s['radio_m']} m):* "
                f"*{total}* reporte(s) _({etiqueta_fuente})_"
            )
            if not reportes:
                lineas.append("   • Sin reportes recientes en este radio.")
                continue

            for r in reportes[:5]:
                clave = str(r.get("tipo", "")).upper()
                cat = obtener_categoria_por_clave(clave) if clave else None
                tipo_nombre = r.get("tipo_nombre") or (
                    f"{cat['nombre']} ({clave})" if cat else (clave or "Incidente")
                )
                fecha = str(r.get("fecha_hecho", ""))[:10]
                folio = r.get("folio")
                sufijo_folio = f" · `{folio}`" if folio else ""
                lineas.append(f"   • {tipo_nombre} ({fecha}){sufijo_folio}")

        if uso_fallback_local and cliente_e01.habilitado:
            lineas.append(
                "\nℹ️ _La API central E01 no respondió en este momento; se mostraron registros locales._"
            )
        lineas.append(f"\n{config.AVISO_LEGAL_INFORMATIVO}")
        await update.message.reply_text("\n".join(lineas), parse_mode="Markdown")

    return CommandHandler("novedades", novedades_command)


def obtener_handlers_alertas_consulta(
    db_manager: DatabaseManager,
    api_client: E01ApiClient | None = None,
) -> list[Any]:
    """Retorna todos los handlers de consulta y gestión de alertas (Módulo E07)."""
    return [
        obtener_handler_delitos(api_client=api_client),
        obtener_handler_mis_alertas(db_manager),
        *obtener_handlers_editar_perimetro(db_manager, api_client=api_client),
        obtener_handler_baja_alerta(db_manager),
        obtener_handler_novedades(db_manager, api_client=api_client),
    ]
