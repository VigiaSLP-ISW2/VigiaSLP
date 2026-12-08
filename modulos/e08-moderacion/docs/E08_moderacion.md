# E08 · Moderación sobre la API, la base y la seguridad centrales

Cubre RF-08.1, 08.2, 08.3, 08.4 y 08.7 de la propuesta v1.0. Diferidos: 08.5, 08.6 y 08.8.
Sin base ni API propias: usa `reporte` y `tipo_delito` (E1), `usuario` y el login JWT (E09) y una tabla nueva, `auditoria_moderacion`.

## Instalación (Windows, XAMPP)
1. Respaldar la base (manual E1, sección 5).
2. Con MySQL iniciado, desde la carpeta del proyecto, en este orden (si ya aplicaste schema, seed y e09, solo los dos últimos):

       C:\xampp\mysql\bin\mysql.exe -u root -e "source database/e09_seguridad.sql"
       C:\xampp\mysql\bin\mysql.exe -u root -e "source database/e08_moderacion.sql"
       C:\xampp\mysql\bin\mysql.exe -u root -e "source database/e08_demo.sql"

   `e08_moderacion.sql` se puede repetir. `e08_demo.sql` marca como Validados los 500 reportes sintéticos
   de `seed.sql` (con registro en bitácora) y agrega 15 pendientes, 3 de ellos duplicados.
   Si se recrea la base con `schema.sql`, borrar antes `auditoria_moderacion` y volver a aplicar.
3. `config.local.php` con `jwt_secret` (E09) y un usuario: `php database\crear_usuario.php moderador1 moderador`.
4. `C:\xampp\php\php.exe -S localhost:8000 router.php` y abrir http://localhost:8000/moderacion/
   (con Apache: http://localhost/vigiaslp/moderacion/).

## Acceso
`POST /auth/login` (E09) → token Bearer. Los endpoints `/moderacion/...` aceptan rol `moderador` o `administrador`:
sin token, token inválido o vencido = 401. La bitácora registra el usuario del token (`moderador` y `usuario_id`);
un nombre enviado en el cuerpo se ignora. Un usuario dado de baja recibe 401 aunque su token no haya vencido.
La función `exigir_moderador()` de `src/moderacion.php` es el único punto que depende de E09.

## Estados
| Valor en BD y API | Nombre en la propuesta |
|---|---|
| `pendiente` | Recibido |
| `en_revision` | En revisión |
| `validado` / `rechazado` / `duplicado` | Validado / Rechazado / Duplicado (finales) |

Transiciones: `pendiente → en_revision`; `en_revision → validado | rechazado | duplicado` (motivo obligatorio).

## Endpoints (base `/api/v1`)
| Endpoint | Acceso | Uso |
|---|---|---|
| POST /reportes | Público (E2/E6) | Ya existente: crea el reporte en `pendiente` (límite de E09) |
| GET /reportes/{folio}/estado | Público | Folio y estado |
| GET /reportes/publicos, GET /reportes, /reportes/radio | Público (E3/E4/E7) | **Cambio:** solo `validado` |
| GET /moderacion/reportes?estado=&tipo= | Moderador | Cola (ubicación exacta y descripción) |
| GET /moderacion/reportes/{folio} | Moderador | Detalle |
| POST /moderacion/reportes/{folio}/estado | Moderador | Cambio + bitácora en una transacción |
| GET /moderacion/reportes/{folio}/duplicados | Moderador | Mismo tipo, < 100 m, < 2 h |
| GET /moderacion/auditoria?folio= | Moderador | Más reciente primero |

Errores con el formato de E1: `{"error":{"codigo","mensaje"}}` (400, 401, 404, 409, 429).

## Cambios a archivos de otros equipos (acordar por issue)
- `src/reportes.php` (E1): filtro público `<> 'rechazado'` → `= 'validado'`.
- `src/helpers.php` (E09): el encabezado CORS decía `Authorization´` (con un acento al final), lo que rompe
  el preflight de clientes en otro origen; se corrigió a `Authorization`.
- `api/v1/index.php`, `router.php`, `docs/openapi.yaml`, `README.md`: rutas y documentación.
- `tests/test_api.php`: la prueba "fechas y tipo" usa un rango amplio (el reporte recién creado ya no es público).

## Pruebas
Misma computadora que la API, con las variables de E09:

    set E09_MOD_PASS=...        (opcional: E09_MOD_USER, E09_ADMIN_USER, E09_ADMIN_PASS)
    C:\xampp\php\php.exe tests\test_e08_moderacion.php http://localhost:8000/api/v1
