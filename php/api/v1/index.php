<?php
require __DIR__ . '/../../src/helpers.php';
require __DIR__ . '/../../src/seguridad.php';
require __DIR__ . '/../../src/correo.php';
require __DIR__ . '/../../src/evidencias.php';
require __DIR__ . '/../../src/catalogo.php';
require __DIR__ . '/../../src/reportes.php';
require __DIR__ . '/../../src/moderacion.php';
require __DIR__ . '/../../src/incidencia.php';

date_default_timezone_set('America/Mexico_City');
iniciar();

$metodo = $_SERVER['REQUEST_METHOD'];
$uri    = parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH) ?: '';
$pos    = strpos($uri, '/api/v1');
$ruta   = $pos === false ? '' : (rtrim(substr($uri, $pos + 7), '/') ?: '/');

if ($metodo === 'OPTIONS') {
    http_response_code(204);
    exit;
}

try {
    if ($metodo === 'GET' && $ruta === '/health') {
        db()->query('SELECT 1');
        responder(['estado' => 'ok']);
    }
    if ($metodo === 'GET' && $ruta === '/version') {
        responder(['version' => '1.0.0', 'api' => 'v1']);
    }
    if ($ruta === '/catalogos/tipos-delito') {
        if ($metodo === 'GET')  listar_tipos();
        if ($metodo === 'POST') alta_tipo();
    }
    if ($metodo === 'DELETE' && preg_match('#^/catalogos/tipos-delito/([A-Z]{3})$#', $ruta, $c)) {
        baja_tipo($c[1]);
    }
    if ($ruta === '/reportes') {
        if ($metodo === 'GET')  listar_reportes(false);
        if ($metodo === 'POST') { limitar_creacion_reportes(); crear_reporte(); }
    }
    if ($metodo === 'GET' && $ruta === '/reportes/radio') listar_reportes(true);
    if ($metodo === 'GET' && $ruta === '/geo/inversa')    geo_inversa();
    if ($metodo === 'POST' && $ruta === '/auth/login')    iniciar_sesion();

    // E08 · Moderación
    if ($metodo === 'GET' && $ruta === '/reportes/publicos') listar_reportes(false);
    if ($metodo === 'GET' && preg_match('#^/reportes/([^/]+)/estado$#', $ruta, $c)) estado_publico($c[1]);
    if ($metodo === 'GET' && $ruta === '/moderacion/reportes') cola_moderacion();
    if ($metodo === 'GET' && $ruta === '/moderacion/auditoria') consultar_auditoria();
    if ($metodo === 'GET' && $ruta === '/moderacion/correo-diagnostico') diagnostico_correo_moderacion();
    if ($metodo === 'GET' && preg_match('#^/moderacion/reportes/([^/]+)/evidencias/(\d+)$#', $ruta, $c)) {
        servir_evidencia_moderacion($c[1], (int)$c[2]);
    }
    if (preg_match('#^/moderacion/reportes/([^/]+)(/estado|/duplicados)?$#', $ruta, $c)) {
        $sub = $c[2] ?? '';
        if ($metodo === 'GET' && $sub === '')            detalle_moderacion($c[1]);
        if ($metodo === 'POST' && $sub === '/estado')    cambiar_estado($c[1]);
        if ($metodo === 'GET' && $sub === '/duplicados') posibles_duplicados($c[1]);
    }

    // E05 · Datos oficiales (SESNSP) y cartografía municipal (solo lectura)
    if ($metodo === 'GET' && $ruta === '/incidencia')         listar_incidencia_oficial();
    if ($metodo === 'GET' && $ruta === '/incidencia/resumen') resumen_incidencia_oficial();
    if ($metodo === 'GET' && $ruta === '/fuentes')            listar_fuentes_oficiales();
    if ($metodo === 'GET' && $ruta === '/geo/municipio')      geo_municipio_oficial();

    error_api(404, 'no_encontrado', 'Ruta o método no disponible');
} catch (Throwable $e) {
    error_log($e->getMessage());
    error_api(500, 'error_interno', 'Error interno del servidor');
}
