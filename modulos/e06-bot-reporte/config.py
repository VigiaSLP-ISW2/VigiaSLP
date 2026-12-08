"""Configuración centralizada del Módulo E06 mediante variables de entorno."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

try:
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env")
    load_dotenv()
except ImportError:
    pass


def _normalizar_url_e01(raw_url: str) -> str:
    """Normaliza la URL base de la API E01 asegurando el prefijo /api/v1."""
    url = raw_url.strip().rstrip("/")
    if not url:
        return ""
    if not url.endswith("/api/v1"):
        url = f"{url}/api/v1"
    return url


def _resolver_db_path(raw_path: str) -> str:
    """Resuelve rutas relativas de SQLite dentro de BASE_DIR para evitar archivos en la raíz."""
    p = Path(raw_path)
    return str(p if p.is_absolute() else (BASE_DIR / p))


# Constantes a nivel de módulo usadas por database/, services/, handlers/ y main.py
TELEGRAM_BOT_TOKEN: str = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
HASH_SALT: str = os.environ.get(
    "HASH_SALT",
    os.environ.get("TELEGRAM_HASH_SALT", "vigiaslp_e06_default_salt_2026"),
).strip()
DB_PATH: str = _resolver_db_path(
    os.environ.get("DB_PATH", os.environ.get("SQLITE_DB_PATH", "vigiaslp_e06.db")).strip()
)
COLONIAS_JSON_PATH: Path = Path(
    os.environ.get(
        "COLONIAS_JSON_PATH", str(BASE_DIR / "data" / "colonias_slp.json")
    ).strip()
)
CATALOGO_DELITOS_JSON_PATH: Path = Path(
    os.environ.get(
        "CATALOGO_DELITOS_JSON_PATH", str(BASE_DIR / "data" / "catalogo_delitos.json")
    ).strip()
)

# Cuadrante territorial de San Luis Potosí Capital (alineado con E01 src/reportes.php)
SLP_BBOX: dict[str, float] = {
    "lat_min": 22.00,
    "lat_max": 22.30,
    "lon_min": -101.15,
    "lon_max": -100.80,
}

CANAL_ORIGEN: str = "telegram"
ESTADO_INICIAL_REPORTE: str = "Recibido - Pendiente de validación"
MIN_DESCRIPCION_LENGTH: int = 10
ANTI_SPAM_WINDOW_SECONDS: int = int(
    os.environ.get("ANTI_SPAM_WINDOW_SECONDS", "60").strip()
)
CONVERSATION_TIMEOUT_SECONDS: int = int(
    os.environ.get(
        "CONVERSATION_TIMEOUT_SECONDS",
        os.environ.get("CONVERSATION_TIMEOUT_SEGUNDOS", "600"),
    ).strip()
)

# Integración opcional con API central E01 (acepta E01_API_URL o alias API_BASE_URL de E07)
E01_API_URL: str = _normalizar_url_e01(
    os.environ.get("E01_API_URL", "").strip()
    or os.environ.get("API_BASE_URL", "").strip()
)
E01_TIMEOUT_SEGUNDOS: float = float(
    os.environ.get("E01_TIMEOUT_SEGUNDOS", "5.0").strip()
)

# Parámetros del módulo integrado de Alertas por Zona (E07)
RADIOS_ALERTA_PERMITIDOS: tuple[int, ...] = (250, 500, 1000)
ALERTAS_POLL_INTERVAL_SEGUNDOS: int = max(
    5, int(os.environ.get("ALERTAS_POLL_INTERVAL_SEGUNDOS", "15").strip())
)
AVISO_LEGAL_INFORMATIVO: str = (
    "⚠️ _Nota: Esta información proviene de reportes ciudadanos colaborativos y no "
    "constituye cifras oficiales. Este bot no sustituye al 911 ni al 089._"
)


def validar_configuracion() -> None:
    """Valida variables críticas antes de arrancar el bot en modo Polling."""
    if not TELEGRAM_BOT_TOKEN:
        raise RuntimeError(
            "Falta la variable de entorno TELEGRAM_BOT_TOKEN. "
            "Configúrala en el archivo .env antes de iniciar el bot."
        )
    if len(HASH_SALT) < 8:
        raise RuntimeError("HASH_SALT debe tener al menos 8 caracteres.")


@dataclass(frozen=True)
class AppConfig:
    """Parámetros tipados de ejecución para el Bot de Telegram VigíaSLP (Módulo E06)."""

    telegram_bot_token: str
    telegram_hash_salt: str
    sqlite_db_path: Path
    colonias_json_path: Path
    catalogo_delitos_json_path: Path
    e01_api_url: str
    e01_timeout_segundos: float
    cooldown_segundos: int
    conversation_timeout_segundos: int

    @classmethod
    def from_env(cls, require_bot_token: bool = True) -> "AppConfig":
        """Carga y valida la configuración desde variables de entorno (.env)."""
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        if require_bot_token and not token:
            raise RuntimeError(
                "Falta la variable de entorno TELEGRAM_BOT_TOKEN. "
                "Configúrala en el archivo .env antes de iniciar el bot."
            )

        salt = os.environ.get(
            "HASH_SALT",
            os.environ.get("TELEGRAM_HASH_SALT", "vigiaslp_e06_default_salt_2026"),
        ).strip()
        if len(salt) < 8:
            raise RuntimeError(
                "HASH_SALT / TELEGRAM_HASH_SALT debe tener al menos 8 caracteres."
            )

        db_path = Path(
            os.environ.get(
                "DB_PATH",
                os.environ.get("SQLITE_DB_PATH", str(BASE_DIR / "vigiaslp_e06.db")),
            ).strip()
        )
        colonias_path = Path(
            os.environ.get(
                "COLONIAS_JSON_PATH", str(BASE_DIR / "data" / "colonias_slp.json")
            ).strip()
        )
        catalogo_path = Path(
            os.environ.get(
                "CATALOGO_DELITOS_JSON_PATH",
                str(BASE_DIR / "data" / "catalogo_delitos.json"),
            ).strip()
        )
        e01_url = _normalizar_url_e01(
            os.environ.get("E01_API_URL", "").strip()
            or os.environ.get("API_BASE_URL", "").strip()
        )
        e01_timeout = float(os.environ.get("E01_TIMEOUT_SEGUNDOS", "5.0").strip())
        cooldown = int(
            os.environ.get(
                "ANTI_SPAM_WINDOW_SECONDS",
                os.environ.get("COOLDOWN_SEGUNDOS", "60"),
            ).strip()
        )
        timeout = int(
            os.environ.get(
                "CONVERSATION_TIMEOUT_SECONDS",
                os.environ.get("CONVERSATION_TIMEOUT_SEGUNDOS", "600"),
            ).strip()
        )

        return cls(
            telegram_bot_token=token,
            telegram_hash_salt=salt,
            sqlite_db_path=db_path,
            colonias_json_path=colonias_path,
            catalogo_delitos_json_path=catalogo_path,
            e01_api_url=e01_url,
            e01_timeout_segundos=e01_timeout,
            cooldown_segundos=cooldown,
            conversation_timeout_segundos=timeout,
        )
