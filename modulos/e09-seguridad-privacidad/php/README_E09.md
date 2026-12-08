\# E09 · Seguridad para la API de VigíaSLP (PHP)



Autenticación con JWT, control de acceso por roles y límite de peticiones para la API v1.0.0 de E1.



\## Qué agrega

\- `POST /api/v1/auth/login`: usuario y contraseña (Argon2id) devuelven un token Bearer HS256 con expiración (30 minutos por defecto) y el rol (`administrador` o `moderador`).

\- Alta y baja del catálogo (`POST` y `DELETE /catalogos/tipos-delito`) exigen rol `administrador`: sin token = 401, rol insuficiente = 403.

\- Límite por IP: 5 fallos de login en 15 minutos y 10 `POST /reportes` en 10 minutos; al excederlos responde 429.

\- El acceso local sin clave queda \*\*apagado\*\* (`auth\_local\_bypass` = false). Se reemplaza `admin\_key` y `X-API-Key` por `Authorization: Bearer`.



\## Archivos

\- Nuevos: `src/seguridad.php`, `database/e09\_seguridad.sql`, `database/crear\_usuario.php`.

\- Modificados: `api/v1/index.php`, `src/helpers.php`, `src/catalogo.php`, `config.example.php`, `docs/openapi.yaml`, `tests/test\_api.php`.



\## Instalación (después de `schema.sql` y `seed.sql`)

1\. Haz un respaldo de la base (ver el manual de E1).

2\. `mysql.exe -u root -e "source database/e09\_seguridad.sql"`

3\. Copia `config.example.php` como `config.local.php` y escribe en `jwt\_secret` un valor aleatorio de al menos 32 caracteres. No subas `config.local.php`.

4\. `php database\\crear\_usuario.php admin administrador` (pide una contraseña de 12 o más caracteres).

5\. Solo en desarrollo, si quieres omitir el login desde localhost: `auth\_local\_bypass => true` en `config.local.php`.



\## Pruebas

Con la API corriendo y las variables `E09\_ADMIN\_PASS` y `E09\_MOD\_PASS` definidas (usuario `moderador1` con rol `moderador`):

`php tests\\test\_api.php http://localhost:8000/api/v1`

Deben pasar las 37 comprobaciones. Las pruebas se ejecutan en la misma computadora que la API porque limpian los contadores de límite.



\## Cambios en pruebas de E1

Tres pruebas que suponían el acceso local sin clave ahora esperan 401.



\## Limitaciones conocidas

\- Un token no se puede revocar antes de que expire.

\- El límite de peticiones es por IP; detrás de un proxy habría que usar la IP real del cliente.

\- CAPTCHA: simulado, no implementado.

