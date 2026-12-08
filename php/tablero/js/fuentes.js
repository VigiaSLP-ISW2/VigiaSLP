/* Fuentes de reportes: la API de E01 */
(function () {
  "use strict";

  async function pedirJSON(url) {
    let r;
    try {
      r = await fetch(url);
    } catch (e) {
      throw new Error("No se pudo conectar con " + url);
    }
    if (!r.ok) throw new Error("Respuesta " + r.status + " de " + url);
    try {
      return await r.json();
    } catch (e) {
      throw new Error("Respuesta con formato inesperado de " + url);
    }
  }

  // API de E01: GET /reportes paginado (máximo 100 por página).
  const FuenteE01 = {
    nombre: "API de E01",
    async reportes(desde, hasta) {
      const todos = [];
      for (let pagina = 1; ; pagina++) {
        const q = new URLSearchParams({ desde, hasta, orden: "fecha", pagina, por_pagina: 100 });
        const cuerpo = await pedirJSON(`${window.CONFIG.API_BASE}/reportes?${q}`);
        if (!Array.isArray(cuerpo.datos) || !cuerpo.meta) throw new Error("Formato inesperado en /reportes");
        todos.push(...cuerpo.datos);
        if (cuerpo.datos.length === 0 || todos.length >= cuerpo.meta.total) return todos;
      }
    },
    async tipos() {
      const cuerpo = await pedirJSON(`${window.CONFIG.API_BASE}/catalogos/tipos-delito?por_pagina=100`);
      return cuerpo.datos.map((t) => ({ clave: t.clave, nombre: t.nombre }));
    },
  };

  window.Fuentes = { FuenteE01, pedirJSON };
})();
