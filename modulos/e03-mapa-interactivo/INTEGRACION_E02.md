# Contrato para E02 — Propuesta de integración E03

Este ZIP se creó desde una copia de `main` del 4 de diciembre de 2026. **No se incluyó ningún archivo real de `portal/`**, ni `portal/src/mapa/contrato.js`. Lo siguiente es un ejemplo basado en los métodos descritos por E02/E01, no una integración validada con su código.

## Ubicación del módulo en el monorepo

```
modulos/e03-mapa-interactivo/src/mapa-e03.js
modulos/e03-mapa-interactivo/src/mapa-e03.css
modulos/e03-mapa-interactivo/datos/colonias_finales.geojson
modulos/e03-mapa-interactivo/datos/municipio_procesado.geojson
```

## Contrato que exporta

`import { crearMapa } from 'RUTA_RELATIVA/src/mapa-e03.js'`

| Método | Uso desde E02 |
|---|---|
| `crearMapa(contenedor,opciones)` | Crea mapa Leaflet; requiere librería Leaflet cargada como `window.L` o `opciones.Leaflet` |
| `mostrarReportes(puntos)` | Recibe del portal únicamente reportes publicables con coordenadas aproximadas |
| `alCambiarArea(fn)` | Registra callback con bbox `[minLon,minLat,maxLon,maxLat]`; devuelve función de cancelación |
| `area()` | Devuelve bbox actual |
| `alSeleccionar(fn)` | Recibe selección de pin `{lat,lon}` (o `(lat,lon)` según longitud declarada de la función); devuelve función de cancelación |
| `marcarSeleccion(lat,lon)` | Actualiza el pin único de selección |
| `destruir()` | Quita el mapa y sus listeners |
| `mostrarColonias(geojson,agregados)` | Extensión opcional para coropletas por `properties.clave` |
| `mostrarLimiteMunicipal(geojson)` | Extensión opcional |
| `activarDensidad(boolean)` | Extensión opcional |

## Preparar el portal

- Cargar Leaflet 1.9.4 CSS/JS e incluir `mapa-e03.css` en la página donde se use el mapa.
- Reservar un contenedor de altura >300 px: `<div id="mapa-ciudadano" style="height:450px"></div>`.
- Importar el módulo en la pantalla que ya utiliza el mapa provisional, ajustando la ruta relativa.
- **No** reemplazar el contrato real hasta inspeccionarlo. No editarlo sin coordinar con E02.
- Si el portal sirve los GeoJSON como estáticos, copiar `datos/*.geojson` a su carpeta pública; el portal debe descargarlos antes de llamar a `mostrarColonias`.

```js
import { crearMapa } from 'RUTA_REAL/modulos/e03-mapa-interactivo/src/mapa-e03.js';
// Ejemplo: sustituir RUTA_REAL por la ruta relativa real dentro del portal.
const visor = crearMapa(document.getElementById('mapa-ciudadano'), {centro: [22.1565,-100.9855], zoom: 12});
visor.mostrarReportes(puntosPublicadosQueEntregaE02);
const cancelarArea = visor.alCambiarArea(bbox => {
  // El portal decide cuándo consultar E01 con bbox.
});
const cancelarPin = visor.alSeleccionar(({lat,lon}) => {
  // El portal usa lat/lon en el formulario del reporte.
});
// En la limpieza de la pantalla:
cancelarArea(); cancelarPin(); visor.destruir();
```

## Integración real con E01 y E04

- **E01:** el portal es responsable de consultar `/api/v1/reportes?bbox=...` con CORS autorizado. Entrega solo PUBLICADO y coordenadas ofuscadas. El componente E03 no hace `fetch`, ni toca el backend.
- **E04:** quien integra el portal usa `agregadosEnVivo()` de `modulos/e04-tablero-analitico/js/agregadosEnVivo.js` (una vez esté en la rama), o el JSON exportado por E04 si E01 no está disponible; le pasa su respuesta a `mostrarColonias(geojson, agregados)`. Las celdas con menos de 3 no se muestran como cero.
- **E05:** cruzar `colonia_id` de los agregados de E04 con `feature.properties.clave` del archivo `colonias_finales.geojson`, nunca por nombre. Algunas colonias pueden quedar como “sin datos suficientes”.
- **E06/E07:** no necesitan ejecutar servidor E03. El mapa está destinado al portal E02. Los enlaces externos son decisión del portal.

## Seguridad y límites

- El componente filtra adicionalmente estados no públicos y tipos FRA/VFS; el servidor debe filtrar primero. No pasar PII, coordenadas exactas ni reportes pendientes al cliente público.
- La densidad es una representación aproximada por celdas, no un heatmap con kernel GIS.
- La demo contiene reportes y agregados sintéticos. No equivale a integración E2E con E01/E02/E04.
- No afirmamos haber verificado compatibilidad exacta con `contrato.js` porque **no está en la copia de main**.

## Integración concreta con la rama de E02 (sin tocarla desde E03)

En GitHub el archivo real está en:
`modulos/e02-portal-web/vigiaslp-portal-local/portal/src/mapa/index.js`.

Josué/E02 puede copiar `src/mapa-e03.js` y `src/mapa-e03.css` a:
`modulos/e02-portal-web/vigiaslp-portal-local/portal/vendor/e03-mapa/`.

Y sustituir en su `src/mapa/index.js` solo la línea del export:

```js
export { crearMapa } from '../../vendor/e03-mapa/mapa-e03.js';
```

Asegurar que `index.html` incluya `vendor/e03-mapa/mapa-e03.css`, y que cargue
Leaflet 1.9.4 desde `portal/vendor/` como global `L` (ya está provisto por E02).

El wrapper `src/ui/comunes.js` NO debe cambiar: el E03 ya recibe `{seleccion}` y
devuelve `{latitud,longitud}`. Para choropletas E04/E05, quien integra el portal
deberá obtener los datos y pasarlos al método opcional `mostrarColonias()`.

**No copiar la base de datos de E01 dentro de E03**: el mapa consume únicamente
reportes públicos preparados por E02.
