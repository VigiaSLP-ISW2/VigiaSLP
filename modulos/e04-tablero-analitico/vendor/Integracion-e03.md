# Cómo usa E03 los agregados de E04 (sin copiar código)

E04 entrega una función, `agregadosEnVivo()`, que consulta la API de E01, aplica las reglas de privacidad y devuelve el total de incidentes por colonia. **No hay que copiar cálculos ni levantar otro servidor**: se importa directo del repo.

Archivos que se usan (todos en `modulos/e04-tablero-analitico/`):

| Archivo | Para qué |
|---|---|
| `js/agregadosEnVivo.js` | La función que E03 llama |
| `js/calculos.js` | Lo importa `agregadosEnVivo.js` solo. No se toca ni se llama a mano |
| `datos/colonias_e05.geojson` | Polígonos de E05 (el mismo que ya usa E03 para el mapa) |

## Qué devuelve

```json
{ "periodo": {"desde": "2026-06-01", "hasta": "2026-12-03"}, "sinteticos": true, "fuente": "API de E01",
  "leyenda": "Datos de reportes ciudadanos; no constituyen una cifra oficial.",
  "minimo_por_celda": 3, "generado": "...",
  "colonias": [ { "colonia_id": "RMGIR2020-72716", "colonia": "BALCONES DEL VALLE", "total": 75 } ] }
```

## Parámetros (todos opcionales)

| Parámetro | Por defecto | Para qué |
|---|---|---|
| `apiBase` | `http://localhost:8000/api/v1` | Dirección de la API de E01 |
| `coloniasUrl` | `/colonias_e05.geojson` | Dónde se sirve el GeoJSON de E05 |
| `desde`, `hasta` | últimos `dias` hasta hoy | Periodo, formato `"AAAA-MM-DD"` |
| `dias` | `180` | Duración si no se manda `desde` |
| `sinteticos` | `true` | Marca si los datos son de prueba |

## Antes de empezar (aplica a las dos opciones)

1. **E01 encendida**: `C:\xampp\php\php.exe -S localhost:8000 router.php` en la carpeta `php`.
2. **CORS**: E01 solo acepta peticiones del origen que dice `cors_origin` en su `config.local.php` (por defecto `http://localhost:5173`). Si el front de E03 corre en otro puerto, hay que poner ese origen ahí.
3. **El GeoJSON debe ser accesible por URL** desde la página de E03 (ver cada opción).

---

## Opción A: HTML + CSS + JavaScript (sin framework)

`agregadosEnVivo.js` es un módulo ES, así que se carga con `type="module"` (no con un `<script>` normal). Hay que servir la página con un servidor local, no abrirla con doble clic (`file://` bloquea los módulos). Por ejemplo, desde la carpeta que contiene tanto la página de E03 como `modulos/`:

```
C:\xampp\php\php.exe -S localhost:5173
```

**HTML**

```html
<link rel="stylesheet" href="estilo.css">

<h2>Incidentes por colonia</h2>
<p id="estado">Cargando…</p>
<ul id="lista-colonias"></ul>
<p id="leyenda" class="pie"></p>

<script type="module" src="agregados.js"></script>
```

**CSS** (ejemplo mínimo, E03 pone el suyo)

```css
.pie { font-size: 11px; font-style: italic; color: #555; }
#lista-colonias li { display: flex; justify-content: space-between; max-width: 420px; }
```

**JavaScript** (`agregados.js`)

```js
// La ruta es relativa a ESTE archivo; ajustarla a donde esté en el repo.
import { agregadosEnVivo } from "../modulos/e04-tablero-analitico/js/agregadosEnVivo.js";

const estado = document.getElementById("estado");

try {
  const datos = await agregadosEnVivo({
    coloniasUrl: "/modulos/e04-tablero-analitico/datos/colonias_e05.geojson",
  });

  const ul = document.getElementById("lista-colonias");
  ul.replaceChildren(...datos.colonias.map((c) => {
    const li = document.createElement("li");
    li.textContent = `${c.colonia}: ${c.total}`;
    return li;
  }));

  document.getElementById("leyenda").textContent =
    datos.leyenda + (datos.sinteticos ? " Datos de prueba." : "");
  estado.textContent = `Periodo: ${datos.periodo.desde} a ${datos.periodo.hasta}`;
} catch (e) {
  estado.textContent = "No se pudieron cargar los datos: " + e.message;
}
```

**Colorear el mapa (Leaflet)**: cruzar por `colonia_id` = `feature.properties.clave`, no por nombre.

```js
const totalPorId = new Map(datos.colonias.map((c) => [c.colonia_id, c.total]));
const geojson = await (await fetch("/modulos/e04-tablero-analitico/datos/colonias_e05.geojson")).json();

L.geoJSON(geojson, {
  style: (f) => {
    const total = totalPorId.get(f.properties.clave);
    return { fillOpacity: 0.7, weight: 1,
             fillColor: total === undefined ? "#cccccc" : total > 20 ? "#b30000" : total > 10 ? "#e34a33" : "#fdbb84" };
  },
  onEachFeature: (f, capa) => {
    const total = totalPorId.get(f.properties.clave);
    capa.bindTooltip(`${f.properties.nombre}: ${total ?? "sin datos suficientes"}`);
  },
}).addTo(mapa);
```

---

## Opción B: React + Vite

**1. Permitir que Vite lea fuera de su carpeta** (el módulo de E04 está fuera del proyecto de E03). En `vite.config.js`:

```js
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: { fs: { allow: ["../.."] } },   // ajustar los ".." según dónde esté el proyecto en el repo
});
```

**2. Servir el GeoJSON.** Vite sirve solo `public/` como URL. Dos formas:
- Copiar `colonias_e05.geojson` a `public/` del proyecto de E03 y usar `coloniasUrl: "/colonias_e05.geojson"` (es el valor por defecto), o
- Si E03 ya importa el GeoJSON para su mapa, reutilizar ese mismo archivo, que es el de E05.

**3. Hook** (`src/hooks/useAgregados.js`)

```jsx
import { useEffect, useState } from "react";
// Ajustar la ruta relativa según dónde esté este archivo dentro del repo.
import { agregadosEnVivo } from "../../../e04-tablero-analitico/js/agregadosEnVivo.js";

export function useAgregados(opciones = {}) {
  const [datos, setDatos] = useState(null);
  const [error, setError] = useState(null);
  const clave = JSON.stringify(opciones);

  useEffect(() => {
    let vigente = true;
    setDatos(null);
    setError(null);
    agregadosEnVivo(opciones)
      .then((d) => vigente && setDatos(d))
      .catch((e) => vigente && setError(e.message));
    return () => { vigente = false; };
  }, [clave]);

  return { datos, error, cargando: !datos && !error };
}
```

**4. Componente** (`src/components/IncidentesPorColonia.jsx`)

```jsx
import { useAgregados } from "../hooks/useAgregados";

export default function IncidentesPorColonia({ desde, hasta }) {
  const { datos, error, cargando } = useAgregados({ desde, hasta });

  if (cargando) return <p>Cargando…</p>;
  if (error) return <p>No se pudieron cargar los datos: {error}</p>;

  return (
    <section>
      <h2>Incidentes por colonia</h2>
      <ul>
        {datos.colonias.map((c) => (
          <li key={c.colonia_id}>{c.colonia}: {c.total}</li>
        ))}
      </ul>
      <p style={{ fontSize: 11, fontStyle: "italic" }}>
        {datos.leyenda}{datos.sinteticos ? " Datos de prueba." : ""}
      </p>
    </section>
  );
}
```

**5. Colorear el mapa (react-leaflet)**: cruzar por `colonia_id` = `feature.properties.clave`.

```jsx
import { MapContainer, TileLayer, GeoJSON } from "react-leaflet";
import coloniasGeoJSON from "../datos/colonias_e05.geojson?json"; // o el import/fetch que ya use E03
import { useAgregados } from "../hooks/useAgregados";

export default function MapaIncidentes() {
  const { datos } = useAgregados();
  if (!datos) return <p>Cargando…</p>;

  const totalPorId = new Map(datos.colonias.map((c) => [c.colonia_id, c.total]));
  const color = (t) => t === undefined ? "#cccccc" : t > 20 ? "#b30000" : t > 10 ? "#e34a33" : "#fdbb84";

  return (
    <MapContainer center={[22.15, -100.98]} zoom={12} style={{ height: 500 }}>
      <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
      <GeoJSON
        data={coloniasGeoJSON}
        style={(f) => ({ fillColor: color(totalPorId.get(f.properties.clave)), fillOpacity: 0.7, weight: 1 })}
        onEachFeature={(f, capa) => {
          const t = totalPorId.get(f.properties.clave);
          capa.bindTooltip(`${f.properties.nombre}: ${t ?? "sin datos suficientes"}`);
        }}
      />
    </MapContainer>
  );
}
```
(La importación del GeoJSON depende de cómo lo cargue E03 hoy; lo importante es que sea el mismo de E05.)

---

## Reglas que E03 debe respetar

- Cruzar por `colonia_id` = `feature.properties.clave`. **No cruzar por nombre**: hay colonias con el mismo nombre.
- Las colonias con menos de 3 reportes **no vienen** en la respuesta. Pintarlas como "sin datos suficientes" (gris), no como cero.
- Mostrar siempre `leyenda`. Si `sinteticos` es `true`, indicar que son datos de prueba.
- Usar siempre `agregadosEnVivo()`; no llamar `/reportes` directo ni reescribir los cálculos. Así se respetan las reglas de privacidad (mínimo 3 por celda, sin VFS ni rechazados).
- No modificar `calculos.js` ni `agregadosEnVivo.js`. Si hace falta un cambio, avisar a E04.

## Si algo falla

| Síntoma | Causa probable |
|---|---|
| Error de CORS en consola | El puerto del front de E03 no coincide con `cors_origin` de E01 |
| `Failed to fetch` | E01 apagada o `apiBase` incorrecta |
| `Respuesta 404 de .../colonias_e05.geojson` | `coloniasUrl` no apunta a un archivo servido (revisar `public/` o la ruta) |
| Vite: "outside of Vite serving allow list" | Falta `server.fs.allow` en `vite.config.js` |
| HTML: error de módulos / pantalla en blanco | Se abrió con `file://`; servir con un servidor local y usar `type="module"` |