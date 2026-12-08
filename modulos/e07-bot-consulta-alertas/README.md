# Módulo E07 — Integrado en el Bot Unificado de Telegram VigíaSLP (E06 + E07)

Los módulos **E06** (reportes ciudadanos) y **E07** (consulta de catálogo y alertas por zona) operan ahora en **un único bot de Telegram**, reutilizando el token (`TELEGRAM_BOT_TOKEN`), la configuración (`E01_API_URL`) y la base de datos SQLite (`vigiaslp_e06.db`) ubicados en `modulos/e06-bot-reporte/`.

## Ejecución del Bot Unificado
Puedes iniciar el bot desde cualquiera de los dos puntos de entrada (ambos cargan el mismo bot unificado y el `.env` de E06):

```cmd
modulos\e06-bot-reporte\.venv\Scripts\python.exe modulos\e06-bot-reporte\main.py
```

O de forma equivalente mediante el lanzador delegado de E07:

```cmd
modulos\e06-bot-reporte\.venv\Scripts\python.exe modulos\e07-bot-consulta-alertas\bot.py
```

## Comandos Integrados (E06 + E07)
- `/start` — Bienvenida unificada, aviso de privacidad y menú completo de comandos.
- `/ayuda` — Líneas oficiales de emergencia (**911**), denuncia anónima (**089**) y guía rápida.
- `/reportar` *(E06)* — Registro guiado de incidente (GPS o colonia, clasificación léxica, protocolo VFS y sincronización E01). Al guardar un reporte publicable, notifica automáticamente a usuarios suscritos en esa zona.
- `/mireporte <folio>` *(E06)* — Consulta de estado por folio local (`VSLP-TG-XXXX`) o folio E01 (`VS-XXXXXXXXXX`).
- `/delitos` *(E07)* — Consulta el catálogo activo de tipos de delito en `GET /api/v1/catalogos/tipos-delito` (con respaldo al catálogo local).
- `/alertas` *(E07)* — Registra una suscripción por ubicación GPS o colonia de SLP y radio (`250 m`, `500 m` o `1000 m`).
- `/misalertas` *(E07)* — Lista las zonas suscritas del usuario.
- `/novedades` *(E07)* — Consulta reportes recientes en las zonas suscritas vía `GET /api/v1/reportes/radio` (con respaldo a SQLite local si la API E01 no está disponible).
- `/baja <id>` *(E07)* — Elimina una suscripción activa.
- `/cancelar` — Cancela cualquier flujo conversacional activo (`/reportar` o `/alertas`).
