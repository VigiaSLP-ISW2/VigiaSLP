"""Adaptador contractual JSON y cliente HTTP compatible con la API REST v1 del Módulo E01."""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Any
from urllib.parse import urlparse

logger = logging.getLogger(__name__)
_ORIG_URLOPEN = urllib.request.urlopen


def _es_url_local(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host in {"localhost", "127.0.0.1", "::1"}

AVISO_OFICIAL_E01 = (
    "Emergencias: 911. Denuncia anónima: 089. Esta plataforma no sustituye "
    "la denuncia formal. Los datos provienen de reportes ciudadanos y no son cifras oficiales."
)


def serializar_a_payload_e01(registro: dict) -> dict:
    """Transforma un registro de SQLite al esquema JSON estructurado de trazabilidad E01."""
    return {
        "folio": registro["folio"],
        "canal": registro.get("canal", "telegram"),
        "usuario_hash": registro["user_hash"],
        "categoria": {
            "clave": registro["categoria_clave"],
            "nombre": registro["categoria_nombre"],
        },
        "descripcion": registro["descripcion"],
        "ubicacion": {
            "latitud": float(registro["latitud"]),
            "longitud": float(registro["longitud"]),
            "colonia": registro["colonia"],
            "precision": registro["precision_ubicacion"],
        },
        "fecha_incidente": registro["fecha_incidente"],
        "fecha_registro": registro["fecha_registro"],
        "estado": registro["estado"],
        "publicable_mapa": bool(registro["publicable_mapa"]),
    }


def _formatear_fecha_hecho_e01(fecha_raw: str) -> str:
    """Convierte ISO-8601 a formato 'YYYY-MM-DD HH:MM:SS' requerido por POST /api/v1/reportes."""
    texto = str(fecha_raw).strip()
    try:
        dt = datetime.fromisoformat(texto)
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return texto[:19].replace("T", " ")


def serializar_a_contrato_e01_rest(registro: dict) -> dict:
    """Serializa un registro SQLite al cuerpo JSON exacto de POST /api/v1/reportes (E01)."""
    return {
        "tipo": str(registro["categoria_clave"]).upper(),
        "lat": round(float(registro["latitud"]), 6),
        "lon": round(float(registro["longitud"]), 6),
        "fecha_hecho": _formatear_fecha_hecho_e01(registro["fecha_incidente"]),
        "descripcion": str(registro["descripcion"]).strip()[:1000],
        "canal": registro.get("canal", "telegram"),
    }


def exportar_lote_e01_json(registros: list[dict]) -> str:
    """Serializa una colección de reportes pendientes en formato JSON indentado."""
    payloads = [serializar_a_payload_e01(reg) for reg in registros]
    return json.dumps(payloads, ensure_ascii=False, indent=2)


class E01ApiClient:
    """Cliente HTTP desacoplado para comunicarse con /api/v1 de E01 cuando esté disponible."""

    def __init__(self, base_url: str | None = None, timeout_seconds: float = 5.0) -> None:
        url = (base_url or "").strip().rstrip("/")
        if url and not url.endswith("/api/v1"):
            url = f"{url}/api/v1"
        self._base_url = url
        self._timeout = timeout_seconds

    @property
    def habilitado(self) -> bool:
        """Indica si existe una URL configurada para el servidor E01."""
        return bool(self._base_url)

    def _abrir_peticion(self, req: urllib.request.Request):
        """Ejecuta la petición HTTP evitando el proxy del sistema para hosts locales."""
        if urllib.request.urlopen is _ORIG_URLOPEN and _es_url_local(self._base_url):
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            return opener.open(req, timeout=self._timeout)
        return urllib.request.urlopen(req, timeout=self._timeout)

    def _get_json(self, path_with_query: str) -> dict[str, Any] | None:
        if not self.habilitado:
            return None
        endpoint = f"{self._base_url}{path_with_query}"
        req = urllib.request.Request(
            endpoint,
            headers={"Accept": "application/json"},
            method="GET",
        )
        try:
            with self._abrir_peticion(req) as resp:
                raw = resp.read().decode("utf-8")
                data = json.loads(raw)
                return data if isinstance(data, dict) else None
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            logger.warning("Fallo GET %s en E01: %s", endpoint, exc)
            return None

    def verificar_salud(self) -> bool:
        """Consulta GET /api/v1/health y verifica {'estado': 'ok'}."""
        data = self._get_json("/health")
        return bool(data and data.get("estado") == "ok")

    def obtener_catalogo_delitos(self) -> list[dict[str, Any]]:
        """Consulta GET /api/v1/catalogos/tipos-delito?por_pagina=100."""
        data = self._get_json("/catalogos/tipos-delito?por_pagina=100")
        if not data:
            return []
        items = data.get("datos", data.get("items"))
        return items if isinstance(items, list) else []

    def consultar_reportes_radio(
        self,
        lat: float,
        lon: float,
        metros: int = 500,
        por_pagina: int = 20,
    ) -> dict[str, Any] | None:
        """Consulta GET /api/v1/reportes/radio?lat=...&lon=...&metros=... (consumido por E07)."""
        if not self.habilitado:
            return None
        qs = urllib.parse.urlencode(
            {
                "lat": f"{float(lat):.6f}",
                "lon": f"{float(lon):.6f}",
                "metros": int(metros),
                "por_pagina": int(por_pagina),
            }
        )
        data = self._get_json(f"/reportes/radio?{qs}")
        if not data:
            return None
        datos = data.get("datos", data.get("reportes", []))
        if not isinstance(datos, list):
            datos = []
        meta = data.get("meta") if isinstance(data.get("meta"), dict) else {}
        total = int(meta.get("total", data.get("total", len(datos))))
        aviso = str(meta.get("aviso", AVISO_OFICIAL_E01))
        return {
            "conectado": True,
            "datos": datos,
            "total": total,
            "aviso": aviso,
        }

    def consultar_reportes_colonia(
        self,
        colonia_id: int,
        por_pagina: int = 100,
    ) -> dict[str, Any] | None:
        """Consulta GET /api/v1/reportes?colonia=<id> sobre polígonos reales E05 (consumido por E07)."""
        if not self.habilitado:
            return None
        qs = urllib.parse.urlencode(
            {
                "colonia": int(colonia_id),
                "por_pagina": int(por_pagina),
            }
        )
        data = self._get_json(f"/reportes?{qs}")
        if not data:
            return None
        datos = data.get("datos", data.get("reportes", []))
        if not isinstance(datos, list):
            datos = []
        meta = data.get("meta") if isinstance(data.get("meta"), dict) else {}
        total = int(meta.get("total", data.get("total", len(datos))))
        aviso = str(meta.get("aviso", AVISO_OFICIAL_E01))
        return {
            "conectado": True,
            "datos": datos,
            "total": total,
            "aviso": aviso,
        }

    def geocodificacion_inversa(self, lat: float, lon: float) -> dict[str, Any] | None:
        """Consulta GET /api/v1/geo/inversa?lat=...&lon=..."""
        qs = urllib.parse.urlencode({"lat": f"{lat:.6f}", "lon": f"{lon:.6f}"})
        return self._get_json(f"/geo/inversa?{qs}")

    def enviar_reporte(self, registro: dict) -> dict[str, Any]:
        """Envía el reporte a POST /api/v1/reportes manejando 201 (registro) y 200 (VFS)."""
        if not self.habilitado:
            return {"conectado": False, "registrado": False}

        endpoint = f"{self._base_url}/reportes"
        body = json.dumps(
            serializar_a_contrato_e01_rest(registro), ensure_ascii=False
        ).encode("utf-8")
        req = urllib.request.Request(
            endpoint,
            data=body,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with self._abrir_peticion(req) as resp:
                raw = resp.read().decode("utf-8")
                data = json.loads(raw) if raw else {}
                return {
                    "conectado": True,
                    "registrado": bool(data.get("registrado", False)),
                    "folio": data.get("folio"),
                    "estado": data.get("estado"),
                    "mensaje": str(data.get("mensaje", "")),
                    "aviso": str(data.get("aviso", AVISO_OFICIAL_E01)),
                }
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            if exc.code == 429:
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                logger.warning(
                    "E01/E09 aplicó límite de tasa (HTTP 429, Retry-After=%s): %s; reporte conservado localmente.",
                    retry_after,
                    err_body,
                )
                return {
                    "conectado": False,
                    "registrado": False,
                    "rate_limited": True,
                    "retry_after": retry_after,
                }
            logger.warning(
                "E01 rechazó POST /reportes (HTTP %s): %s; reporte conservado localmente.",
                exc.code,
                err_body,
            )
            return {"conectado": False, "registrado": False}
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            logger.warning(
                "API E01 no disponible (%s); reporte conservado en SQLite local.",
                exc,
            )
            return {"conectado": False, "registrado": False}

    def consultar_estado_folio(self, folio: str) -> dict[str, Any] | None:
        """Consulta GET /api/v1/reportes/{folio}/estado (E08: todos los estados de moderación)."""
        if not self.habilitado:
            return None
        objetivo = urllib.parse.quote(folio.strip().upper(), safe="")
        data = self._get_json(f"/reportes/{objetivo}/estado")
        if data and isinstance(data.get("estado"), str):
            return data
        return None

    def consultar_reporte_por_folio(self, folio: str) -> dict[str, Any] | None:
        """Consulta el estado de un folio vía E08 (/reportes/{folio}/estado) con respaldo paginado."""
        if not self.habilitado:
            return None
        estado_e08 = self.consultar_estado_folio(folio)
        if estado_e08 is not None:
            return estado_e08

        objetivo = folio.strip().upper()
        for pagina in range(1, 11):
            data = self._get_json(f"/reportes?pagina={pagina}&por_pagina=100")
            if not data or not isinstance(data.get("datos"), list):
                break
            datos = data["datos"]
            for item in datos:
                if str(item.get("folio", "")).upper() == objetivo:
                    return item
            meta = data.get("meta") or {}
            total = int(meta.get("total", 0))
            if pagina * 100 >= total or not datos:
                break
        return None

    def sincronizar_pendientes(self, db_manager) -> int:
        """Envía en lote a E01 los reportes locales con sincronizado_e01 = 0."""
        if not self.habilitado:
            return 0
        pendientes = db_manager.obtener_pendientes_sincronizacion()
        sincronizados = 0
        for reg in pendientes:
            res = self.enviar_reporte(reg)
            if res.get("conectado"):
                folio_e01 = res.get("folio") if res.get("registrado") else None
                estado_nuevo = None if res.get("registrado") else "orientado_vfs"
                db_manager.marcar_sincronizado(
                    reg["folio"],
                    folio_e01=folio_e01,
                    estado=estado_nuevo,
                )
                sincronizados += 1
        return sincronizados
