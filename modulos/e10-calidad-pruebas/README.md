# E10 – Aseguramiento de calidad, pruebas e integración continua

Módulo del Equipo 10 de VigíaSLP. No agrega funciones al producto: verifica que lo que se integra funciona.

## Contenido

| Elemento | Qué hace |
| --- | --- |
| `.github/workflows/ci-e10.yml` | CI en GitHub Actions: revisa la sintaxis de todos los archivos PHP en cada push y pull request |
| `pruebas/e2e_e10.php` | Prueba de punta a punta: crea un reporte sintético y comprueba que aparece en la consulta por radio |
| `pruebas/carga_e10.php` | Prueba de carga: lleva la base a más de 10,000 reportes y mide el percentil 95 de la consulta por radio |

Los documentos del equipo (alcance, plan de pruebas, reporte de pruebas y matriz de trazabilidad) se entregan por Blackboard.

## Cómo ejecutar las pruebas

Con la API encendida (`php -S localhost:8000 router.php`), desde la carpeta del proyecto:

```
php pruebas\e2e_e10.php http://localhost:8000/api/v1
php pruebas\carga_e10.php http://localhost:8000/api/v1
```

Ajusta la ruta si el script está en otra carpeta. Ambos scripts usan solo datos sintéticos.

## Avisos

- La prueba de carga agrega miles de reportes. Haz antes un respaldo de la base y sube `limite_reportes_max` en `config.local.php`, porque la API limita `POST /reportes` por IP (error 429).
- Si la moderación (E8) deja los reportes nuevos como pendientes, el paso 4 del punta a punta fallará hasta que se incluya la validación del moderador.
- Resultados obtenidos sobre la API v1.0.0: 20 de 20 pruebas de E1, punta a punta 5 de 5 y p95 de 134.5 ms con más de 10,000 reportes.
