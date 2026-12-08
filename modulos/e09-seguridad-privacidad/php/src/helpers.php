<?php
const AVISO = 'Emergencias: 911. Denuncia anónima: 089. Esta plataforma no sustituye la denuncia formal. Los datos provienen de reportes ciudadanos y no son cifras oficiales.';

function config(): array {
    static $c = null;
    if ($c === null) {
        $base  = __DIR__ . '/../';
        $local = $base . 'config.local.php';
        $c = require (is_file($local) ? $local : $base . 'config.example.php');
    }
    return $c;
}

function db(): PDO {
    static $pdo = null;
    if ($pdo === null) {
        $c = config();
        $pdo = new PDO(
            "mysql:host={$c['db_host']};dbname={$c['db_name']};charset=utf8mb4",
            $c['db_user'], $c['db_pass'],
            [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
             PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
             PDO::ATTR_EMULATE_PREPARES => false]
        );
    }
    return $pdo;
}

// Cabeceras, CORS y bitácora estructurada (sin parámetros ni cuerpo)
function iniciar(): void {
    ini_set('display_errors', '0');
    header('Content-Type: application/json; charset=utf-8');
    header('X-Content-Type-Options: nosniff');
    header('Access-Control-Allow-Origin: ' . config()['cors_origin']);
    header('Access-Control-Allow-Methods: GET, POST, DELETE, OPTIONS');
    header('Access-Control-Allow-Headers: Content-Type, Authorization´');
    $inicio = microtime(true);
    register_shutdown_function(function () use ($inicio) {
        $linea = json_encode([
            'fecha'  => date('c'),
            'metodo' => $_SERVER['REQUEST_METHOD'],
            'ruta'   => parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH),
            'estado' => http_response_code(),
            'ms'     => round((microtime(true) - $inicio) * 1000, 1),
        ]);
        @file_put_contents(__DIR__ . '/../logs/api.log', $linea . PHP_EOL, FILE_APPEND | LOCK_EX);
    });
}

function responder(array $datos, int $codigo = 200): never {
    http_response_code($codigo);
    echo json_encode($datos, JSON_UNESCAPED_UNICODE);
    exit;
}

function error_api(int $codigo, string $clave, string $mensaje): never {
    responder(['error' => ['codigo' => $clave, 'mensaje' => $mensaje]], $codigo);
}

function parametro(string $nombre): ?string {
    if (!isset($_GET[$nombre])) return null;
    if (!is_string($_GET[$nombre])) error_api(400, 'parametro_invalido', "$nombre no es válido");
    return $_GET[$nombre];
}

function numero(mixed $v, string $nombre, float $min, float $max): float {
    $n = (is_string($v) || is_int($v) || is_float($v)) ? filter_var($v, FILTER_VALIDATE_FLOAT) : false;
    if ($n === false || !is_finite($n) || $n < $min || $n > $max) {
        error_api(400, 'parametro_invalido', "$nombre falta o está fuera de rango");
    }
    return $n;
}

function entero(string $nombre, int $defecto, int $min, int $max): int {
    $v = parametro($nombre) ?? (string)$defecto;
    $n = filter_var($v, FILTER_VALIDATE_INT, ['options' => ['min_range' => $min, 'max_range' => $max]]);
    if ($n === false) error_api(400, 'parametro_invalido', "$nombre debe ser un entero entre $min y $max");
    return $n;
}

function fecha(mixed $v, string $formato, string $nombre): DateTimeImmutable {
    $f = is_string($v) ? DateTimeImmutable::createFromFormat('!' . $formato, $v) : false;
    if (!$f || $f->format($formato) !== $v) error_api(400, 'parametro_invalido', "$nombre debe usar el formato $formato");
    return $f;
}

function cuerpo_json(): array {
    $d = json_decode(file_get_contents('php://input'), true);
    if (!is_array($d)) error_api(400, 'json_invalido', 'El cuerpo debe ser JSON válido');
    return $d;
}

// En tu propia compu (php -S y localhost) no se pide clave.
// El origen se revisa para que otra página web no pueda usar tu API local.
function es_local(): bool {
    $host = $_SERVER['HTTP_HOST'] ?? '';
    $origen = $_SERVER['HTTP_ORIGIN'] ?? '';
    return PHP_SAPI === 'cli-server'
        && in_array($_SERVER['REMOTE_ADDR'] ?? '', ['127.0.0.1', '::1'], true)
        && preg_match('/^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$/D', $host)
        && ($origen === '' || $origen === "http://$host");
}

