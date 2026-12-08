"""Configuración de ruta base y aislamiento de entorno para la suite pytest de E06."""

import sys
from pathlib import Path

import pytest

ROOT_E06 = Path(__file__).resolve().parent.parent
if str(ROOT_E06) not in sys.path:
    sys.path.insert(0, str(ROOT_E06))

import config  # noqa: E402


@pytest.fixture(autouse=True)
def _aislar_config_e01(monkeypatch: pytest.MonkeyPatch) -> None:
    """Evita que pruebas unitarias lean E01_API_URL/API_BASE_URL desde .env y envíen datos a XAMPP."""
    monkeypatch.setenv("E01_API_URL", "")
    monkeypatch.setenv("API_BASE_URL", "")
    monkeypatch.setattr(config, "E01_API_URL", "")
