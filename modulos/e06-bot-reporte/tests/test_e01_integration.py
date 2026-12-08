"""Pruebas de integración E06 <-> API REST v1 de E01 (contrato vigiaslp.zip)."""

from __future__ import annotations

import asyncio
import io
import json
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from urllib.parse import parse_qs, urlparse

from telegram.ext import ConversationHandler

from database.api_adapter import E01ApiClient, serializar_a_contrato_e01_rest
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


class _FakeHttpResponse:
    """Simula el objeto respuesta devuelto por urllib.request.urlopen."""

    def __init__(self, status: int, payload: dict) -> None:
        self.status = status
        self._raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> "_FakeHttpResponse":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None


def _crear_simulador_e01():
    """Simula exactamente los endpoints de vigiaslp.zip (api/v1/index.php + src/reportes.php)."""
    almacen: list[dict] = []
    online = {"activo": True}

    def fake_urlopen(req: urllib.request.Request, timeout: float = 5.0):
        if not online["activo"]:
            raise urllib.error.URLError("Connection refused")

        parsed = urlparse(req.full_url)
        ruta = parsed.path
        qs = parse_qs(parsed.query)
        metodo = req.get_method()

        if metodo == "GET" and ruta == "/api/v1/health":
            return _FakeHttpResponse(200, {"estado": "ok"})

        if metodo == "GET" and ruta == "/api/v1/catalogos/tipos-delito":
            return _FakeHttpResponse(
                200,
                {
                    "datos": [
                        {
                            "clave": "RTR",
                            "nombre": "Robo a transeúnte (incluye celular)",
                            "publicacion": "punto",
                        },
                        {
                            "clave": "VFS",
                            "nombre": "Violencia familiar o sexual",
                            "publicacion": "no",
                        },
                    ],
                    "meta": {"pagina": 1, "por_pagina": 100, "total": 2},
                },
            )

        if metodo == "GET" and ruta == "/api/v1/geo/inversa":
            return _FakeHttpResponse(
                200,
                {
                    "colonia": {"id": 1, "nombre": "Colonia de prueba Poniente"},
                    "ageb": {"id": 1, "clave": "PRUEBA-1"},
                },
            )

        if metodo == "GET" and ruta == "/api/v1/reportes":
            pagina = int(qs.get("pagina", ["1"])[0])
            por_pagina = int(qs.get("por_pagina", ["20"])[0])
            inicio = (pagina - 1) * por_pagina
            return _FakeHttpResponse(
                200,
                {
                    "datos": almacen[inicio : inicio + por_pagina],
                    "meta": {
                        "pagina": pagina,
                        "por_pagina": por_pagina,
                        "total": len(almacen),
                    },
                },
            )

        if metodo == "POST" and ruta == "/api/v1/reportes":
            assert req.data is not None
            body = json.loads(req.data.decode("utf-8"))

            if body.get("tipo") == "VFS":
                return _FakeHttpResponse(
                    200,
                    {
                        "registrado": False,
                        "mensaje": (
                            "Este caso no se registra en el mapa. Busca atención "
                            "especializada; en una emergencia llama al 911."
                        ),
                        "aviso": "Emergencias: 911.",
                    },
                )

            assert body["canal"] in ("web", "telegram")
            assert 22.00 <= float(body["lat"]) <= 22.30
            assert -101.15 <= float(body["lon"]) <= -100.80
            assert len(body["fecha_hecho"]) == 19 and body["fecha_hecho"][10] == " "

            folio_e01 = f"VS-{len(almacen) + 1:010X}"
            almacen.append(
                {
                    "folio": folio_e01,
                    "tipo": body["tipo"],
                    "fecha_hecho": body["fecha_hecho"],
                    "estado": "validado",
                    "lat": round(float(body["lat"]), 3),
                    "lon": round(float(body["lon"]), 3),
                }
            )
            return _FakeHttpResponse(
                201,
                {
                    "registrado": True,
                    "folio": folio_e01,
                    "estado": "pendiente",
                    "aviso": "Emergencias: 911.",
                },
            )

        raise urllib.error.HTTPError(
            req.full_url,
            404,
            "Not Found",
            hdrs=None,  # type: ignore[arg-type]
            fp=io.BytesIO(b'{"error":{"codigo":"no_encontrado","mensaje":"No encontrado"}}'),
        )

    return fake_urlopen, almacen, online


def test_contrato_rest_e01_y_sincronizacion_batch(tmp_path: Path, monkeypatch) -> None:
    """Valida serialización exacta a POST /api/v1/reportes, VFS y sync batch."""
    fake_urlopen, almacen, _ = _crear_simulador_e01()
    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    client = E01ApiClient("http://localhost:8000")
    assert client.verificar_salud() is True
    assert len(client.obtener_catalogo_delitos()) == 2
    geo = client.geocodificacion_inversa(22.15, -100.99)
    assert geo is not None and geo["ageb"]["clave"] == "PRUEBA-1"

    db = DatabaseManager(str(tmp_path / "sync.db"))
    db.inicializar_bd()

    reg_rtr = db.insertar_reporte(
        {
            "user_hash": "a" * 64,
            "categoria_clave": "RTR",
            "categoria_nombre": "Robo a transeúnte (incluye celular)",
            "descripcion": "Dato sintético de prueba E01",
            "latitud": 22.151234,
            "longitud": -100.971234,
            "colonia": "Centro Histórico",
            "precision_ubicacion": "gps_exacta",
            "fecha_incidente": "2026-11-01T10:00:00-06:00",
            "publicable_mapa": True,
        }
    )
    rest_payload = serializar_a_contrato_e01_rest(reg_rtr)
    assert rest_payload["fecha_hecho"] == "2026-11-01 10:00:00"
    assert rest_payload["tipo"] == "RTR"
    assert rest_payload["canal"] == "telegram"

    reg_vfs = db.insertar_reporte(
        {
            "user_hash": "b" * 64,
            "categoria_clave": "VFS",
            "categoria_nombre": "Violencia familiar o sexual",
            "descripcion": "Caso confidencial sintético",
            "latitud": 22.15,
            "longitud": -100.97,
            "colonia": "Centro Histórico",
            "precision_ubicacion": "gps_exacta",
            "fecha_incidente": "2026-11-01T10:05:00-06:00",
            "publicable_mapa": False,
        }
    )

    sincronizados = client.sincronizar_pendientes(db)
    assert sincronizados == 2
    assert len(almacen) == 1  # VFS no se guarda en E01

    rtr_actualizado = db.buscar_por_folio(reg_rtr["folio"])
    assert rtr_actualizado is not None
    assert rtr_actualizado["sincronizado_e01"] == 1
    assert rtr_actualizado["folio_e01"] == "VS-0000000001"
    assert db.buscar_por_folio("VS-0000000001") is not None

    vfs_actualizado = db.buscar_por_folio(reg_vfs["folio"])
    assert vfs_actualizado is not None
    assert vfs_actualizado["sincronizado_e01"] == 1
    assert vfs_actualizado["estado"] == "orientado_vfs"


def test_flujo_telegram_con_e01_activo_y_fallback_offline(
    tmp_path: Path, monkeypatch
) -> None:
    """Prueba flujo conversacional completo conectado a E01 y fallback cuando está apagado."""
    fake_urlopen, _, online = _crear_simulador_e01()
    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    def _ctx():
        c = MagicMock()
        c.user_data = {}
        c.args = []
        return c

    def _msg(texto=None, location=None, user_id=777001):
        m = MagicMock()
        m.text = texto
        m.location = location
        m.reply_text = AsyncMock()
        return SimpleNamespace(
            message=m,
            effective_message=m,
            effective_user=SimpleNamespace(id=user_id),
            callback_query=None,
        )

    def _cb(data, user_id=777001):
        m = MagicMock()
        m.reply_text = AsyncMock()
        q = MagicMock()
        q.data = data
        q.message = m
        q.answer = AsyncMock()
        q.edit_message_text = AsyncMock()
        return SimpleNamespace(
            message=None,
            effective_message=m,
            effective_user=SimpleNamespace(id=user_id),
            callback_query=q,
        )

    async def ejecutar() -> None:
        client = E01ApiClient("http://localhost:8000")
        db = DatabaseManager(str(tmp_path / "e2e.db"))
        db.inicializar_bd()
        conv = construir_conversation_handler(db, api_client=client)
        ctx = _ctx()

        await conv.entry_points[0].callback(_msg("/reportar"), ctx)
        loc = SimpleNamespace(latitude=22.1515, longitude=-100.9763)
        await conv.states[ESPERANDO_UBICACION][0].callback(_msg(location=loc), ctx)
        await conv.states[CONFIRMANDO_COLONIA][0].callback(_cb("col_confirmar"), ctx)
        await conv.states[ESPERANDO_DESCRIPCION][0].callback(
            _msg("Me robaron el celular caminando por la calle"), ctx
        )
        await conv.states[CONFIRMANDO_CATEGORIA][0].callback(_cb("cat_confirmar"), ctx)
        await conv.states[ESPERANDO_FECHA_HORA][0].callback(_cb("fecha_ahora"), ctx)
        upd_env = _cb("rep_enviar")
        estado = await conv.states[CONFIRMANDO_RESUMEN][0].callback(upd_env, ctx)
        assert estado == ConversationHandler.END
        texto_confirmacion = upd_env.callback_query.edit_message_text.call_args[0][0]
        assert "VS-0000000001" in texto_confirmacion

        # Consultar por folio E01 usando /mireporte VS-0000000001
        q_handler = obtener_handler_consulta(db, api_client=client)
        upd_q = _msg("/mireporte VS-0000000001")
        ctx.args = ["VS-0000000001"]
        await q_handler.callback(upd_q, ctx)
        resp_q = upd_q.message.reply_text.call_args[0][0]
        assert "validado (API Central E01)" in resp_q

        # Verificar fallback offline cuando E01 no responde
        online["activo"] = False
        db_off = DatabaseManager(str(tmp_path / "off.db"))
        db_off.inicializar_bd()
        conv_off = construir_conversation_handler(db_off, api_client=client)
        ctx2 = _ctx()
        await conv_off.entry_points[0].callback(_msg("/reportar", user_id=777002), ctx2)
        await conv_off.states[ESPERANDO_UBICACION][0].callback(
            _msg(location=loc, user_id=777002), ctx2
        )
        await conv_off.states[CONFIRMANDO_COLONIA][0].callback(
            _cb("col_confirmar", user_id=777002), ctx2
        )
        await conv_off.states[ESPERANDO_DESCRIPCION][0].callback(
            _msg("Me robaron el celular caminando por la calle", user_id=777002), ctx2
        )
        await conv_off.states[CONFIRMANDO_CATEGORIA][0].callback(
            _cb("cat_confirmar", user_id=777002), ctx2
        )
        await conv_off.states[ESPERANDO_FECHA_HORA][0].callback(
            _cb("fecha_ahora", user_id=777002), ctx2
        )
        upd_env2 = _cb("rep_enviar", user_id=777002)
        estado2 = await conv_off.states[CONFIRMANDO_RESUMEN][0].callback(upd_env2, ctx2)
        assert estado2 == ConversationHandler.END
        assert len(db_off.obtener_pendientes_sincronizacion()) == 1

    asyncio.run(ejecutar())


def test_consulta_estado_e08_y_limite_tasa_e09(tmp_path: Path, monkeypatch) -> None:
    """Verifica consulta O(1) GET /reportes/{folio}/estado (E08) y manejo HTTP 429 (E09)."""
    estados = {
        "VS-0000000099": ("en_revision", "En revisión"),
        "E08-DEMO-001": ("pendiente", "Recibido"),
    }

    def fake_urlopen(req: urllib.request.Request, timeout: float = 5.0):
        parsed = urlparse(req.full_url)
        metodo = req.get_method()

        if metodo == "POST" and parsed.path == "/api/v1/reportes":
            raise urllib.error.HTTPError(
                req.full_url,
                429,
                "Too Many Requests",
                hdrs={"Retry-After": "600"},  # type: ignore[arg-type]
                fp=io.BytesIO(
                    b'{"error":{"codigo":"demasiadas_peticiones","mensaje":"Demasiadas peticiones"}}'
                ),
            )

        if metodo == "GET" and parsed.path.startswith("/api/v1/reportes/") and parsed.path.endswith("/estado"):
            folio = parsed.path.split("/")[4]
            if folio in estados:
                est, etq = estados[folio]
                return _FakeHttpResponse(
                    200, {"folio": folio, "estado": est, "estado_etiqueta": etq}
                )

        if metodo == "GET" and parsed.path == "/api/v1/reportes":
            # Simula regla E08: GET /reportes solo devuelve reportes 'validado' (vacío aquí)
            return _FakeHttpResponse(200, {"datos": [], "meta": {"pagina": 1, "por_pagina": 100, "total": 0}})

        raise urllib.error.HTTPError(
            req.full_url,
            404,
            "Not Found",
            hdrs=None,  # type: ignore[arg-type]
            fp=io.BytesIO(b'{"error":{"codigo":"no_encontrado","mensaje":"No encontrado"}}'),
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    async def ejecutar() -> None:
        client = E01ApiClient("http://localhost:8000")
        db = DatabaseManager(str(tmp_path / "e08_e09.db"))
        db.inicializar_bd()

        reg = db.insertar_reporte(
            {
                "user_hash": "c" * 64,
                "categoria_clave": "RTR",
                "categoria_nombre": "Robo a transeúnte",
                "descripcion": "Prueba de límite de tasa E09 y moderación E08",
                "latitud": 22.1515,
                "longitud": -100.9763,
                "colonia": "Centro Histórico",
                "precision_ubicacion": "gps_exacta",
                "fecha_incidente": "2026-12-04T11:00:00-06:00",
                "publicable_mapa": True,
            }
        )

        # 1. HTTP 429 de E09 se captura limpiamente y el reporte sigue pendiente de sync
        res_429 = client.enviar_reporte(reg)
        assert res_429["conectado"] is False
        assert res_429.get("rate_limited") is True
        assert res_429.get("retry_after") == "600"
        assert len(db.obtener_pendientes_sincronizacion()) == 1

        # 2. Vincular folio E01 y verificar que /mireporte lea estado 'En revisión' desde E08
        db.marcar_sincronizado(reg["folio"], folio_e01="VS-0000000099")
        q_handler = obtener_handler_consulta(db, api_client=client)

        ctx = MagicMock()
        ctx.args = ["VS-0000000099"]
        msg = MagicMock()
        msg.reply_text = AsyncMock()
        upd = SimpleNamespace(
            message=msg,
            effective_message=msg,
            effective_user=SimpleNamespace(id=888001),
        )
        await q_handler.callback(upd, ctx)
        texto = msg.reply_text.call_args[0][0]
        assert "En revisión — en_revision (API Central E01)" in texto
        actualizado = db.buscar_por_folio("VS-0000000099")
        assert actualizado is not None and actualizado["estado"] == "En revisión"

        # 3. Consultar folio E08-DEMO-001 solo existente en servidor remoto E08
        ctx.args = ["E08-DEMO-001"]
        msg2 = MagicMock()
        msg2.reply_text = AsyncMock()
        upd2 = SimpleNamespace(
            message=msg2,
            effective_message=msg2,
            effective_user=SimpleNamespace(id=888001),
        )
        await q_handler.callback(upd2, ctx)
        texto2 = msg2.reply_text.call_args[0][0]
        assert "E08-DEMO-001" in texto2
        assert "Recibido — pendiente" in texto2

    asyncio.run(ejecutar())
