/* Configuración del tablero E04 con autodetección de API E01 integrada. */
(function () {
  function detectarApiBase() {
    if (typeof location === "undefined") return "http://localhost:8000/api/v1";
    const ruta = location.pathname || "";
    if (ruta.includes("/tablero/")) {
      const prefijo = ruta.replace(/\/tablero\/.*$/, "");
      return `${prefijo}/api/v1`;
    }
    return "http://localhost:8000/api/v1";
  }

  window.CONFIG = {
    API_BASE: detectarApiBase(),
    CACHE_SEGUNDOS: 900,   // 15 minutos
    DIAS_PERIODO_DEFECTO: 180,
  };
})();
