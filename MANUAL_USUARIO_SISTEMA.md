# Guía Rápida de Instalación y Uso — VigíaSLP

> **Aviso importante:** Ante una emergencia llama al **911**. Para denuncia anónima marca al **089**. Los reportes ciudadanos registrados en VigíaSLP son colaborativos, no constituyen cifras oficiales y no sustituyen una denuncia formal ante autoridades.

Esta guía permite instalar y encender el sistema completo **VigíaSLP** (Portal Web, Tablero Analítico, Datos Oficiales SESNSP, Consola de Moderación y Bot Unificado de Telegram) en una computadora nueva con Windows en **3 pasos simples**, sin ejecutar comandos de base de datos ni editar archivos técnicos a mano.

---

## Antes de empezar (únicamente 2 programas)

Instala estos programas gratuitos si aún no los tienes en tu computadora:

1. **XAMPP para Windows** — Descarga desde `https://www.apachefriends.org/es/index.html` e instálalo en la ruta predeterminada (`C:\xampp`).
2. **Python 3.11 o superior** — Descarga desde `https://www.python.org/downloads/`.
   - **Importante:** En la primera pantalla del instalador de Python marca la casilla **"Add python.exe to PATH"**. *(Si no lo tienes, el instalador de VigíaSLP incluso puede instalarlo por ti automáticamente con `winget`.)*

*(Opcional)* Si deseas usar el **Bot de Telegram** o los **correos automáticos por fase (Resend)**, ten a la mano tu token de `@BotFather` y/o tu API Key de Resend (`re_...`). Si aún no los tienes, **puedes omitirlos** presionando Enter durante la instalación y usar todo el sitio web y las evidencias fotográficas de inmediato.

---

## Instalación en 3 pasos

### Paso 1. Descargar el proyecto
- **Opción fácil (sin Git):** En la página del repositorio de GitHub haz clic en **`Code` → `Download ZIP`** (en la rama `integration`) y descomprime la carpeta en tu computadora (por ejemplo en `Documentos\VigiaSLP`).
- **Opción con Git:**
  ```powershell
  git clone -b integration https://github.com/VigiaSLP-ISW2/VigiaSLP.git
  ```

### Paso 2. Instalar todo automáticamente (`instalar.bat`)
Abre la carpeta del proyecto y haz **doble clic en `instalar.bat`**.

El asistente se encargará de todo automáticamente:
1. Detecta **XAMPP** y **Python**.
2. Enciende **Apache** y **MySQL** por ti.
3. Despliega el **Portal Web**, la **API** y el almacenamiento privado de evidencias en `C:\xampp\htdocs\vigiaslp`, crea `config.local.php` con llaves seguras y te permite pegar opcionalmente tu **API Key de Resend** (`re_...`) para correos por fase.
4. Carga los **12 scripts de base de datos** (catálogo de delitos, 500 reportes base, 647 colonias y 310 AGEB reales de SLP, histórico SESNSP 2015–2025, modalidad/correo y tabla de evidencias fotográficas).
5. Crea las cuentas locales listas para probar la moderación (`moderador1` y `admin`).
6. Configura el entorno del **Bot de Telegram (E06 + E07)** — solo te pedirá pegar tu token (o presionar **Enter** para omitirlo por ahora).
7. Comprueba que todo responda correctamente y te pregunta si deseas abrir el sistema en tu navegador.

> **Nota:** Si vuelves a ejecutar `instalar.bat` otro día, detectará tu instalación previa y te preguntará si deseas **conservar tus datos** o reinstalar la base de datos desde cero.

### Paso 3. Encender y apagar en el uso diario

Una vez instalado, solo necesitas estos dos accesos en la carpeta principal:

- **Para encender todo:** doble clic en **`iniciar.bat`**
  Enciende Apache y MySQL si estaban apagados, verifica la API, abre automáticamente `http://localhost/vigiaslp/` en tu navegador y deja activo el Bot de Telegram. *(Mantén abierta la ventana negra mientras uses el bot.)*
- **Para apagar todo limpiamente:** doble clic en **`detener.bat`**
  Detiene el bot de Telegram, Apache y MySQL de forma segura.

---

## Accesos del sistema

| Apartado | Dirección | Para qué sirve |
|---|---|---|
| **Portal Web Ciudadano (E02)** | `http://localhost/vigiaslp/` | Inicio, indicadores en vivo, asistente de reporte de 4 pasos (con selector en mapa y protocolo VFS) y seguimiento por folio |
| **Mapa Interactivo (E03)** | `http://localhost/vigiaslp/#mapa` | Mapa Leaflet con marcadores agrupados, modo densidad, coropletas por colonia (E04/E05), límite municipal y filtros por delito/fecha |
| **Tablero Analítico (E04)** | `http://localhost/vigiaslp/#tablero` | Gráficas interactivas por colonia, tendencia mensual, distribución por tipo, matriz horaria y exportación CSV |
| **Datos Oficiales SESNSP (E05)** | `http://localhost/vigiaslp/#oficiales` | Incidencia oficial municipal 2015–2025 e inventario de fuentes geográficas (aislado de reportes ciudadanos) |
| **Consola de Moderación (E08)** | `http://localhost/vigiaslp/#moderacion` | Revisión de reportes con inspector lateral, detección de duplicados, cambio de estado y bitácora de auditoría |
| **Asistente Web ↔ Telegram** | Botón **`Asistente E06 · E07`** (esquina inferior derecha) | Ejecutar comandos (`/reportar`, `/mireporte`, `/delitos`, `/novedades`, `/alertas`) y enlazar directo con Telegram |
| **Documentación API (Swagger)** | `http://localhost/vigiaslp/docs/` | Contrato OpenAPI de todos los endpoints `/api/v1/*` |

### Cuentas locales creadas automáticamente

| Rol | Usuario | Contraseña predeterminada (solo entorno local) |
|---|---|---|
| **Moderador** | `moderador1` | `VigiaSLP_Mod_2026!` |
| **Administrador** | `admin` | `VigiaSLP_Admin_2026!` |

---

## Comandos del Bot de Telegram (E06 + E07)

| Comando | Qué hace |
|---|---|
| `/start` y `/ayuda` | Menú inicial, aviso de privacidad y líneas de emergencia (911 / 089) |
| `/reportar` | Guía paso a paso para levantar un reporte (GPS o colonia, clasificación automática y envío a la API) |
| `/mireporte <folio>` | Consulta en tiempo real el estado de moderación de un folio (`VS-...` o `VSLP-TG-...`) |
| `/alertas` | Suscribe una zona (GPS o colonia, radio de 250 m / 500 m / 1000 m) para recibir avisos anónimos |
| `/misalertas` / `/baja <id>` | Consulta o elimina tus zonas suscritas |
| `/novedades` | Muestra reportes validados recientes dentro de tus zonas |
| `/delitos` | Lista el catálogo activo de 12 delitos desde la API |
| `/cancelar` | Cancela la operación en curso |

---

## Prueba rápida recomendada (2 minutos)

1. Abre `http://localhost/vigiaslp/#reportar`, envía un reporte de prueba y copia el folio `VS-...`.
2. Entra a **Moderación** (`http://localhost/vigiaslp/#moderacion`) con `moderador1` / `VigiaSLP_Mod_2026!`.
3. Haz clic en **Abrir** sobre tu folio para verlo en el inspector lateral, escribe un motivo y márcalo como **Validado**.
4. Vuelve a **Consultar Folio** o al **Tablero Analítico** para comprobar el cambio reflejado al instante.

---

## Preguntas rápidas y solución de problemas

- **Windows muestra "Windows protegió su PC" al abrir un `.bat`:** haz clic en **Más información → Ejecutar de todas formas** (ocurre solo por ser scripts locales descargados de internet).
- **Apache o MySQL no inician (puerto ocupado):** abre el **Panel de Control de XAMPP** para verificar si otra aplicación usa el puerto `80` o `3306`, detén la aplicación en conflicto y vuelve a ejecutar `iniciar.bat`.
- **Olvidé configurar el token de Telegram o la API Key de Resend en la instalación:** simplemente vuelve a hacer doble clic en `instalar.bat`, elige **Mantener** la base de datos y pega tu token/API Key cuando te lo pida.
- **Quiero reiniciar la base de datos desde cero:** ejecuta `instalar.bat` y elige la opción **`r` (reinstalar desde cero)** cuando el asistente pregunte por la base de datos.

---

<details>
<summary><strong>Referencia técnica para desarrolladores (opciones CLI y pruebas automatizadas)</strong></summary>

### Parámetros útiles de los scripts PowerShell

```powershell
# Reinstalar desde cero sin preguntas interactivas (CI / pruebas rápidas)
powershell -ExecutionPolicy Bypass -File scripts\setup\instalar.ps1 -NoPrompt -ResetDB

# Configurar o actualizar la API Key de Resend desde línea de comandos (también funciona con instalar.bat)
instalar.bat -NoPrompt -ResendApiKey "re_TU_API_KEY" -ResendFrom "VigíaSLP <onboarding@resend.dev>"

# Actualizar solo los archivos web desplegados en XAMPP sin abrir navegador ni reiniciar el bot
powershell -ExecutionPolicy Bypass -File scripts\setup\iniciar.ps1 -SyncWeb -NoBrowser -NoBot

# Apagar servicios limpiamente desde terminal
powershell -ExecutionPolicy Bypass -File scripts\setup\detener.ps1
```

### Ejecutar las pruebas automatizadas del proyecto

Con Apache y MySQL activos (`iniciar.bat` o XAMPP):

```powershell
# 1. Bot unificado E06 + E07 (61 pruebas)
modulos\e06-bot-reporte\.venv\Scripts\python.exe -m pytest modulos\e06-bot-reporte\tests -v

# 2. API E05 — Cartografía e incidencia SESNSP (20 pruebas)
C:\xampp\php\php.exe C:\xampp\htdocs\vigiaslp\tests\test_e05.php http://localhost/vigiaslp/api/v1

# 3. API E01 + E09 (36 pruebas) y Moderación E08 (32 pruebas)
$env:E09_ADMIN_PASS = "VigiaSLP_Admin_2026!"
$env:E09_MOD_PASS   = "VigiaSLP_Mod_2026!"
C:\xampp\php\php.exe C:\xampp\htdocs\vigiaslp\tests\test_api.php http://localhost/vigiaslp/api/v1
C:\xampp\php\php.exe C:\xampp\htdocs\vigiaslp\tests\test_e08_moderacion.php http://localhost/vigiaslp/api/v1
```

### Limpiar límite anti-abuso (HTTP 429) durante desarrollo

Si superas los 10 reportes en 10 minutos desde la misma IP durante pruebas locales:

```powershell
C:\xampp\mysql\bin\mysql.exe -u root -e "USE vigiaslp; DELETE FROM limite_tasa;"
```

</details>
