"""Pruebas unitarias para anonimización SHA-256, SQLite, adaptador E01 y anti-spam."""

import json
from pathlib import Path

from database.api_adapter import exportar_lote_e01_json, serializar_a_payload_e01
from database.db_manager import DatabaseManager
from services.security_service import (
    hash_user,
    validar_formato_folio,
    verificar_antispam,
)


def test_hash_sha256_determinista_y_sin_pii() -> None:
    """El hash debe ser determinista con la misma sal y distinto con otra sal."""
    h1 = hash_user(987654321, salt="sal_prueba_1")
    h2 = hash_user(987654321, salt="sal_prueba_1")
    h3 = hash_user(987654321, salt="sal_prueba_2")

    assert h1 == h2
    assert h1 != h3
    assert len(h1) == 64
    assert "987654321" not in h1


def test_validacion_formato_folio() -> None:
    """Verifica aceptación y rechazo de formatos de folio."""
    assert validar_formato_folio("VSLP-TG-0001") is True
    assert validar_formato_folio("vslp-tg-0125") is True
    assert validar_formato_folio("VSLP-0001") is False
    assert validar_formato_folio("INVALIDO") is False


def test_persistencia_folios_adaptador_e01_y_antispam(tmp_path: Path) -> None:
    """Prueba inserción consecutiva, serialización JSON E01 y bloqueo anti-spam."""
    db_file = str(tmp_path / "test_vigiaslp.db")
    db = DatabaseManager(db_file)
    db.inicializar_bd()

    u_hash = hash_user(11223344, salt="sal_test_segura")
    base_datos = {
        "user_hash": u_hash,
        "categoria_clave": "RTR",
        "categoria_nombre": "Robo a transeúnte",
        "descripcion": "Asalto a peatón en esquina del Centro Histórico",
        "latitud": 22.1515,
        "longitud": -100.9763,
        "colonia": "Centro Histórico",
        "precision_ubicacion": "gps_exacta",
        "fecha_incidente": "2026-12-01T14:00:00-06:00",
        "publicable_mapa": True,
    }

    assert verificar_antispam(db, u_hash, base_datos["descripcion"]) is True
    reg1 = db.insertar_reporte(base_datos)
    assert reg1["folio"] == "VSLP-TG-0001"
    assert "11223344" not in json.dumps(reg1)

    # Anti-spam debe bloquear envío idéntico inmediato
    assert verificar_antispam(db, u_hash, base_datos["descripcion"]) is False

    # Segundo reporte distinto debe recibir folio consecutivo VSLP-TG-0002
    datos_2 = {**base_datos, "descripcion": "Robo de autopartes en Tequisquiapan"}
    reg2 = db.insertar_reporte(datos_2)
    assert reg2["folio"] == "VSLP-TG-0002"

    # Validar contrato JSON E01
    payload = serializar_a_payload_e01(reg1)
    assert payload["canal"] == "telegram"
    assert payload["categoria"]["clave"] == "RTR"
    assert payload["ubicacion"]["colonia"] == "Centro Histórico"
    assert payload["publicable_mapa"] is True

    pendientes = db.obtener_pendientes_sincronizacion()
    assert len(pendientes) == 2
    lote_json = json.loads(exportar_lote_e01_json(pendientes))
    assert len(lote_json) == 2
