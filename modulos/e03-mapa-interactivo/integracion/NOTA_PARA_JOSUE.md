# Entrega E03 para integración

- Rama: `feature/e03-mapa-interactivo`
- Módulo: `modulos/e03-mapa-interactivo/`
- Demo: ejecutar `python -m http.server 5500` desde la raíz del repo y abrir `/modulos/e03-mapa-interactivo/demo/`
- Pruebas: `cd modulos/e03-mapa-interactivo && npm test`
- E02: contrato revisado, incluyendo `latitud`/`longitud`, `codigo` y `seleccion`.
- Integrar en E02: copiar JS/CSS a un path público (`portal/vendor/e03-mapa/`) y cambiar solo el export en `portal/src/mapa/index.js` a `../../vendor/e03-mapa/mapa-e03.js`.
- Marcadores: E02 llama `mostrarReportes()` con reportes ya publicados. El mapa NO hace `fetch` a E01.
- Opcional: E04/E05 mediante `mostrarColonias(geojson, agregados)`, fuera del contrato mínimo.
- Todavía NO se probó de extremo a extremo dentro del portal ni con la API activa.
