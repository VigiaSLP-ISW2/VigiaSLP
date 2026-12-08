# E03 — Mapa interactivo y visualización geoespacial

**Estado: implementación funcional de demostración, validada contra los nombres de campos del contrato real E02 del 4 de diciembre de 2026; todavía NO probada dentro del portal.**

Módulo JavaScript ES (sin React ni compilación). Recibe reportes publicables que el portal ya consultó y validó; el componente de mapa **no llama a E01 ni a E04**. Dibuja marcadores, agrupaciones simples por cuadrícula, densidad aproximada, leyenda, selección por pin y cartografía GeoJSON de E05.

## Probar la demostración en este repositorio

Desde la raíz del repositorio, ejecutar:

```bash
python -m http.server 5500
```

Abrir: `http://localhost:5500/modulos/e03-mapa-interactivo/demo/`

Requiere conexión a internet para Leaflet 1.9.4 desde un CDN y el mapa base de OSM. No requiere Python más allá del servidor estático, ni Docker, XAMPP, PHP o una API activa. Las cifras son sintéticas y el agregado de E04 en `demo/data/` es **SIMULADO**.

Pruebas de lógica (Node 18+ recomendado):

```bash
cd modulos/e03-mapa-interactivo
npm test
```

## Archivos

- `src/mapa-e03.js`: `crearMapa(contenedor, opciones)` y métodos del contrato compartido verbalmente.
- `src/mapa-e03.css`: estilos.
- `datos/colonias_finales.geojson`: 647 polígonos candidatos RMGIR, procesados por E05; no son datos oficiales INEGI.
- `datos/municipio_procesado.geojson`: límite municipal de E05.
- `demo/`: demostración con 130 incidentes **sintéticos** y agregados E04 simulados.
- `integracion/ejemplo-e02.js`: adaptador ilustrativo, que recibe datos preparados por E02.
- `tests/`: pruebas unitarias de normalización, contratos y archivos geográficos.
- `INTEGRACION_E02.md`: manual específico para E02 e integración con el portal.

## Método de integración

```js
import { crearMapa } from './src/mapa-e03.js';
const visor = crearMapa(document.querySelector('#contenedor-mapa'), {datosSinteticos: true});
visor.mostrarReportes(reportesPublicosOfuscados);
// Cuando termina la pantalla: visor.destruir();
```

Para pintar polígonos, E02 obtiene GeoJSON y agregados fuera del componente y llama `mostrarColonias(geojson, agregados)`; el mapa no efectúa peticiones HTTP. Los agregados reales de E04 todavía deben conectarse externamente. La versión del código E04 **no estaba en el ZIP de main** recibido.

## Pendientes

1. Obtener `portal/src/mapa/contrato.js` desde la rama `feature/e02-portal-web` (no existe en este ZIP).
2. Comparar firma exacta de callbacks/opciones; adaptar si difiere y ejecutar pruebas dentro del portal.
3. Entregar E03 al portal en un PR revisado; no sobrescribir código de E02.
4. Recibir reportes públicos desde E01 a través de E02. Validar CORS en el portal si el navegador consulta E01.
5. Cargar la función real `agregadosEnVivo()` de E04 desde su propia rama, en el portal/integrador, para las coropletas; **no** importarla dentro del mapa.
6. Medir rendimiento, accesibilidad y compatibilidad móvil dentro del portal real.

Aviso: los reportes ciudadanos no son cifras oficiales. La plataforma no sustituye al 911 ni al 089.

## Contrato real E02 verificado en GitHub

Rama `feature/e02-portal-web`, ruta
`modulos/e02-portal-web/vigiaslp-portal-local/portal/src/mapa/contrato.js`:

- Opciones: `{ latitud, longitud, zoom, seleccion }`.
- Punto: `{ id, latitud, longitud, titulo, codigo, fecha, colonia }`.
- Selección: callback con `{ latitud, longitud }`, solo si `seleccion: true`.
- El visor NO consulta la API: E02 proporciona reportes publicables.

El punto de intercambio es `portal/src/mapa/index.js`, pero el portal se publica desde
su propio directorio raíz; importar `../../../..` hasta `modulos/e03-...` desde el
navegador NO funcionará si el servidor web no expone esa ruta. El integrador debe
copiar el JS y CSS del E03 a una carpeta servida por el portal, por ejemplo
`portal/vendor/e03-mapa/`, y actualizar `src/mapa/index.js` para exportar desde allí.
No modificar la rama de E02 sin coordinación con su responsable.
