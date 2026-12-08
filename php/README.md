# VigíaSLP · API (Equipo 1)
PHP 8.1+ y MariaDB (XAMPP).

## Instalación
1. Copia la carpeta `vigiaslp` en `C:\xampp\htdocs\`.
2. Inicia Apache y MySQL en XAMPP.
3. En Workbench ejecuta `database/schema.sql` y después `database/seed.sql`.
   **schema.sql borra las tablas existentes de VigíaSLP.**
4. Copia `config.example.php` como `config.local.php` y ajusta los datos.
5. Abre http://localhost/vigiaslp/api/v1/health
6. Documentación: http://localhost/vigiaslp/docs/ (Swagger UI requiere internet).

## Ejecutar desde cualquier carpeta (sin Apache)
Con MySQL iniciado, desde la carpeta del proyecto:

    C:\xampp\php\php.exe -S localhost:8000 router.php

API: http://localhost:8000/api/v1/health · Documentación: http://localhost:8000/docs/
Es un servidor solo para desarrollo.

## Permisos
Con `router.php` y desde `localhost`, el alta y la baja no piden clave. Desde otra
computadora, otro origen o con Apache se necesita `admin_key`. No uses un túnel ni un
proxy hacia el servidor de desarrollo: las peticiones podrían parecer locales.

## Pruebas
    C:\xampp\php\php.exe tests\test_api.php http://localhost/vigiaslp/api/v1
Se ejecutan desde la carpeta del proyecto y crean un reporte sintético cada vez.

## Decisiones de privacidad
- Las consultas públicas usan una ubicación redondeada a 3 decimales (radio aproximado).
- La descripción no se publica.
- FRA no muestra coordenadas; solo aparece sin filtro espacial o por colonia.
- VFS no se guarda; se orienta a pedir atención.
- Solo se muestran reportes en estado `validado` (E08 moderación).

## Pendientes
- Autenticación y roles (E9), límite de peticiones y HTTPS. Usar solo en red de confianza con datos sintéticos.
- Cartografía real de colonias y AGEB (la incluida es ficticia).
- Cobertura mínima de 60 % (PHPUnit y medidor de cobertura) y CI.
- Prueba de rendimiento: 10,000 reportes, percentil 95 menor a 500 ms.
- Entorno staging y documentos del proyecto.

## Módulo E08 · Moderación
Panel y endpoints sobre esta API y base, con la sesión de E09. Ver `docs/E08_moderacion.md`.
Orden de scripts: `schema.sql`, `seed.sql`, `e09_seguridad.sql`, `e08_moderacion.sql` y, para demostración, `e08_demo.sql`.
Panel: http://localhost:8000/moderacion/ · Pruebas: `php tests\test_e08_moderacion.php http://localhost:8000/api/v1`

## Módulo E05 · Datos oficiales y cartografía real (INEGI / RMGIR / SESNSP)
Scripts SQL adicionales (después de E01/E09/E08): `e05_fuentes.sql`, `e05_carga.sql`, `e05_limpieza.sql`, `e05_incidencia.sql`, `e05_equivalencias.sql` y `e05_bitacora.sql`.
Endpoints de solo lectura: `GET /api/v1/incidencia`, `GET /api/v1/incidencia/resumen`, `GET /api/v1/fuentes` y `GET /api/v1/geo/municipio`.
Pruebas: `php tests\test_e05.php http://localhost/vigiaslp/api/v1`
