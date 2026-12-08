"""Punto de entrada unificado E07 -> delega al Bot Único de Telegram VigíaSLP (E06 + E07).

Los módulos E06 (reportes ciudadanos) y E07 (consultas y alertas por zona) operan
en un único bot de Telegram reutilizando el token TELEGRAM_BOT_TOKEN configurado en
modulos/e06-bot-reporte/.env.
"""

from __future__ import annotations

import sys
from pathlib import Path

E06_DIR = Path(__file__).resolve().parent.parent / "e06-bot-reporte"
if str(E06_DIR) not in sys.path:
    sys.path.insert(0, str(E06_DIR))

from main import construir_aplicacion, main  # noqa: E402, F401


if __name__ == "__main__":
    main()
