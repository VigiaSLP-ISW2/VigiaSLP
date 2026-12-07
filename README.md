# VigíaSLP · rama `integration`

Plataforma ciudadana de mapeo delictivo colaborativo para San Luis Potosí. Proyecto final de Ingeniería de Software II (UPSLP).

> Los reportes ciudadanos **no son cifras oficiales** y la plataforma **no sustituye al 911 ni al 089**.

Esta rama reúne en un solo sistema ejecutable los módulos de los equipos E01 a E10. El sistema que se despliega está en `php/`; la carpeta `modulos/` conserva el código fuente y la documentación de cada equipo.

## Cómo funciona

```
Navegador ──► Apache + PHP ──► MariaDB
              ├─ /                 Portal ciudadano (E02) con mapa (E03)
              ├─ /api/v1           API central (E01) con seguridad (E09) y moderación (E08)
              ├─ /tablero/         Tablero analítico (E04)
              ├─ /moderacion/      Consola de moderación (E08)
              └─ /docs/            Swagger / OpenAPI

Bot de Telegram (E06 + E07, Python) ──► API central (/api/v1)
```

Ningún cliente accede directamente a la base de datos: todo pasa por `/api/v1`. El mapa y el tablero solo muestran reportes en estado **validado**.

## Módulos

| Equipo | Módulo | Dónde está en esta rama |
|---|---|---|
| E01 | API central y base de datos | `php/api`, `php/src`, `php/database` |
| E02 | Portal web ciudadano | `php/index.html`, `php/portal/`; lógica y pruebas en `modulos/e02-portal-web` |
| E03 | Mapa interactivo | `php/portal/src/mapa`; fuente y pruebas en `modulos/e03-mapa-interactivo` |
| E04 | Tablero analítico | `php/tablero/`; fuente y pruebas en `modulos/e04-tablero-analitico` |
| E05 | Fuentes externas y cartografía | `php/database/e05_*.sql`; datos y scripts en `modulos/e05-fuentes-externas` |
| E06 + E07 | Bot de Telegram unificado (reporte, consulta y alertas) | `modulos/e06-bot-reporte` (punto de entrada `main.py`) y `modulos/e07-bot-consulta-alertas` |
| E08 | Moderación | `php/moderacion/` y los endpoints `/moderacion/*` |
| E09 | Seguridad y privacidad | Sesión JWT, roles y límite de peticiones dentro de la API; documentación en `modulos/e09-seguridad-privacidad` |
| E10 | Calidad y pruebas | `.github/workflows/ci-e10.yml` |

Notas:
- `php/tablero/` y `modulos/e04-tablero-analitico/` son dos copias del tablero. La que se sirve es la de `php/`.
- El mapa de E03 usa los cálculos de E04 (`Calculos.agregadosJSON`) para pintar las colonias.
- El README de E03 indica que su integración en el portal aún no se ha probado de punta a punta.

## Estructura del repositorio

| Ruta | Contenido |
|---|---|
| `php/` | Sistema desplegable: portal, API, tablero, moderación, scripts SQL y pruebas |
| `modulos/` | Una carpeta por equipo con su código fuente y documentación |
| `scripts/setup/` | Instalador y arranque para Windows con XAMPP |
| `instalar.bat`, `iniciar.bat`, `detener.bat` | Atajos que llaman a `scripts/setup/` |
| `docs/` | Planeación e interfaces entre equipos |
| `MANUAL_USUARIO_SISTEMA.md` | Guía de instalación y uso en Windows |
| `api/`, `db/`, `docker-compose.yml` | **Versión anterior** (Python, FastAPI y PostgreSQL). Esta rama no la usa |

## Requisitos

- PHP 8.1 o superior, Apache con `mod_rewrite` y MariaDB o MySQL (en Windows, XAMPP).
- Python 3.11 o superior, solo para el bot de Telegram.
- Node.js, solo para ejecutar las pruebas de JavaScript.

## Instalación en Windows (XAMPP)

Desde la carpeta del repositorio:

```bat
instalar.bat      :: solo la primera vez
iniciar.bat       :: cada vez que quieras usar el sistema
detener.bat       :: apaga Apache, MySQL y el bot
```

`instalar.bat` ejecuta siete pasos: verifica XAMPP y Python, enciende Apache y MySQL, copia `php\` a `htdocs\vigiaslp` y crea `config.local.php`, crea la base `vigiaslp` con los scripts SQL, crea las cuentas de moderación y administración, prepara el bot de Telegram y hace un diagnóstico final.

| Opción | Efecto |
|---|---|
| `instalar.bat -ResetDB` | Reinstala la base desde cero |
| `instalar.bat -SkipBot` | No configura el bot de Telegram |
| `iniciar.bat -SyncWeb` | Vuelve a copiar `php\` a `htdocs` tras cambiar archivos |
| `iniciar.bat -NoBot` | Arranca sin el bot |

Al terminar, el sistema queda en `http://localhost/vigiaslp/`. Los pasos detallados y las cuentas de prueba están en `MANUAL_USUARIO_SISTEMA.md`.

## Instalación manual o en un servidor Linux

1. Copia el contenido de `php/` a la carpeta web (por ejemplo `/var/www/html/vigiaslp`).
2. Crea la base `vigiaslp` y un usuario con acceso solo a ella.
3. Ejecuta los scripts de `php/database/` en este orden:
   `schema.sql`, `seed.sql`, `e09_seguridad.sql`, `e08_moderacion.sql`, `e08_demo.sql`, `e05_fuentes.sql`, `e05_carga.sql`, `e05_limpieza.sql`, `e05_incidencia.sql`, `e05_equivalencias.sql`, `e05_bitacora.sql` y `e02_correo_evidencias.sql`.
   `schema.sql` borra las tablas existentes de VigíaSLP.
4. Copia `config.example.php` como `config.local.php` y define los datos de la base, un `jwt_secret` aleatorio de al menos 32 caracteres, desactiva el acceso local sin sesión y, si quieres correos, los parámetros de Resend. Este archivo no se sube al repositorio.
5. Crea las cuentas con `php database/crear_usuario.php`.
6. Para el bot, crea un entorno virtual en `modulos/e06-bot-reporte`, instala `requirements.txt`, define el token y la URL de la API en `.env` y ejecuta `main.py`; en un servidor conviene dejarlo como servicio con reinicio automático.
7. Comprueba `http://<servidor>/vigiaslp/api/v1/health`: debe responder `{"estado":"ok"}`.

## Direcciones

| Ruta | Qué abre |
|---|---|
| `/vigiaslp/` | Portal ciudadano |
| `/vigiaslp/api/v1/health` | Estado de la API |
| `/vigiaslp/docs/` | Documentación OpenAPI |
| `/vigiaslp/tablero/` | Tablero analítico |
| `/vigiaslp/moderacion/` | Consola de moderación |

## API

Rutas principales de `/api/v1`: `health`, `version`, `auth/login`, `catalogos/tipos-delito`, `reportes`, `reportes/radio`, `reportes/publicos`, `reportes/{folio}/estado`, `geo/inversa`, `geo/municipio`, `incidencia`, `incidencia/resumen`, `fuentes` y las de moderación (`moderacion/reportes`, `moderacion/auditoria`). La lista completa está en `php/docs/openapi.yaml`.

## Pruebas

| Módulo | Comando |
|---|---|
| E04 tablero | `cd modulos/e04-tablero-analitico && node --test test/` |
| E03 mapa | `cd modulos/e03-mapa-interactivo && npm test` |
| E02 portal | `cd modulos/e02-portal-web && npm test` |
| E06 + E07 bot | `cd modulos/e06-bot-reporte && python -m pytest tests -v` |
| E01 API | `php php/tests/test_api.php http://localhost/vigiaslp/api/v1` |
| E08 moderación | `php php/tests/test_e08_moderacion.php http://localhost/vigiaslp/api/v1` |

Las pruebas de la API crean reportes sintéticos en la base.

## Integración continua

- `.github/workflows/ci-e10.yml` revisa la sintaxis de todos los archivos PHP.
- `.github/workflows/ci.yml` pertenece a la versión anterior en Python y PostgreSQL y no valida el sistema en PHP.

## Reglas del proyecto

- Solo datos sintéticos en las pruebas y en la demostración; cero información personal.
- Los reportes de violencia familiar o sexual (VFS) no se guardan con ubicación y las ubicaciones públicas son aproximadas.
- Sin secretos en el repositorio: contraseñas, secreto JWT y token del bot van en `config.local.php` y `.env`.
