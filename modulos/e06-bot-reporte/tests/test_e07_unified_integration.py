"""Pruebas de integración del Bot Unificado VigíaSLP (Módulos E06 + E07)."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from urllib.parse import parse_qs, urlparse

from telegram.ext import CommandHandler, ConversationHandler

from database.api_adapter import E01ApiClient
from database.db_manager import DatabaseManager
from handlers.alerts_flow import (
    ALERTA_CONFIRMANDO_MOD_RADIO,
    ALERTA_ESPERANDO_RADIO,
    ALERTA_ESPERANDO_UBICACION,
    ALERTA_SELECCIONANDO_COLONIA,
    construir_conversation_handler_alertas,
    obtener_handler_baja_alerta,
    obtener_handler_delitos,
    obtener_handler_mis_alertas,
    obtener_handler_novedades,
    obtener_handlers_editar_perimetro,
    revisar_nuevos_reportes_suscripciones,
)
from handlers.report_flow import (
    CONFIRMANDO_CATEGORIA,
    CONFIRMANDO_COLONIA,
    CONFIRMANDO_RESUMEN,
    ESPERANDO_DESCRIPCION,
    ESPERANDO_FECHA_HORA,
    ESPERANDO_UBICACION,
    construir_conversation_handler,
)
from handlers.start_help import help_command, start_command
from main import construir_aplicacion


class _FakeHttpResponse:
    def __init__(self, status: int, payload: dict) -> None:
        self.status = status
        self._raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> "_FakeHttpResponse":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None


def _crear_ctx(bot=None) -> MagicMock:
    ctx = MagicMock()
    ctx.user_data = {}
    ctx.args = []
    if bot is not None:
        ctx.bot = bot
    else:
        b = MagicMock()
        b.send_message = AsyncMock()
        ctx.bot = b
    return ctx


def _upd_msg(
    texto: str | None = None,
    location=None,
    user_id: int = 9001,
    chat_id: int = 9001,
):
    msg = MagicMock()
    msg.text = texto
    msg.location = location
    msg.chat_id = chat_id
    msg.reply_text = AsyncMock()
    return SimpleNamespace(
        message=msg,
        effective_message=msg,
        effective_user=SimpleNamespace(id=user_id),
        effective_chat=SimpleNamespace(id=chat_id),
        callback_query=None,
    )


def _upd_cb(data: str, user_id: int = 9001, chat_id: int = 9001):
    msg = MagicMock()
    msg.chat_id = chat_id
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
        effective_chat=SimpleNamespace(id=chat_id),
        callback_query=query,
    )


def test_aplicacion_unificada_registra_comandos_e06_y_e07(tmp_path: Path) -> None:
    """Verifica que una sola instancia Application registre todos los comandos de E06 y E07."""
    db = DatabaseManager(str(tmp_path / "unified.db"))
    db.inicializar_bd()
    app = construir_aplicacion("123456:TEST_TOKEN_UNIFICADO", db)

    comandos: set[str] = set()
    for handler in app.handlers[0]:
        if isinstance(handler, CommandHandler):
            comandos.update(handler.commands)
        elif isinstance(handler, ConversationHandler):
            for ep in handler.entry_points:
                if isinstance(ep, CommandHandler):
                    comandos.update(ep.commands)

    esperados = {
        "start",
        "ayuda",
        "reportar",
        "mireporte",
        "alertas",
        "misalertas",
        "novedades",
        "baja",
        "delitos",
    }
    assert esperados.issubset(comandos)


def test_start_y_ayuda_muestran_menu_unificado() -> None:
    """Verifica que /start y /ayuda presenten las funciones de ambos módulos E06 y E07."""

    async def ejecutar() -> None:
        ctx = _crear_ctx()
        u_start = _upd_msg("/start")
        await start_command(u_start, ctx)
        txt_start = u_start.message.reply_text.call_args[0][0]
        for cmd in ("/reportar", "/mireporte", "/alertas", "/misalertas", "/novedades", "/baja", "/delitos"):
            assert cmd in txt_start

        u_help = _upd_msg("/ayuda")
        await help_command(u_help, ctx)
        txt_help = u_help.message.reply_text.call_args[0][0]
        assert "911" in txt_help and "089" in txt_help
        assert "/reportar" in txt_help and "/alertas" in txt_help

        # Verificar enlace profundo desde el chatbot del Portal Web E02 (?start=reportar / ?start=alertas)
        ctx.args = ["alertas"]
        u_deep = _upd_msg("/start alertas")
        await start_command(u_deep, ctx)
        txt_deep = u_deep.message.reply_text.call_args[0][0]
        assert "Portal Web VigíaSLP" in txt_deep and "/alertas" in txt_deep

    asyncio.run(ejecutar())


def test_flujo_alertas_gps_y_colonia_misalertas_y_baja(tmp_path: Path) -> None:
    """Prueba el ciclo completo E07: /alertas (GPS y colonia), bbox SLP, /misalertas y /baja."""

    async def ejecutar() -> None:
        db = DatabaseManager(str(tmp_path / "alertas.db"))
        db.inicializar_bd()
        conv = construir_conversation_handler_alertas(db)
        h_mis = obtener_handler_mis_alertas(db)
        h_baja = obtener_handler_baja_alerta(db)
        ctx = _crear_ctx()

        # 1. /alertas -> rechaza coordenada fuera de SLP
        estado = await conv.entry_points[0].callback(_upd_msg("/alertas", chat_id=101), ctx)
        assert estado == ALERTA_ESPERANDO_UBICACION

        fuera_slp = SimpleNamespace(latitude=19.4326, longitude=-99.1332)  # CDMX
        estado = await conv.states[ALERTA_ESPERANDO_UBICACION][0].callback(
            _upd_msg(location=fuera_slp, chat_id=101), ctx
        )
        assert estado == ALERTA_ESPERANDO_UBICACION

        # 2. Pin GPS válido en Centro Histórico SLP -> selecciona radio 500 m
        en_slp = SimpleNamespace(latitude=22.1515, longitude=-100.9763)
        estado = await conv.states[ALERTA_ESPERANDO_UBICACION][0].callback(
            _upd_msg(location=en_slp, chat_id=101), ctx
        )
        assert estado == ALERTA_ESPERANDO_RADIO

        upd_r = _upd_cb("alerta_radio_500", chat_id=101)
        estado = await conv.states[ALERTA_ESPERANDO_RADIO][0].callback(upd_r, ctx)
        assert estado == ConversationHandler.END
        txt_ok = upd_r.callback_query.edit_message_text.call_args[0][0]
        assert "Suscripción #1 registrada" in txt_ok
        assert "500 metros" in txt_ok

        # 3. Segunda suscripción eligiendo colonia manualmente
        await conv.entry_points[0].callback(_upd_msg("/alertas", chat_id=101), ctx)
        estado = await conv.states[ALERTA_ESPERANDO_UBICACION][1].callback(
            _upd_cb("alerta_ubic_manual", chat_id=101), ctx
        )
        assert estado == ALERTA_SELECCIONANDO_COLONIA

        estado = await conv.states[ALERTA_SELECCIONANDO_COLONIA][1].callback(
            _upd_cb("alerta_col_col_02", chat_id=101), ctx
        )
        assert estado == ALERTA_ESPERANDO_RADIO

        upd_r2 = _upd_cb("alerta_radio_1000", chat_id=101)
        estado = await conv.states[ALERTA_ESPERANDO_RADIO][0].callback(upd_r2, ctx)
        assert estado == ConversationHandler.END

        # 4. /misalertas lista las 2 zonas
        upd_mis = _upd_msg("/misalertas", chat_id=101)
        await h_mis.callback(upd_mis, ctx)
        txt_mis = upd_mis.message.reply_text.call_args[0][0]
        assert "ID #1" in txt_mis and "ID #2" in txt_mis

        # 5. Otro usuario (chat 202) NO puede borrar la suscripción #1 del chat 101
        ctx.args = ["1"]
        upd_otro = _upd_msg("/baja 1", user_id=202, chat_id=202)
        await h_baja.callback(upd_otro, ctx)
        assert "No se encontró" in upd_otro.message.reply_text.call_args[0][0]
        assert len(db.listar_suscripciones("101")) == 2

        # 6. Chat 101 sí elimina su suscripción #1
        upd_baja = _upd_msg("/baja 1", user_id=101, chat_id=101)
        await h_baja.callback(upd_baja, ctx)
        assert "eliminada correctamente" in upd_baja.message.reply_text.call_args[0][0]
        assert len(db.listar_suscripciones("101")) == 1

    asyncio.run(ejecutar())


def test_delitos_y_novedades_online_e01_y_fallback_local(
    tmp_path: Path, monkeypatch
) -> None:
    """Prueba /delitos y /novedades contra API E01 (meta.total) y fallback local SQLite."""
    online = {"activo": True}

    def fake_urlopen(req: urllib.request.Request, timeout: float = 5.0):
        if not online["activo"]:
            raise urllib.error.URLError("Connection refused")
        parsed = urlparse(req.full_url)
        qs = parse_qs(parsed.query)
        if parsed.path == "/api/v1/catalogos/tipos-delito":
            return _FakeHttpResponse(
                200,
                {
                    "datos": [
                        {"clave": "RTR", "nombre": "Robo a transeúnte", "publicacion": "punto"},
                        {"clave": "VFS", "nombre": "Violencia familiar o sexual", "publicacion": "no"},
                    ],
                    "meta": {"pagina": 1, "por_pagina": 100, "total": 2},
                },
            )
        if parsed.path == "/api/v1/reportes/radio":
            assert qs["metros"] == ["500"]
            return _FakeHttpResponse(
                200,
                {
                    "datos": [
                        {
                            "folio": "VS-AABBCCDDEE",
                            "tipo": "RTR",
                            "fecha_hecho": "2026-12-01 18:30:00",
                            "estado": "validado",
                            "lat": 22.152,
                            "lon": -100.976,
                        }
                    ],
                    "meta": {"pagina": 1, "por_pagina": 20, "total": 7, "aviso": "Aviso E01"},
                },
            )
        raise AssertionError(f"Ruta inesperada: {req.full_url}")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    async def ejecutar() -> None:
        db = DatabaseManager(str(tmp_path / "novedades.db"))
        db.inicializar_bd()
        db.crear_suscripcion("303", 22.1515, -100.9763, 500, colonia="Centro Histórico")

        # Reportes locales (uno publicable en Centro Histórico y uno VFS que NO debe salir)
        db.insertar_reporte(
            {
                "user_hash": "a" * 64,
                "categoria_clave": "RVE",
                "categoria_nombre": "Robo de vehículo",
                "descripcion": "Robo de coche estacionado",
                "latitud": 22.1516,
                "longitud": -100.9762,
                "colonia": "Centro Histórico",
                "precision_ubicacion": "gps_exacta",
                "fecha_incidente": "2026-12-03T14:00:00-06:00",
                "publicable_mapa": True,
            }
        )
        db.insertar_reporte(
            {
                "user_hash": "b" * 64,
                "categoria_clave": "VFS",
                "categoria_nombre": "Violencia familiar o sexual",
                "descripcion": "Incidente confidencial en domicilio",
                "latitud": 22.1515,
                "longitud": -100.9763,
                "colonia": "Centro Histórico",
                "precision_ubicacion": "gps_exacta",
                "fecha_incidente": "2026-12-03T14:10:00-06:00",
                "publicable_mapa": False,
            }
        )

        client = E01ApiClient("http://localhost:8000")
        h_delitos = obtener_handler_delitos(api_client=client)
        h_nov = obtener_handler_novedades(db, api_client=client)
        ctx = _crear_ctx()

        # Online: /delitos lee E01 y marca VFS como no publicable
        u_del = _upd_msg("/delitos", chat_id=303)
        await h_delitos.callback(u_del, ctx)
        txt_del = u_del.message.reply_text.call_args[0][0]
        assert "API Central E01" in txt_del
        assert "VFS" in txt_del and "911/089" in txt_del

        # Online: /novedades lee meta.total=7 y resuelve RTR -> Robo a transeúnte
        u_nov = _upd_msg("/novedades", chat_id=303)
        await h_nov.callback(u_nov, ctx)
        txt_nov = u_nov.message.reply_text.call_args[0][0]
        assert "*7* reporte(s)" in txt_nov
        assert "Robo a transeúnte (RTR)" in txt_nov
        assert "VS-AABBCCDDEE" in txt_nov

        # Offline: /delitos cae al catálogo local (12 categorías) y /novedades a SQLite (sin VFS)
        online["activo"] = False
        u_del_off = _upd_msg("/delitos", chat_id=303)
        await h_delitos.callback(u_del_off, ctx)
        txt_del_off = u_del_off.message.reply_text.call_args[0][0]
        assert "Catálogo local VigíaSLP" in txt_del_off
        assert "RAP" in txt_del_off and "VFS" in txt_del_off

        u_nov_off = _upd_msg("/novedades", chat_id=303)
        await h_nov.callback(u_nov_off, ctx)
        txt_nov_off = u_nov_off.message.reply_text.call_args[0][0]
        assert "*1* reporte(s) _(Registro local)_" in txt_nov_off
        assert "Robo de vehículo" in txt_nov_off
        assert "Violencia familiar" not in txt_nov_off

    asyncio.run(ejecutar())


def test_alerta_proactiva_e06_hacia_suscriptores_e07_y_proteccion_vfs(
    tmp_path: Path,
) -> None:
    """Al crear un reporte publicable en E06, notifica a suscriptores E07; nunca en VFS."""

    async def ejecutar() -> None:
        db = DatabaseManager(str(tmp_path / "proactiva.db"))
        db.inicializar_bd()

        # Chat 1001 suscrito en Centro Histórico (500 m) -> DEBE recibir alerta
        db.crear_suscripcion("1001", 22.1515, -100.9763, 500, colonia="Centro Histórico")
        # Chat 1002 suscrito lejos (Lomas ~5 km) -> NO debe recibir alerta
        db.crear_suscripcion("1002", 22.1410, -101.0280, 500, colonia="Lomas")
        # Chat 2000 (el propio reportante) también suscrito en Centro -> NO auto-notificarse
        db.crear_suscripcion("2000", 22.1515, -100.9763, 500, colonia="Centro Histórico")

        bot_mock = MagicMock()
        bot_mock.send_message = AsyncMock()
        conv_rep = construir_conversation_handler(db)

        # Reporte publicable (RTR) en Centro Histórico creado por chat 2000
        ctx = _crear_ctx(bot=bot_mock)
        await conv_rep.entry_points[0].callback(_upd_msg("/reportar", user_id=2000, chat_id=2000), ctx)
        loc = SimpleNamespace(latitude=22.151678, longitude=-100.976123)
        await conv_rep.states[ESPERANDO_UBICACION][0].callback(
            _upd_msg(location=loc, user_id=2000, chat_id=2000), ctx
        )
        await conv_rep.states[CONFIRMANDO_COLONIA][0].callback(
            _upd_cb("col_confirmar", user_id=2000, chat_id=2000), ctx
        )
        await conv_rep.states[ESPERANDO_DESCRIPCION][0].callback(
            _upd_msg("Me asaltaron caminando y quitaron el celular", user_id=2000, chat_id=2000), ctx
        )
        await conv_rep.states[CONFIRMANDO_CATEGORIA][0].callback(
            _upd_cb("cat_confirmar", user_id=2000, chat_id=2000), ctx
        )
        await conv_rep.states[ESPERANDO_FECHA_HORA][0].callback(
            _upd_cb("fecha_ahora", user_id=2000, chat_id=2000), ctx
        )
        estado = await conv_rep.states[CONFIRMANDO_RESUMEN][0].callback(
            _upd_cb("rep_enviar", user_id=2000, chat_id=2000), ctx
        )
        assert estado == ConversationHandler.END

        assert bot_mock.send_message.await_count == 1
        kwargs_envio = bot_mock.send_message.await_args.kwargs
        assert kwargs_envio["chat_id"] == 1001
        assert "RTR" in kwargs_envio["text"]
        assert "22.152, -100.976" in kwargs_envio["text"]  # Coordenadas aproximadas (3 decimales)
        assert "22.151678" not in kwargs_envio["text"]  # Nunca filtra GPS exacto

        # Reporte confidencial VFS en Centro Histórico -> NO debe disparar alertas a nadie
        bot_mock.send_message.reset_mock()
        ctx_vfs = _crear_ctx(bot=bot_mock)
        await conv_rep.entry_points[0].callback(_upd_msg("/reportar", user_id=2001, chat_id=2001), ctx_vfs)
        await conv_rep.states[ESPERANDO_UBICACION][0].callback(
            _upd_msg(location=loc, user_id=2001, chat_id=2001), ctx_vfs
        )
        await conv_rep.states[CONFIRMANDO_COLONIA][0].callback(
            _upd_cb("col_confirmar", user_id=2001, chat_id=2001), ctx_vfs
        )
        await conv_rep.states[ESPERANDO_DESCRIPCION][0].callback(
            _upd_msg("Caso grave de violencia familiar en domicilio", user_id=2001, chat_id=2001),
            ctx_vfs,
        )
        await conv_rep.states[CONFIRMANDO_CATEGORIA][0].callback(
            _upd_cb("cat_confirmar", user_id=2001, chat_id=2001), ctx_vfs
        )
        await conv_rep.states[ESPERANDO_FECHA_HORA][0].callback(
            _upd_cb("fecha_ahora", user_id=2001, chat_id=2001), ctx_vfs
        )
        await conv_rep.states[CONFIRMANDO_RESUMEN][0].callback(
            _upd_cb("rep_enviar", user_id=2001, chat_id=2001), ctx_vfs
        )
        assert bot_mock.send_message.await_count == 0

    asyncio.run(ejecutar())


def test_lanzador_delegado_e07_apunta_al_bot_unificado(tmp_path: Path) -> None:
    """Verifica que modulos/e07-bot-consulta-alertas/bot.py y db.py deleguen al bot unificado."""
    e07_dir = Path(__file__).resolve().parent.parent.parent / "e07-bot-consulta-alertas"

    spec_bot = importlib.util.spec_from_file_location("e07_bot_delegado", e07_dir / "bot.py")
    assert spec_bot is not None and spec_bot.loader is not None
    mod_bot = importlib.util.module_from_spec(spec_bot)
    spec_bot.loader.exec_module(mod_bot)
    assert mod_bot.construir_aplicacion is construir_aplicacion

    spec_db = importlib.util.spec_from_file_location("e07_db_delegado", e07_dir / "db.py")
    assert spec_db is not None and spec_db.loader is not None
    mod_db = importlib.util.module_from_spec(spec_db)
    spec_db.loader.exec_module(mod_db)

    mod_db.DB_NAME = str(tmp_path / "e07_wrapper.db")
    mod_db.init_db()
    sub_id = mod_db.crear_suscripcion("505", 22.1515, -100.9763, 250)
    assert sub_id == 1
    assert len(mod_db.listar_suscripciones("505")) == 1
    assert mod_db.eliminar_suscripcion(sub_id, "505") is True
    assert mod_db.listar_suscripciones("505") == []


def test_monitor_automatico_e07_notifica_nuevos_validados_y_evita_spam_historico(
    tmp_path: Path, monkeypatch
) -> None:
    """Verifica baseline sin spam histórico, push al validarse un nuevo reporte, deduplicación y filtro VFS."""
    reportes_api: list[dict] = [
        {
            "folio": "VS-HIST000001",
            "tipo": "RTR",
            "fecha_hecho": "2026-11-20 12:00:00",
            "estado": "validado",
            "lat": 22.152,
            "lon": -100.976,
        }
    ]

    def fake_urlopen(req: urllib.request.Request, timeout: float = 5.0):
        parsed = urlparse(req.full_url)
        if parsed.path == "/api/v1/geo/inversa":
            return _FakeHttpResponse(200, {"colonia": None, "ageb": None})
        if parsed.path == "/api/v1/reportes/radio":
            return _FakeHttpResponse(
                200,
                {
                    "datos": list(reportes_api),
                    "meta": {"pagina": 1, "por_pagina": 100, "total": len(reportes_api)},
                },
            )
        raise AssertionError(f"Ruta inesperada: {req.full_url}")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    async def ejecutar() -> None:
        db = DatabaseManager(str(tmp_path / "monitor_e07.db"))
        db.inicializar_bd()
        # Dos zonas superpuestas del mismo chat -> solo debe recibir 1 mensaje por folio nuevo
        db.crear_suscripcion("777", 22.1515, -100.9763, 500, colonia="Centro Histórico")
        db.crear_suscripcion("777", 22.1518, -100.9760, 1000, colonia="Centro Ampliado")

        bot_mock = MagicMock()
        bot_mock.send_message = AsyncMock()
        client = E01ApiClient("http://localhost:8000")

        # 1. Primera pasada: inicializa baseline sin mandar el histórico VS-HIST000001
        enviadas_1 = await revisar_nuevos_reportes_suscripciones(bot_mock, db, client)
        assert enviadas_1 == 0
        assert bot_mock.send_message.await_count == 0

        # 2. Llegan un reporte nuevo validado desde Portal Web (RVE) y uno VFS (que nunca debe enviarse)
        ts_nuevo = int(datetime.now(timezone.utc).timestamp()) + 120
        reportes_api.insert(
            0,
            {
                "folio": "VS-WEBNEW0001",
                "tipo": "RVE",
                "fecha_hecho": "2026-12-06 18:15:00",
                "publicado_ts": ts_nuevo,
                "estado": "validado",
                "lat": 22.152,
                "lon": -100.976,
            },
        )
        reportes_api.insert(
            0,
            {
                "folio": "VS-VFSNO00001",
                "tipo": "VFS",
                "fecha_hecho": "2026-12-06 18:20:00",
                "publicado_ts": ts_nuevo,
                "estado": "validado",
                "lat": 22.152,
                "lon": -100.976,
            },
        )

        enviadas_2 = await revisar_nuevos_reportes_suscripciones(bot_mock, db, client)
        assert enviadas_2 == 1
        assert bot_mock.send_message.await_count == 1
        kwargs = bot_mock.send_message.await_args.kwargs
        assert kwargs["chat_id"] == 777
        assert "VS-WEBNEW0001" in kwargs["text"]
        assert "Robo de vehículo" in kwargs["text"]
        assert "VFS" not in kwargs["text"]

        # 3. Siguiente pasada sin cambios -> 0 alertas duplicadas
        bot_mock.send_message.reset_mock()
        enviadas_3 = await revisar_nuevos_reportes_suscripciones(bot_mock, db, client)
        assert enviadas_3 == 0
        assert bot_mock.send_message.await_count == 0

    asyncio.run(ejecutar())


def test_suscripcion_nueva_inicializa_baseline_y_notifica_al_validar(
    tmp_path: Path, monkeypatch
) -> None:
    """Al suscribirse con /alertas y E01 online, el baseline queda listo para el próximo validado."""
    reportes_api: list[dict] = [
        {
            "folio": "VS-PREV000001",
            "tipo": "DAN",
            "fecha_hecho": "2026-12-01 10:00:00",
            "estado": "validado",
            "lat": 22.152,
            "lon": -100.976,
        }
    ]

    def fake_urlopen(req: urllib.request.Request, timeout: float = 5.0):
        parsed = urlparse(req.full_url)
        if parsed.path == "/api/v1/geo/inversa":
            return _FakeHttpResponse(200, {"colonia": {"id": 73, "nombre": "CENTRO"}, "ageb": None})
        return _FakeHttpResponse(
            200,
            {"datos": list(reportes_api), "meta": {"pagina": 1, "por_pagina": 100, "total": len(reportes_api)}},
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    async def ejecutar() -> None:
        db = DatabaseManager(str(tmp_path / "sub_baseline.db"))
        db.inicializar_bd()
        client = E01ApiClient("http://localhost:8000")
        conv = construir_conversation_handler_alertas(db, api_client=client)
        bot_mock = MagicMock()
        bot_mock.send_message = AsyncMock()
        ctx = _crear_ctx(bot=bot_mock)

        await conv.entry_points[0].callback(_upd_msg("/alertas", chat_id=888), ctx)
        await conv.states[ALERTA_ESPERANDO_UBICACION][1].callback(_upd_cb("alerta_ubic_manual", chat_id=888), ctx)
        await conv.states[ALERTA_SELECCIONANDO_COLONIA][1].callback(_upd_cb("alerta_col_col_01", chat_id=888), ctx)
        await conv.states[ALERTA_ESPERANDO_RADIO][0].callback(_upd_cb("alerta_radio_500", chat_id=888), ctx)

        subs = db.listar_todas_suscripciones()
        assert len(subs) == 1 and subs[0]["baseline_inicializado"] == 1
        assert "VS-PREV000001" in db.obtener_folios_notificados(subs[0]["id"])

        # Llega un reporte nuevo validado en la zona -> primera corrida del monitor ya notifica!
        ts_nuevo = int(datetime.now(timezone.utc).timestamp()) + 120
        reportes_api.insert(
            0,
            {
                "folio": "VS-NEWVAL0009",
                "tipo": "RCH",
                "fecha_hecho": "2026-12-06 19:00:00",
                "publicado_ts": ts_nuevo,
                "estado": "validado",
                "lat": 22.152,
                "lon": -100.976,
            },
        )
        enviadas = await revisar_nuevos_reportes_suscripciones(bot_mock, db, client)
        assert enviadas == 1
        assert "VS-NEWVAL0009" in bot_mock.send_message.await_args.kwargs["text"]

    asyncio.run(ejecutar())


def test_monitor_automatico_notifica_reporte_en_misma_colonia_fuera_de_radio(
    tmp_path: Path, monkeypatch
) -> None:
    """Al suscribirse a una colonia, un reporte validado en ese polígono E05 notifica aunque supere los 250 m."""
    reportes_colonia: list[dict] = [
        {
            "folio": "VS-COLHIST01",
            "tipo": "RTR",
            "fecha_hecho": "2026-11-25 09:00:00",
            "estado": "validado",
            "lat": 22.164,
            "lon": -100.985,
        }
    ]

    def fake_urlopen(req: urllib.request.Request, timeout: float = 5.0):
        parsed = urlparse(req.full_url)
        qs = parse_qs(parsed.query)
        if parsed.path == "/api/v1/geo/inversa":
            return _FakeHttpResponse(200, {"colonia": {"id": 534, "nombre": "SANTIAGO"}, "ageb": None})
        if parsed.path == "/api/v1/reportes/radio":
            # Radio 250 m vacío: el incidente ocurrió a 450 m pero dentro de la misma colonia 534
            return _FakeHttpResponse(200, {"datos": [], "meta": {"pagina": 1, "por_pagina": 100, "total": 0}})
        if parsed.path == "/api/v1/reportes":
            assert qs["colonia"] == ["534"]
            return _FakeHttpResponse(
                200,
                {
                    "datos": list(reportes_colonia),
                    "meta": {"pagina": 1, "por_pagina": 100, "total": len(reportes_colonia)},
                },
            )
        raise AssertionError(f"Ruta inesperada: {req.full_url}")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    async def ejecutar() -> None:
        db = DatabaseManager(str(tmp_path / "colonia_e05.db"))
        db.inicializar_bd()
        client = E01ApiClient("http://localhost:8000")
        conv = construir_conversation_handler_alertas(db, api_client=client)
        bot_mock = MagicMock()
        bot_mock.send_message = AsyncMock()
        ctx = _crear_ctx(bot=bot_mock)

        # Usuario se suscribe a una colonia con radio mínimo (250 m)
        await conv.entry_points[0].callback(_upd_msg("/alertas", chat_id=909), ctx)
        await conv.states[ALERTA_ESPERANDO_UBICACION][1].callback(_upd_cb("alerta_ubic_manual", chat_id=909), ctx)
        await conv.states[ALERTA_SELECCIONANDO_COLONIA][1].callback(_upd_cb("alerta_col_col_01", chat_id=909), ctx)
        await conv.states[ALERTA_ESPERANDO_RADIO][0].callback(_upd_cb("alerta_radio_250", chat_id=909), ctx)

        subs = db.listar_todas_suscripciones()
        assert len(subs) == 1
        assert subs[0]["colonia_id_e05"] == 534
        assert subs[0]["baseline_inicializado"] == 1
        assert "VS-COLHIST01" in db.obtener_folios_notificados(subs[0]["id"])

        # Se valida un nuevo reporte dentro del polígono 534 fuera de los 250 m
        ts_nuevo = int(datetime.now(timezone.utc).timestamp()) + 120
        reportes_colonia.insert(
            0,
            {
                "folio": "VS-COLNEW534",
                "tipo": "FRA",
                "fecha_hecho": "2026-12-06 20:10:00",
                "publicado_ts": ts_nuevo,
                "estado": "validado",
                "lat": None,
                "lon": None,
            },
        )
        enviadas = await revisar_nuevos_reportes_suscripciones(bot_mock, db, client)
        assert enviadas == 1
        assert bot_mock.send_message.await_count == 1
        kwargs = bot_mock.send_message.await_args.kwargs
        assert kwargs["chat_id"] == 909
        assert "VS-COLNEW534" in kwargs["text"]
        assert "FRA" in kwargs["text"]

        # Sin duplicados en la siguiente corrida
        bot_mock.send_message.reset_mock()
        assert await revisar_nuevos_reportes_suscripciones(bot_mock, db, client) == 0

    asyncio.run(ejecutar())


def test_doble_clic_envio_reporte_telegram_no_duplica_insercion(tmp_path: Path) -> None:
    """Si el usuario pulsa dos veces seguidas 'Enviar reporte', solo se inserta 1 registro."""

    async def ejecutar() -> None:
        db = DatabaseManager(str(tmp_path / "no_dup.db"))
        db.inicializar_bd()
        conv_rep = construir_conversation_handler(db)
        ctx = _crear_ctx()

        await conv_rep.entry_points[0].callback(_upd_msg("/reportar", user_id=4001, chat_id=4001), ctx)
        loc = SimpleNamespace(latitude=22.1516, longitude=-100.9762)
        await conv_rep.states[ESPERANDO_UBICACION][0].callback(
            _upd_msg(location=loc, user_id=4001, chat_id=4001), ctx
        )
        await conv_rep.states[CONFIRMANDO_COLONIA][0].callback(
            _upd_cb("col_confirmar", user_id=4001, chat_id=4001), ctx
        )
        await conv_rep.states[ESPERANDO_DESCRIPCION][0].callback(
            _upd_msg("Robo de bicicleta en la plaza principal durante la tarde", user_id=4001, chat_id=4001),
            ctx,
        )
        await conv_rep.states[CONFIRMANDO_CATEGORIA][0].callback(
            _upd_cb("cat_confirmar", user_id=4001, chat_id=4001), ctx
        )
        await conv_rep.states[ESPERANDO_FECHA_HORA][0].callback(
            _upd_cb("fecha_ahora", user_id=4001, chat_id=4001), ctx
        )

        # Dos pulsaciones consecutivas del botón rep_enviar sobre la misma sesión
        await conv_rep.states[CONFIRMANDO_RESUMEN][0].callback(
            _upd_cb("rep_enviar", user_id=4001, chat_id=4001), ctx
        )
        await conv_rep.states[CONFIRMANDO_RESUMEN][0].callback(
            _upd_cb("rep_enviar", user_id=4001, chat_id=4001), ctx
        )

        with db._conectar() as conn:
            total = conn.execute("SELECT COUNT(*) FROM reportes;").fetchone()[0]
        assert total == 1

    asyncio.run(ejecutar())


def test_alerta_telegram_incluye_resumen_automatico_sin_pii(tmp_path: Path, monkeypatch) -> None:
    """Las alertas automáticas E07 incluyen un resumen breve por categoría/descripción y omiten PII."""
    reportes_api: list[dict] = []

    def fake_urlopen(req: urllib.request.Request, timeout: float = 5.0):
        parsed = urlparse(req.full_url)
        if parsed.path == "/api/v1/geo/inversa":
            return _FakeHttpResponse(200, {"colonia": {"id": 534, "nombre": "SANTIAGO"}, "ageb": None})
        return _FakeHttpResponse(
            200,
            {"datos": list(reportes_api), "meta": {"pagina": 1, "por_pagina": 100, "total": len(reportes_api)}},
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    async def ejecutar() -> None:
        db = DatabaseManager(str(tmp_path / "resumen_alerta.db"))
        db.inicializar_bd()
        sub = db.crear_suscripcion("955", 22.1618, -100.9802, 500, colonia="Barrio de Santiago", colonia_id_e05=534)
        db.marcar_baseline_suscripcion(sub["id"], [])

        # Caso 1: E01 entrega resumen ya redactado
        ts_nuevo = int(datetime.now(timezone.utc).timestamp()) + 120
        reportes_api.append(
            {
                "folio": "VS-RESAPI0001",
                "tipo": "RAP",
                "tipo_nombre": "Robo de autopartes",
                "resumen": "Robo de autopartes: avistamiento de sospechoso vulnerando vehículo estacionado.",
                "fecha_hecho": "2026-12-06 21:15:00",
                "publicado_ts": ts_nuevo,
                "estado": "validado",
                "lat": 22.162,
                "lon": -100.980,
            }
        )
        # Caso 2: descripción con datos sensibles y Markdown especial redactada localmente
        reportes_api.append(
            {
                "folio": "VS-RESLOC0002",
                "tipo": "RTR",
                "tipo_nombre": "Robo a transeúnte",
                "descripcion": "Asalto cerca de esquina_norte; contactar al 4441234567 o juan@ejemplo.mx placas UWA-123-B.",
                "fecha_hecho": "2026-12-06 21:16:00",
                "publicado_ts": ts_nuevo + 10,
                "estado": "validado",
                "lat": 22.162,
                "lon": -100.980,
            }
        )

        bot_mock = MagicMock()
        bot_mock.send_message = AsyncMock()
        client = E01ApiClient("http://localhost:8000")

        enviadas = await revisar_nuevos_reportes_suscripciones(bot_mock, db, client)
        assert enviadas == 2
        textos = [c.kwargs["text"] for c in bot_mock.send_message.await_args_list]
        assert any("• *Resumen:* Robo de autopartes: avistamiento de sospechoso vulnerando vehículo estacionado." in t for t in textos)
        t2 = next(t for t in textos if "VS-RESLOC0002" in t)
        assert "• *Resumen:*" in t2
        assert "4441234567" not in t2 and "juan@ejemplo.mx" not in t2 and "UWA-123-B" not in t2
        assert "esquina\\_norte" in t2  # Markdown escapado de forma segura

    asyncio.run(ejecutar())


def test_suscripcion_unica_por_colonia_warning_y_editar_perimetro_en_misalertas(
    tmp_path: Path,
) -> None:
    """Impide duplicar colonia (muestra warning para modificar perímetro) y permite editar desde /misalertas."""

    async def ejecutar() -> None:
        db = DatabaseManager(str(tmp_path / "unicidad_alertas.db"))
        db.inicializar_bd()
        client_off = E01ApiClient("")
        conv = construir_conversation_handler_alertas(db, api_client=client_off)
        h_mis = obtener_handler_mis_alertas(db)
        h_edit, h_setradio, h_volver = obtener_handlers_editar_perimetro(db, api_client=client_off)
        ctx = _crear_ctx()

        # 1. Primera suscripción a col_01 (Centro Histórico) con 250 m
        await conv.entry_points[0].callback(_upd_msg("/alertas", chat_id=501), ctx)
        await conv.states[ALERTA_ESPERANDO_UBICACION][1].callback(_upd_cb("alerta_ubic_manual", chat_id=501), ctx)
        estado = await conv.states[ALERTA_SELECCIONANDO_COLONIA][1].callback(
            _upd_cb("alerta_col_col_01", chat_id=501), ctx
        )
        assert estado == ALERTA_ESPERANDO_RADIO
        estado = await conv.states[ALERTA_ESPERANDO_RADIO][0].callback(
            _upd_cb("alerta_radio_250", chat_id=501), ctx
        )
        assert estado == ConversationHandler.END
        assert len(db.listar_suscripciones("501")) == 1
        assert db.listar_suscripciones("501")[0]["radio_m"] == 250

        # 2. Intentar suscribirse de nuevo a la MISMA colonia -> warning y pregunta si modifica perímetro
        await conv.entry_points[0].callback(_upd_msg("/alertas", chat_id=501), ctx)
        await conv.states[ALERTA_ESPERANDO_UBICACION][1].callback(_upd_cb("alerta_ubic_manual", chat_id=501), ctx)
        upd_dup = _upd_cb("alerta_col_col_01", chat_id=501)
        estado = await conv.states[ALERTA_SELECCIONANDO_COLONIA][1].callback(upd_dup, ctx)
        assert estado == ALERTA_CONFIRMANDO_MOD_RADIO
        txt_warn = upd_dup.callback_query.edit_message_text.call_args[0][0]
        assert "Ya estás suscrito a la colonia" in txt_warn
        assert "modificar su perímetro" in txt_warn

        # 2a. El usuario elige "No, conservar" -> sigue con 1 sola suscripción en 250 m
        upd_no = _upd_cb("alerta_mod_no", chat_id=501)
        estado = await conv.states[ALERTA_CONFIRMANDO_MOD_RADIO][0].callback(upd_no, ctx)
        assert estado == ConversationHandler.END
        assert len(db.listar_suscripciones("501")) == 1
        assert db.listar_suscripciones("501")[0]["radio_m"] == 250

        # 3. Intentar de nuevo por GPS en la misma colonia y responder "Sí, modificar perímetro" -> 1000 m
        await conv.entry_points[0].callback(_upd_msg("/alertas", chat_id=501), ctx)
        pin_centro = SimpleNamespace(latitude=22.1515, longitude=-100.9763)
        upd_gps_dup = _upd_msg(location=pin_centro, chat_id=501)
        estado = await conv.states[ALERTA_ESPERANDO_UBICACION][0].callback(upd_gps_dup, ctx)
        assert estado == ALERTA_CONFIRMANDO_MOD_RADIO

        upd_si = _upd_cb("alerta_mod_si", chat_id=501)
        estado = await conv.states[ALERTA_CONFIRMANDO_MOD_RADIO][0].callback(upd_si, ctx)
        assert estado == ALERTA_ESPERANDO_RADIO

        upd_nuevo_r = _upd_cb("alerta_radio_1000", chat_id=501)
        estado = await conv.states[ALERTA_ESPERANDO_RADIO][0].callback(upd_nuevo_r, ctx)
        assert estado == ConversationHandler.END
        subs = db.listar_suscripciones("501")
        assert len(subs) == 1  # Nunca se duplicó
        assert subs[0]["radio_m"] == 1000
        assert "Perímetro actualizado" in upd_nuevo_r.callback_query.edit_message_text.call_args[0][0]

        # 4. /misalertas incluye botón interactivo para modificar el perímetro
        upd_mis = _upd_msg("/misalertas", chat_id=501)
        await h_mis.callback(upd_mis, ctx)
        markup_mis = upd_mis.message.reply_text.call_args.kwargs["reply_markup"]
        cb_datas = [b.callback_data for fila in markup_mis.inline_keyboard for b in fila]
        assert "misalertas_edit_1" in cb_datas

        # 4a. Otro chat (999) NO puede editar la suscripción #1 del chat 501
        upd_ajeno = _upd_cb("misalertas_setradio_1_500", user_id=999, chat_id=999)
        await h_setradio.callback(upd_ajeno, ctx)
        assert db.listar_suscripciones("501")[0]["radio_m"] == 1000

        # 4b. Chat 501 abre editor desde /misalertas, cambia a 500 m y vuelve a la lista
        upd_open = _upd_cb("misalertas_edit_1", chat_id=501)
        await h_edit.callback(upd_open, ctx)
        assert "Modificar perímetro" in upd_open.callback_query.edit_message_text.call_args[0][0]

        upd_set = _upd_cb("misalertas_setradio_1_500", chat_id=501)
        await h_setradio.callback(upd_set, ctx)
        assert db.listar_suscripciones("501")[0]["radio_m"] == 500
        assert "500 metros" in upd_set.callback_query.edit_message_text.call_args[0][0]

        upd_back = _upd_cb("misalertas_volver", chat_id=501)
        await h_volver.callback(upd_back, ctx)
        assert "Perímetro: *500 m*" in upd_back.callback_query.edit_message_text.call_args[0][0]

    asyncio.run(ejecutar())


def test_deduplicacion_automatica_suscripciones_preexistentes(tmp_path: Path) -> None:
    """Al inicializar BD, fusiona suscripciones duplicadas previas de la misma colonia conservando historial."""
    db_file = tmp_path / "dup_legacy.db"
    db = DatabaseManager(str(db_file))
    db.inicializar_bd()
    with db._conectar() as conn:
        conn.execute(
            "INSERT INTO suscripciones (chat_id, lat, lon, radio_m, colonia, colonia_id_e05, creada_en, baseline_inicializado) "
            "VALUES ('148', 22.1618, -100.9802, 250, 'Barrio de Santiago', 534, '2026-12-06T20:00:00-06:00', 1);"
        )
        conn.execute(
            "INSERT INTO suscripciones (chat_id, lat, lon, radio_m, colonia, colonia_id_e05, creada_en, baseline_inicializado) "
            "VALUES ('148', 22.1618, -100.9802, 1000, 'Barrio de Santiago', 534, '2026-12-06T21:00:00-06:00', 1);"
        )
        conn.execute(
            "INSERT INTO alertas_enviadas (suscripcion_id, folio, enviada_en) VALUES (1, 'VS-AAA0000001', '2026-12-06T20:01:00-06:00');"
        )
        conn.execute(
            "INSERT INTO alertas_enviadas (suscripcion_id, folio, enviada_en) VALUES (2, 'VS-BBB0000002', '2026-12-06T21:01:00-06:00');"
        )
        conn.commit()

    db.inicializar_bd()
    subs = db.listar_suscripciones("148")
    assert len(subs) == 1
    assert subs[0]["radio_m"] == 1000
    folios = db.obtener_folios_notificados(subs[0]["id"])
    assert {"VS-AAA0000001", "VS-BBB0000002"}.issubset(folios)


def test_filtro_estricto_timestamp_bloquea_historicos_incluso_sin_baseline(
    tmp_path: Path, monkeypatch
) -> None:
    """Incluso con alertas_enviadas vacío y zonas horarias UTC vs -06:00, solo notifica reportes con timestamp > creada_en."""
    ahora_utc = datetime.now(timezone.utc).replace(microsecond=0)
    ahora_ts = int(ahora_utc.timestamp())

    reportes_api: list[dict] = [
        # 1. Histórico viejo (hace 3 días)
        {
            "folio": "VS-OLD0000001",
            "tipo": "RTR",
            "fecha_hecho": (ahora_utc - timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S"),
            "publicado_ts": ahora_ts - 3 * 86400,
            "estado": "validado",
            "lat": 22.162,
            "lon": -100.980,
        },
        # 2. Histórico en formato UTC Z 5 segundos antes del registro
        {
            "folio": "VS-OLDUTC0002",
            "tipo": "RVE",
            "fecha_hecho": "2026-12-01 12:00:00",
            "publicado_en": (ahora_utc - timedelta(seconds=5)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "estado": "validado",
            "lat": 22.162,
            "lon": -100.980,
        },
        # 3. Exactamente igual al segundo de registro (NO es superior -> NO debe enviarse)
        {
            "folio": "VS-EQUAL00003",
            "tipo": "DAN",
            "fecha_hecho": "2026-12-01 12:00:00",
            "publicado_ts": ahora_ts,
            "estado": "validado",
            "lat": 22.162,
            "lon": -100.980,
        },
        # 4. Sin marca de tiempo válida -> bloqueado por seguridad
        {
            "folio": "VS-NOTIME0004",
            "tipo": "SOS",
            "estado": "validado",
            "lat": 22.162,
            "lon": -100.980,
        },
        # 5. Genuinamente posterior (+30s en UTC Z) aunque fecha_hecho haya sido 30 min antes -> SÍ notifica
        {
            "folio": "VS-POSTNEW005",
            "tipo": "RAP",
            "tipo_nombre": "Robo de autopartes",
            "resumen": "Robo de autopartes: incidente reciente validado tras suscripción.",
            "fecha_hecho": (ahora_utc - timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M:%S"),
            "publicado_en": (ahora_utc + timedelta(seconds=30)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "estado": "validado",
            "lat": 22.162,
            "lon": -100.980,
        },
    ]

    def fake_urlopen(req: urllib.request.Request, timeout: float = 5.0):
        parsed = urlparse(req.full_url)
        if parsed.path == "/api/v1/geo/inversa":
            return _FakeHttpResponse(200, {"colonia": {"id": 534, "nombre": "SANTIAGO"}, "ageb": None})
        return _FakeHttpResponse(
            200,
            {"datos": list(reportes_api), "meta": {"pagina": 1, "por_pagina": 100, "total": len(reportes_api)}},
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    async def ejecutar() -> None:
        db = DatabaseManager(str(tmp_path / "strict_ts.db"))
        db.inicializar_bd()
        # Simular suscripción recién creada en servidor con baseline vacío (sin ningún folio sellado)
        tz_slp = timezone(timedelta(hours=-6))
        creada_iso = ahora_utc.astimezone(tz_slp).isoformat(timespec="seconds")
        with db._conectar() as conn:
            conn.execute(
                "INSERT INTO suscripciones (chat_id, lat, lon, radio_m, colonia, colonia_id_e05, creada_en, baseline_inicializado) "
                "VALUES ('991', 22.1618, -100.9802, 500, 'Barrio de Santiago', 534, ?, 1);",
                (creada_iso,),
            )
            conn.commit()

        bot_mock = MagicMock()
        bot_mock.send_message = AsyncMock()
        client = E01ApiClient("http://localhost:8000")

        enviadas = await revisar_nuevos_reportes_suscripciones(bot_mock, db, client)
        assert enviadas == 1
        assert bot_mock.send_message.await_count == 1
        txt = bot_mock.send_message.await_args.kwargs["text"]
        assert "VS-POSTNEW005" in txt
        for bloqueado in ("VS-OLD0000001", "VS-OLDUTC0002", "VS-EQUAL00003", "VS-NOTIME0004"):
            assert bloqueado not in txt

        # Segunda pasada: 0 duplicados
        bot_mock.send_message.reset_mock()
        assert await revisar_nuevos_reportes_suscripciones(bot_mock, db, client) == 0

    asyncio.run(ejecutar())


def test_primer_arranque_servidor_bloquea_semillas_e_historicos_con_bd_migrada(
    tmp_path: Path, monkeypatch
) -> None:
    """Simula migración a servidor Ubuntu nuevo: suscripción de ayer + seed.sql recién importado hoy -> 0 spam."""
    ahora_utc = datetime.now(timezone.utc).replace(microsecond=0)
    arranque_ts = float(int(ahora_utc.timestamp()))
    ayer_iso = (ahora_utc - timedelta(days=1)).astimezone(timezone(timedelta(hours=-6))).isoformat(timespec="seconds")

    reportes_api: list[dict] = [
        # 1. Fila semilla recién importada hoy por seed.sql (incluso si su timestamp fuera posterior a ayer)
        {
            "folio": "VS-0000000042",
            "tipo": "RTR",
            "fecha_hecho": (ahora_utc - timedelta(days=20)).strftime("%Y-%m-%d %H:%M:%S"),
            "publicado_ts": int(arranque_ts) + 60,  # aunque tuviera timestamp futuro, es semilla -> bloqueada
            "es_semilla": True,
            "estado": "validado",
            "lat": 22.162,
            "lon": -100.980,
        },
        # 2. Fila semilla sin flag es_semilla (API vieja) -> detectada por patrón VS-0000000XXX -> bloqueada
        {
            "folio": "VS-0000000099",
            "tipo": "RVE",
            "fecha_hecho": (ahora_utc - timedelta(days=10)).strftime("%Y-%m-%d %H:%M:%S"),
            "publicado_ts": int(arranque_ts) + 60,
            "estado": "validado",
            "lat": 22.162,
            "lon": -100.980,
        },
        # 3. Reporte real previo al arranque del servidor (validado hace 2 horas, posterior a ayer pero anterior al boot)
        {
            "folio": "VS-PREBOOT123",
            "tipo": "RAP",
            "fecha_hecho": (ahora_utc - timedelta(hours=3)).strftime("%Y-%m-%d %H:%M:%S"),
            "publicado_ts": int(arranque_ts) - 7200,
            "es_semilla": False,
            "estado": "validado",
            "lat": 22.162,
            "lon": -100.980,
        },
    ]

    def fake_urlopen(req: urllib.request.Request, timeout: float = 5.0):
        parsed = urlparse(req.full_url)
        if parsed.path == "/api/v1/geo/inversa":
            return _FakeHttpResponse(200, {"colonia": {"id": 534, "nombre": "SANTIAGO"}, "ageb": None})
        return _FakeHttpResponse(
            200,
            {"datos": list(reportes_api), "meta": {"pagina": 1, "por_pagina": 100, "total": len(reportes_api)}},
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    async def ejecutar() -> None:
        db = DatabaseManager(str(tmp_path / "migrated_server.db"))
        db.inicializar_bd()
        # Suscripción migrada desde Windows (ayer) con baseline_inicializado=1 pero alertas_enviadas vacío para los nuevos seed
        with db._conectar() as conn:
            conn.execute(
                "INSERT INTO suscripciones (chat_id, lat, lon, radio_m, colonia, colonia_id_e05, creada_en, baseline_inicializado) "
                "VALUES ('148', 22.1618, -100.9802, 1000, 'Barrio de Santiago', 534, ?, 1);",
                (ayer_iso,),
            )
            conn.commit()

        bot_mock = MagicMock()
        bot_mock.send_message = AsyncMock()
        client = E01ApiClient("http://localhost:8000")

        # Incluso SIN ejecutar el warmup inicial (simulando que Apache tardó en arrancar),
        # corte_minimo_ts + filtro de semilla garantizan 0 envíos históricos
        enviadas_0 = await revisar_nuevos_reportes_suscripciones(
            bot_mock, db, client, corte_minimo_ts=arranque_ts
        )
        assert enviadas_0 == 0
        assert bot_mock.send_message.await_count == 0

        # Ahora llega un reporte ciudadano REAL validado después del arranque del servidor
        reportes_api.insert(
            0,
            {
                "folio": "VS-LIVE998877",
                "tipo": "RCH",
                "tipo_nombre": "Robo a casa habitación",
                "resumen": "Robo a casa habitación: reporte ciudadano validado tras el arranque.",
                "fecha_hecho": ahora_utc.strftime("%Y-%m-%d %H:%M:%S"),
                "publicado_ts": int(arranque_ts) + 30,
                "es_semilla": False,
                "estado": "validado",
                "lat": 22.162,
                "lon": -100.980,
            },
        )
        enviadas_1 = await revisar_nuevos_reportes_suscripciones(
            bot_mock, db, client, corte_minimo_ts=arranque_ts
        )
        assert enviadas_1 == 1
        assert "VS-LIVE998877" in bot_mock.send_message.await_args.kwargs["text"]

    asyncio.run(ejecutar())
