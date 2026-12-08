<?php
// Uso: php -S localhost:8000 router.php
$ruta = parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH) ?: '/';

if (str_starts_with($ruta, '/api/v1/')) {
    require __DIR__ . '/api/v1/index.php';
    return true;
}
if ($ruta === '/docs') {
    header('Location: /docs/');
} elseif ($ruta === '/docs/') {
    header('Content-Type: text/html; charset=utf-8');
    readfile(__DIR__ . '/docs/index.html');
} elseif ($ruta === '/moderacion') {
    header('Location: /moderacion/');
} elseif ($ruta === '/moderacion/') {
    header('Content-Type: text/html; charset=utf-8');
    readfile(__DIR__ . '/moderacion/index.html');
} elseif ($ruta === '/docs/openapi.yaml') {
    header('Content-Type: text/yaml; charset=utf-8');
    readfile(__DIR__ . '/docs/openapi.yaml');
} else {
    http_response_code(404);   // ningún otro archivo se publica
}
return true;
