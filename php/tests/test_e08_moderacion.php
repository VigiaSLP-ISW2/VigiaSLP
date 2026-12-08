<?php
// Uso: php tests/test_e08_moderacion.php http://localhost:8000/api/v1
// Antes define E09_MOD_PASS (y opcional E09_MOD_USER, por defecto moderador1; E09_ADMIN_USER/E09_ADMIN_PASS
// para comprobar también al administrador). Se ejecuta en la misma computadora que la API: usa src/
// para forjar tokens inválidos y limpiar los contadores de límite de E09. Crea reportes sintéticos.
date_default_timezone_set('America/Mexico_City');
require __DIR__ . '/../src/helpers.php';
require __DIR__ . '/../src/seguridad.php';
$base = rtrim($argv[1] ?? 'http://localhost:8000/api/v1', '/');
$modUser = getenv('E09_MOD_USER') ?: 'moderador1';
$modPass = getenv('E09_MOD_PASS') ?: '';
if ($modPass === '') { echo "Define E09_MOD_PASS (contraseña del moderador)\n"; exit(1); }
$fallas = 0;
try { db()->exec('DELETE FROM limite_tasa'); } catch (Throwable $e) { echo "AVISO: no se limpiaron los límites\n"; }

function pedir(string $url, string $metodo = 'GET', ?array $cuerpo = null, ?string $clave = null): array {
    $h = "Content-Type: application/json\r\n" . ($clave === null ? '' : "Authorization: Bearer $clave\r\n");
    $ctx = stream_context_create(['http' => ['method' => $metodo, 'ignore_errors' => true, 'timeout' => 10,
        'header' => $h, 'content' => $cuerpo === null ? '' : json_encode($cuerpo)]]);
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
function reporte(string $base, string $tipo, float $lat, float $lon, int $haceSeg): string {
    [$c, $r] = pedir("$base/reportes", 'POST', ['tipo' => $tipo, 'lat' => $lat, 'lon' => $lon,
        'fecha_hecho' => date('Y-m-d H:i:s', time() - $haceSeg), 'descripcion' => 'Dato sintético E08', 'canal' => 'web']);
    if ($c !== 201) { echo "No se pudo crear el reporte ($c)\n"; exit(1); }
    return $r['folio'];
}

// Sesión de moderador (E09)
[$c, $r] = pedir("$base/auth/login", 'POST', ['usuario' => $modUser, 'password' => $modPass]);
revisar('login de moderador', $c === 200 && ($r['rol'] ?? '') === 'moderador');
$clave = $r['token'] ?? '';
if ($clave === '') { echo "Sin token; no se puede continuar\n"; exit(1); }

// Punto aleatorio en toda la zona permitida para no chocar con ejecuciones previas
// (offsets en grados: 0.0001° de latitud ≈ 11 m)
$lat = 22.02 + mt_rand(0, 250000) / 1000000; $lon = -101.12 + mt_rand(0, 280000) / 1000000;
$A = reporte($base, 'RTR', $lat, $lon, 600);
$B = reporte($base, 'RTR', $lat + 0.0002, $lon, 600 + 1800);   // ≈22 m, 30 min
$C = reporte($base, 'RTR', $lat + 0.0050, $lon, 600);          // ≈555 m
$D = reporte($base, 'RCH', $lat, $lon, 600);                   // otro tipo
$E = reporte($base, 'RTR', $lat, $lon, 600 + 7500);            // >2 h

// RF-08.1
[$c] = pedir("$base/moderacion/reportes");
revisar('cola sin token = 401', $c === 401);
[$c, $r] = pedir("$base/moderacion/reportes", 'GET', null, 'abc.def.ghi');
revisar('cola con token mal formado = 401 y sin datos', $c === 401 && !isset($r['datos']));
$vencido = jwt_emitir(1, 'moderador', -60);
[$c] = pedir("$base/moderacion/reportes", 'GET', null, $vencido);
revisar('cola con token vencido = 401', $c === 401);
[$h, $p, $f] = explode('.', $clave) + ['', '', ''];
$dat = json_decode(b64u_inv($p), true) ?: []; $dat['sub'] = 1;
[$c] = pedir("$base/moderacion/reportes", 'GET', null, "$h." . b64u(json_encode($dat)) . ".$f");
revisar('token alterado = 401', $c === 401);
[$c] = pedir("$base/moderacion/reportes/$A/estado", 'POST', ['estado' => 'en_revision'], null);
revisar('cambio sin token = 401', $c === 401);
[$c, $r] = pedir("$base/reportes/$A/estado");
revisar('el reporte sigue Recibido tras intento denegado', $c === 200 && $r['estado'] === 'pendiente' && $r['estado_etiqueta'] === 'Recibido');
[$c] = pedir("$base/moderacion/auditoria");
revisar('bitácora sin token = 401', $c === 401);
[$c] = pedir("$base/moderacion/reportes/$A/duplicados");
revisar('duplicados sin token = 401', $c === 401);
$admPass = getenv('E09_ADMIN_PASS') ?: '';
if ($admPass === '') {
    echo "OMITIDA  prueba con administrador (define E09_ADMIN_PASS)\n";
} else {
    [$c, $r] = pedir("$base/auth/login", 'POST', ['usuario' => getenv('E09_ADMIN_USER') ?: 'admin', 'password' => $admPass]);
    [$c2] = pedir("$base/moderacion/reportes?por_pagina=1", 'GET', null, $r['token'] ?? 'x');
    revisar('administrador también puede moderar', $c === 200 && $c2 === 200);
}

// Reporte nuevo no es público
[$c, $r] = pedir("$base/reportes/publicos?tipo=RTR&por_pagina=100&desde=" . date('Y-m-d') . '&hasta=' . date('Y-m-d'));
revisar('Recibido no aparece en la consulta pública', $c === 200 && !in_array($A, array_column($r['datos'], 'folio'), true));

// RF-08.2
[$c, $r] = pedir("$base/moderacion/reportes?estado=pendiente&por_pagina=100", 'GET', null, $clave);
revisar('cola por estado', $c === 200 && in_array($A, array_column($r['datos'], 'folio'), true)
    && count(array_filter($r['datos'], fn($f) => $f['estado'] !== 'pendiente')) === 0);
[$c, $r] = pedir("$base/moderacion/reportes?estado=pendiente&tipo=RCH&por_pagina=100", 'GET', null, $clave);
revisar('cola por estado y tipo', $c === 200 && in_array($D, array_column($r['datos'], 'folio'), true)
    && !in_array($A, array_column($r['datos'], 'folio'), true));
[$c] = pedir("$base/moderacion/reportes?estado=inventado", 'GET', null, $clave);
revisar('estado inválido = 400', $c === 400);

// RF-08.3
[$c] = pedir("$base/moderacion/reportes/$A/estado", 'POST', ['estado' => 'validado', 'moderador' => 'Suplantado', 'motivo' => 'x'], $clave);
revisar('Recibido → Validado no permitido = 409', $c === 409);
[$c, $r] = pedir("$base/moderacion/reportes/$A/estado", 'POST', ['estado' => 'en_revision', 'moderador' => 'Suplantado'], $clave);
revisar('Recibido → En revisión', $c === 200 && $r['estado'] === 'en_revision');
[$c] = pedir("$base/moderacion/reportes/$A/estado", 'POST', ['estado' => 'validado', 'moderador' => 'Suplantado', 'motivo' => '  '], $clave);
revisar('final sin motivo = 400', $c === 400);
[$c, $r] = pedir("$base/reportes/$A/estado");
revisar('el rechazo por motivo vacío no cambió el estado', $r['estado'] === 'en_revision');

// RF-08.4 (con A En revisión)
[$c, $r] = pedir("$base/moderacion/reportes/$A/duplicados", 'GET', null, $clave);
$f = $c === 200 ? array_column($r['datos'], 'folio') : [];
revisar('duplicado cercano en espacio y tiempo', in_array($B, $f, true));
revisar('excluye lejano, otro tipo y más de 2 h', !in_array($C, $f, true) && !in_array($D, $f, true) && !in_array($E, $f, true));
revisar('distancia y diferencia calculadas', $f === [$B] && $r['datos'][0]['distancia_m'] > 20 && $r['datos'][0]['distancia_m'] < 24
    && $r['datos'][0]['diferencia_min'] == 30);
[$c, $r] = pedir("$base/moderacion/reportes/$D/duplicados", 'GET', null, $clave);
revisar('sin candidatos = lista vacía', $c === 200 && $r['datos'] === []);

// Decisiones finales
[$c, $r] = pedir("$base/moderacion/reportes/$A/estado", 'POST', ['estado' => 'validado', 'moderador' => 'Suplantado', 'motivo' => 'Coherente'], $clave);
revisar('En revisión → Validado con motivo', $c === 200 && $r['estado'] === 'validado');
[$c] = pedir("$base/moderacion/reportes/$A/estado", 'POST', ['estado' => 'en_revision', 'moderador' => 'Suplantado'], $clave);
revisar('estado final no se reabre = 409', $c === 409);
pedir("$base/moderacion/reportes/$B/estado", 'POST', ['estado' => 'en_revision', 'moderador' => 'Suplantado'], $clave);
[$c] = pedir("$base/moderacion/reportes/$B/estado", 'POST', ['estado' => 'duplicado', 'moderador' => 'Suplantado', 'motivo' => "Duplicado de $A"], $clave);
revisar('En revisión → Duplicado', $c === 200);
pedir("$base/moderacion/reportes/$C/estado", 'POST', ['estado' => 'en_revision', 'moderador' => 'Suplantado'], $clave);
[$c] = pedir("$base/moderacion/reportes/$C/estado", 'POST', ['estado' => 'rechazado', 'moderador' => 'Suplantado', 'motivo' => 'Spam'], $clave);
revisar('En revisión → Rechazado', $c === 200);
[$c] = pedir("$base/moderacion/reportes/VS-NOEXISTE/estado", 'POST', ['estado' => 'en_revision', 'moderador' => 'Suplantado'], $clave);
revisar('folio inexistente = 404', $c === 404);

// Publicación
[$c, $r] = pedir("$base/reportes/publicos?tipo=RTR&por_pagina=100&desde=" . date('Y-m-d') . '&hasta=' . date('Y-m-d'));
$pub = [];
foreach ($r['datos'] ?? [] as $x) $pub[$x['folio']] = $x;
revisar('Validado sí aparece, con 3 decimales y sin descripción', isset($pub[$A]) && $pub[$A]['lat'] === round($lat, 3) && !isset($pub[$A]['descripcion']));
revisar('Duplicado y Rechazado no aparecen', !isset($pub[$B]) && !isset($pub[$C]));

// RF-08.7
[$c, $r] = pedir("$base/moderacion/auditoria?folio=$A", 'GET', null, $clave);
$d = $r['datos'] ?? [];
revisar('bitácora: 2 registros, más reciente primero', count($d) === 2 && $d[0]['estado_nuevo'] === 'validado' && $d[1]['estado_nuevo'] === 'en_revision');
revisar('bitácora: usuario del token (ignora el nombre enviado), motivo, anterior y fecha ISO', ($d[0]['moderador'] ?? '') === $modUser && $d[0]['motivo'] === 'Coherente'
    && $d[0]['estado_anterior'] === 'en_revision' && preg_match('/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d$/', $d[0]['fecha']) === 1);
[$c, $r] = pedir("$base/moderacion/auditoria?folio=$D", 'GET', null, $clave);
revisar('intentos rechazados no dejan bitácora', $c === 200 && $r['datos'] === []);

echo $fallas === 0 ? "Todas las pruebas E08 pasaron\n" : "Fallas: $fallas\n";
exit($fallas ? 1 : 0);
