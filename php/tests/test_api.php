<?php
// Uso: php tests/test_api.php http://localhost:8000/api/v1
// Crea un reporte sintético en cada ejecución.
// Pruebas E09 (autenticación, roles y límites de tasa): antes de ejecutar, en la misma ventana
// de PowerShell, define $env:E09_ADMIN_PASS y $env:E09_MOD_PASS (opcional E09_ADMIN_USER y
// E09_MOD_USER). Se ejecuta en la misma computadora que la API: usa src/ para forjar tokens
// de prueba y limpiar los contadores de límite.
require __DIR__ . '/../src/helpers.php';
require __DIR__ . '/../src/seguridad.php';

$base = rtrim($argv[1] ?? 'http://localhost/vigiaslp/api/v1', '/');
$fallas = 0;
$adminUser = getenv('E09_ADMIN_USER') ?: 'admin';
$adminPass = getenv('E09_ADMIN_PASS') ?: '';
$modUser   = getenv('E09_MOD_USER') ?: 'moderador1';
$modPass   = getenv('E09_MOD_PASS') ?: '';

function pedir(string $url, string $metodo = 'GET', ?array $cuerpo = null, string $extra = ''): array {
    $ctx = stream_context_create(['http' => [
        'method' => $metodo, 'ignore_errors' => true, 'timeout' => 10,
        'header' => "Content-Type: application/json\r\n" . ($extra === '' ? '' : "$extra\r\n"),
        'content' => $cuerpo === null ? '' : json_encode($cuerpo)]]);
    $r = @file_get_contents($url, false, $ctx);
    if ($r === false) { echo "Sin conexión: $url\n"; exit(1); }
    preg_match('/\s(\d{3})/', $http_response_header[0], $m);
    return [(int)$m[1], json_decode($r, true)];
}

function revisar(string $nombre, bool $ok): void {
    global $fallas;
    echo ($ok ? 'OK    ' : 'FALLA ') . $nombre . PHP_EOL;
    if (!$ok) $fallas++;
}

function limpiar_limites(): void {
    try {
        db()->exec('DELETE FROM limite_tasa');
    } catch (Throwable $e) {
        echo "AVISO: no se pudieron limpiar los contadores de límite\n";
    }
}

limpiar_limites();

[$c] = pedir("$base/health");
revisar('health', $c === 200);
[$c, $r] = pedir("$base/version");
revisar('version', $c === 200 && $r['api'] === 'v1');
[$c, $r] = pedir("$base/catalogos/tipos-delito");
revisar('catálogo', $c === 200 && count($r['datos']) >= 12);

// ---- E09: control de acceso sin sesión ----
[$c] = pedir("$base/catalogos/tipos-delito", 'POST', ['clave' => 'ZZZ']);
revisar('alta sin token = 401', $c === 401);
[$c] = pedir("$base/catalogos/tipos-delito/QQQ", 'DELETE');
revisar('baja sin token = 401', $c === 401);
[$c] = pedir("$base/catalogos/tipos-delito", 'POST', ['clave' => 'ZZZ'], 'Origin: http://otro.example');
revisar('otro origen sin token = 401', $c === 401);
[$c] = pedir("$base/catalogos/tipos-delito", 'POST', ['clave' => 'ZZZ'], 'Authorization: Bearer abc.def.ghi');
revisar('token mal formado = 401', $c === 401);
$vencido = jwt_emitir(1, 'administrador', -60);
[$c] = pedir("$base/catalogos/tipos-delito", 'POST', ['clave' => 'ZZZ'], "Authorization: Bearer $vencido");
revisar('token vencido = 401', $c === 401);
$sinFirma = b64u(json_encode(['alg' => 'none', 'typ' => 'JWT'])) . '.'
    . b64u(json_encode(['sub' => 1, 'rol' => 'administrador', 'iat' => time(), 'exp' => time() + 600])) . '.';
[$c] = pedir("$base/catalogos/tipos-delito", 'POST', ['clave' => 'ZZZ'], "Authorization: Bearer $sinFirma");
revisar('token con algoritmo "none" = 401', $c === 401);

// ---- E09: login ----
[$c] = pedir("$base/auth/login", 'POST', ['usuario' => 'noexiste', 'password' => 'incorrecta-123456']);
revisar('login con credenciales incorrectas = 401', $c === 401);
[$c] = pedir("$base/auth/login", 'POST', ['usuario' => 'x']);
revisar('login sin password = 400', $c === 400);

// ---- E09: administrador ----
if ($adminPass === '') {
    echo "OMITIDA  pruebas de administrador (define E09_ADMIN_PASS)\n";
} else {
    [$c, $r] = pedir("$base/auth/login", 'POST', ['usuario' => $adminUser, 'password' => $adminPass]);
    $tokenAdmin = $r['token'] ?? '';
    revisar('login administrador = 200 con token', $c === 200 && substr_count($tokenAdmin, '.') === 2
        && ($r['rol'] ?? '') === 'administrador' && ($r['expira_en'] ?? 0) > 0);
    $auth = "Authorization: Bearer $tokenAdmin";
    [$c] = pedir("$base/catalogos/tipos-delito", 'POST', ['clave' => 'ZZZ'], $auth);
    revisar('alta con token, datos incompletos = 400', $c === 400);
    [$c] = pedir("$base/catalogos/tipos-delito/QQQ", 'DELETE', null, $auth);
    revisar('baja con token, inexistente = 404', $c === 404);

    // Alta y baja reales con una clave aleatoria que empieza con Z (deja un tipo inactivo por ejecución)
    $letras = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';
    for ($i = 0; $i < 5; $i++) {
        $clave = 'Z' . $letras[random_int(0, 25)] . $letras[random_int(0, 25)];
        [$c] = pedir("$base/catalogos/tipos-delito", 'POST',
            ['clave' => $clave, 'nombre' => 'Prueba E09', 'publicacion' => 'punto'], $auth);
        if ($c !== 409) break;
    }
    revisar('alta con token de administrador = 201', $c === 201);
    [$c] = pedir("$base/catalogos/tipos-delito/$clave", 'DELETE', null, $auth);
    revisar('baja con token de administrador = 200', $c === 200);
}

// ---- E09: moderador (rol sin permiso) ----
if ($modPass === '') {
    echo "OMITIDA  pruebas de moderador (define E09_MOD_PASS)\n";
} else {
    [$c, $r] = pedir("$base/auth/login", 'POST', ['usuario' => $modUser, 'password' => $modPass]);
    $tokenMod = $r['token'] ?? '';
    revisar('login moderador = 200', $c === 200 && ($r['rol'] ?? '') === 'moderador');
    $authMod = "Authorization: Bearer $tokenMod";
    [$c] = pedir("$base/catalogos/tipos-delito", 'POST', ['clave' => 'ZZZ', 'nombre' => 'X', 'publicacion' => 'punto'], $authMod);
    revisar('moderador no puede dar de alta = 403', $c === 403);
    [$c] = pedir("$base/catalogos/tipos-delito/QQQ", 'DELETE', null, $authMod);
    revisar('moderador no puede dar de baja = 403', $c === 403);

    // Se cambia el rol dentro del token sin volver a firmarlo: debe rechazarse
    [$h, $p, $f] = explode('.', $tokenMod) + ['', '', ''];
    $datos = json_decode(b64u_inv($p), true) ?: [];
    $datos['rol'] = 'administrador';
    $falsificado = "$h." . b64u(json_encode($datos)) . ".$f";
    [$c] = pedir("$base/catalogos/tipos-delito", 'POST', ['clave' => 'ZZZ'], "Authorization: Bearer $falsificado");
    revisar('token alterado (rol cambiado) = 401', $c === 401);
}

// ---- Reportes y consultas (pruebas de E1) ----
$nuevo = ['tipo' => 'RTR', 'lat' => 22.151234, 'lon' => -100.971234,
    'fecha_hecho' => '2026-11-01 10:00:00', 'descripcion' => 'Dato sintético', 'canal' => 'web'];
[$c, $r] = pedir("$base/reportes", 'POST', $nuevo);
revisar('crear reporte', $c === 201 && isset($r['folio']));
[$c] = pedir("$base/reportes", 'POST', ['lat' => 99] + $nuevo);
revisar('latitud inválida = 400', $c === 400);
[$c] = pedir("$base/reportes", 'POST', ['fecha_hecho' => '2999-01-01 00:00:00'] + $nuevo);
revisar('fecha futura = 400', $c === 400);
[$c, $r] = pedir("$base/reportes", 'POST', ['tipo' => 'VFS']);
revisar('VFS no se registra', $c === 200 && $r['registrado'] === false);

[$c, $r] = pedir("$base/reportes/radio?lat=22.15&lon=-100.97&metros=2000");
revisar('radio', $c === 200 && $r['meta']['total'] > 0);
revisar('no expone descripción', !isset($r['datos'][0]['descripcion']));
[$c] = pedir("$base/reportes/radio?lat=abc&lon=-100.97");
revisar('radio inválido = 400', $c === 400);
[$c, $r] = pedir("$base/reportes?bbox=-101.03,22.10,-100.90,22.20&por_pagina=5");
revisar('bbox y paginación', $c === 200 && count($r['datos']) === 5);
$p = rawurlencode('-101.03 22.10,-100.90 22.10,-100.90 22.20,-101.03 22.20,-101.03 22.10');
[$c, $r] = pedir("$base/reportes?poligono=$p");
revisar('polígono', $c === 200 && $r['meta']['total'] > 0);
$colFra = getenv('VIGIASLP_TEST_FRA_COLONIA') ?: '';
if ($colFra === '') {
    $sCol = db()->prepare('SELECT id FROM colonia WHERE ST_Contains(area, ST_GeomFromText(?, 4326)) LIMIT 1');
    foreach (db()->query("SELECT ST_AsText(ubicacion) AS wkt FROM reporte WHERE tipo = 'FRA' AND estado = 'validado' LIMIT 50") as $filaFra) {
        $sCol->execute([$filaFra['wkt']]);
        $cid = $sCol->fetchColumn();
        if ($cid !== false) { $colFra = (string)$cid; break; }
    }
    if ($colFra === '') $colFra = '1';
}
[$c, $r] = pedir("$base/reportes?colonia=$colFra&tipo=FRA&por_pagina=100");
revisar('FRA por colonia sin coordenadas', $c === 200 && count($r['datos']) > 0
    && count(array_filter($r['datos'], fn($f) => $f['lat'] !== null || $f['lon'] !== null)) === 0);
[$c, $r] = pedir("$base/reportes?desde=" . date('Y-m-d', strtotime('-200 days')) . "&hasta=" . date('Y-m-d') . "&tipo=RTR");
revisar('fechas y tipo', $c === 200 && $r['meta']['total'] > 0);
[$c] = pedir("$base/reportes?desde=ayer");
revisar('fecha mal escrita = 400', $c === 400);
[$c, $r] = pedir("$base/geo/inversa?lat=22.15&lon=-100.99");
revisar('geocodificación inversa', $c === 200 && $r['colonia'] !== null && $r['ageb'] !== null);
[$c, $r] = pedir("$base/nada");
revisar('404 con formato estándar', $c === 404 && isset($r['error']['codigo']));

// ---- E09: límites de tasa (al final, porque bloquean temporalmente) ----
limpiar_limites();
$codigos = [];
for ($i = 0; $i < 6; $i++) {
    [$c] = pedir("$base/auth/login", 'POST', ['usuario' => 'noexiste', 'password' => 'incorrecta-123456']);
    $codigos[] = $c;
}
revisar('límite de login: 5 fallos = 401 y el sexto = 429',
    array_slice($codigos, 0, 5) === [401, 401, 401, 401, 401] && $codigos[5] === 429);

limpiar_limites();
$codigos = [];
for ($i = 0; $i < 11; $i++) {
    [$c] = pedir("$base/reportes", 'POST', []);
    $codigos[] = $c;
}
revisar('límite de reportes: 10 peticiones = 400 y la 11 = 429',
    array_slice($codigos, 0, 10) === array_fill(0, 10, 400) && $codigos[10] === 429);
limpiar_limites();

echo $fallas === 0 ? "Todas las pruebas pasaron\n" : "Fallas: $fallas\n";
exit($fallas ? 1 : 0);