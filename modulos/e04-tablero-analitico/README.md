# Tablero de incidencia · E04 

Página HTML y JavaScript. Le pide los reportes a la API de E01 y calcula
el conteo por colonia y tipo (RF-04.1), el Top de colonias (RF-04.2), la tendencia mensual con su variación
(RF-04.3), el tablero con filtros (RF-04.7) y la exportación a CSV (RF-04.8) en el navegador.

## Cómo ejecutarlo modularmente

1. Deja corriendo la API de E01 (carpeta `php`): `C:\xampp\php\php.exe -S localhost:8000 router.php`
2. En esta carpeta, sirve la página en el puerto **5173**:
   `C:\xampp\php\php.exe -S localhost:5173`
3. Abre http://localhost:5173/tablero.html

Para ver la página sin la API de E01, usa los datos de demostración: http://localhost:5173/tablero.html?fuente=demo

## Uso del puerto 5173

E01 solo permite peticiones desde la dirección de su archivo `config.local.php` (`cors_origin`), que por defecto es `http://localhost:5173`. Si se necesita otro puerto, cambia ese valor en `config.local.php` de E01.
Si la API de E01 está en otra dirección, cambia `API_BASE` en `js/config.js`.

## Archivos

| Archivo | Para qué sirve |
|---|---|
| `tablero.html`, `estilo.css` | La página |
| `js/calculos.js` | Los indicadores (funciones puras) y las reglas de privacidad |
| `js/fuentes.js` | Lectura de la API de E01 |
| `js/tablero.js` | Filtros, indicadores resumen gráficas, tabla y exportación a CSV |
|js/agregadosEnVivo.js | Funcion para E03: total de incidentes por colonia|
| `js/config.js` | Dirección de la API de E01 |
|datos/ |Polígonos de colonias de E05 (colonias_e05.geojson), colonias provisionales y datos de demostración|
| `vendor/chart.umd.js` | Chart.js (copia local, funciona sin internet) |
| `test/calculos.test.js` | 20 pruebas con resultado conocido |


## Reglas de privacidad

- No se muestra una celda con menos de 3 reportes.
- No se incluyen reportes de tipo VFS ni rechazados.
- Los reportes sin coordenadas (FRA) cuentan solo en el total por tipo.
- Toda pantalla muestra periodo, muestra y la leyenda: "Datos de reportes ciudadanos; no constituyen una cifra oficial."
