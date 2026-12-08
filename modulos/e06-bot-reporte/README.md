# Módulos E06 + E07 — Bot Unificado de Telegram VigíaSLP

Bot único de Telegram desarrollado con `python-telegram-bot` v21+ que integra en una sola instancia:

- **Módulo E06 (Reporte Ciudadano):** `/reportar`, `/mireporte <folio>`, `/cancelar`, anonimización SHA-256 con sal, validación territorial de San Luis Potosí capital, clasificación léxica de 12 categorías con protocolo confidencial VFS y sincronización con la API central E01 (`POST /api/v1/reportes`).
- **Módulo E07 (Consulta y Alertas por Zona):** `/delitos`, `/alertas`, `/misalertas`, `/novedades`, `/baja <id>`, consultas por radio contra `GET /api/v1/reportes/radio` y `GET /api/v1/catalogos/tipos-delito` (con respaldo offline sobre SQLite local), además de **notificaciones proactivas en tiempo real** cuando un nuevo reporte publicable cae dentro del radio suscrito de otro ciudadano.

## Configuración y Ejecución
1. Configurar `modulos/e06-bot-reporte/.env` (a partir de `.env.example`) con `TELEGRAM_BOT_TOKEN`, `HASH_SALT` y opcionalmente `E01_API_URL`.
2. Ejecutar el bot unificado:

```cmd
modulos\e06-bot-reporte\.venv\Scripts\python.exe modulos\e06-bot-reporte\main.py
```

## Pruebas Automatizadas

```cmd
modulos\e06-bot-reporte\.venv\Scripts\python.exe -m pytest modulos\e06-bot-reporte\tests -v
```
