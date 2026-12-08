<?php
// Uso: php -S localhost:8000 router.php
// Publica la API REST (/api/v1/*) y los módulos web integrados:
//   /           -> Portal Web Ciudadano (E02 + Chatbot E06/E07)
//   /tablero/   -> Tablero Analítico (E04)
//   /moderacion/ -> Panel de Moderación (E08)
//   /docs/      -> Swagger / OpenAPI
$ruta = parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH) ?: '/';

if (str_starts_with($ruta, '/api/v1/')) {
    require __DIR__ . '/api/v1/index.php';
    return true;
}

function servir_archivo_publico(string $archivo): void {
    $ext = strtolower(pathinfo($archivo, PATHINFO_EXTENSION));
    $tipos = [
        'html'    => 'text/html; charset=utf-8',
        'css'     => 'text/css; charset=utf-8',
        'js'      => 'application/javascript; charset=utf-8',
        'json'    => 'application/json; charset=utf-8',
        'geojson' => 'application/geo+json; charset=utf-8',
        'yaml'    => 'text/yaml; charset=utf-8',
        'svg'     => 'image/svg+xml',
        'png'     => 'image/png',
    ];
    header('Content-Type: ' . ($tipos[$ext] ?? 'application/octet-stream'));
    readfile($archivo);
}

if ($ruta === '/' || $ruta === '/index.html') {
    servir_archivo_publico(__DIR__ . '/index.html');
} elseif ($ruta === '/docs') {
    header('Location: /docs/');
} elseif ($ruta === '/docs/') {
    servir_archivo_publico(__DIR__ . '/docs/index.html');
} elseif ($ruta === '/docs/openapi.yaml') {
    servir_archivo_publico(__DIR__ . '/docs/openapi.yaml');
} elseif ($ruta === '/moderacion') {
    header('Location: /moderacion/');
} elseif ($ruta === '/moderacion/') {
    servir_archivo_publico(__DIR__ . '/moderacion/index.html');
} elseif ($ruta === '/tablero' || $ruta === '/tablero/') {
    servir_archivo_publico(__DIR__ . '/tablero/tablero.html');
} elseif (preg_match('#^/(portal|tablero)/([A-Za-z0-9._/\-]+)$#', $ruta, $m) && !str_contains($m[2], '..')) {
    $base = realpath(__DIR__ . '/' . $m[1]);
    $destino = realpath(__DIR__ . '/' . $m[1] . '/' . $m[2]);
    if ($base && $destino && str_starts_with($destino, $base) && is_file($destino)) {
        servir_archivo_publico($destino);
    } else {
        http_response_code(404);
    }
} else {
    http_response_code(404);   // ningún otro archivo se publica
}
return true;
