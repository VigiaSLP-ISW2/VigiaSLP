# Módulo E02 — Portal Web Ciudadano Integrado (VigíaSLP)

Portal Web Ciudadano del Equipo E02 integrado con el ecosistema completo de VigíaSLP en `php/`:

- **Lógica extraída de `ISW2_E02_Avance3_Leos.rar`:** `package.json`, `src/api.js` (ampliado con `crearApiReal`), `src/catalog.js`, `src/folio.js`, `src/validation.js` y sus 3 archivos de pruebas unitarias.
- **Portal desplegado (`php/index.html`, `php/portal/`):**
  - Asistente ciudadano de 4 pasos conectado a `POST /api/v1/reportes` (E01), geocodificación inversa con polígonos reales (E05) y protocolo confidencial VFS.
  - Consulta de estado por folio conectada a `GET /api/v1/reportes/{folio}/estado` (E08).
  - **Apartado dedicado del Tablero Analítico (E04)** desplegado en `php/tablero/tablero.html` y embebido directamente dentro del sitio web (`#tablero`).
  - Apartado de estadísticas oficiales SESNSP (E05) y enlace al Panel de Moderación (E08).
  - **Botón flotante y Chatbot Web Integrado** (`php/portal/chatbot.js`) conectado al **Bot Unificado de Telegram E06 + E07** (`@Vigia_Reporter_bot`) con comandos rápidos (`/reportar`, `/mireporte`, `/delitos`, `/novedades`, `/alertas`, `/ayuda`), clasificación léxica en vivo y enlaces profundos hacia Telegram.

## Acceso local (XAMPP)
- Portal Web Integrado (E02 + E04 + Chatbot E06/E07): `http://localhost/vigiaslp/`
- Tablero Analítico E04 directo: `http://localhost/vigiaslp/tablero/tablero.html`
- Panel de Moderación E08: `http://localhost/vigiaslp/moderacion/`
