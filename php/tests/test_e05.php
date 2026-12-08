<?php
// Uso: php tests/test_e05.php http://localhost/vigiaslp/api/v1
// Suite oficial de 20 comprobaciones de la API de datos oficiales y cartografía (E05).
$base = rtrim($argv[1] ?? 'http://localhost/vigiaslp/api/v1', '/');
$fallas = 0;

function pedir_e05(string $url, string $metodo = 'GET', ?array $cuerpo = null): array {
    $ctx = stream_context_create(['http' => [
        'method'        => $metodo,
        'ignore_errors' => true,
        'timeout'       => 15,
        'header'        => "Content-Type: application/json\r\n",
        'content'       => $cuerpo === null ? '' : json_encode($cuerpo),
    ]]);
    $r = @file_get_contents($url, false, $ctx);
    if ($r === false) { echo "Sin conexión: $url\n"; exit(1); }
    preg_match('/\s(\d{3})/', $http_response_header[0], $m);
    return [(int)$m[1], json_decode($r, true)];
}

function revisar_e05(string $nombre, bool $ok): void {
    global $fallas;
    echo ($ok ? 'OK    ' : 'FALLA ') . $nombre . PHP_EOL;
    if (!$ok) $fallas++;
}

// 1-4. Consulta general, suma 269269, paginación 50, identificación de fuente
[$c, $r] = pedir_e05("$base/incidencia");
revisar_e05('Consulta general de incidencia', $c === 200 && ($r['meta']['total'] ?? 0) === 12936);
revisar_e05('Incidencia acumulada 269269', $c === 200 && ($r['meta']['incidencia_total'] ?? 0) === 269269);
revisar_e05('Paginacion de 50 registros', $c === 200 && count($r['datos'] ?? []) === 50 && ($r['meta']['por_pagina'] ?? 0) === 50);
revisar_e05('Identificacion de fuente oficial', $c === 200 && ($r['informacion']['codigo_fuente'] ?? '') === 'SESNSP_2015_2025');

// 5-7. Filtros anual, mensual y por tipo
[$c5, $r5] = pedir_e05("$base/incidencia?anio=2025");
revisar_e05('Filtro anual 2025', $c5 === 200 && ($r5['meta']['total'] ?? 0) === 1176 && ($r5['meta']['incidencia_total'] ?? 0) === 27938);

[$c6, $r6] = pedir_e05("$base/incidencia?anio=2025&mes=1");
revisar_e05('Filtro mensual enero 2025', $c6 === 200 && ($r6['meta']['total'] ?? 0) === 98);

[$c7, $r7] = pedir_e05("$base/incidencia?anio=2025&tipo=Robo");
revisar_e05('Filtro por robo en 2025', $c7 === 200 && ($r7['meta']['total'] ?? 0) > 0 && ($r7['meta']['incidencia_total'] ?? 0) > 0);

// 8-9. Resumen estadístico (11 años, 132 meses)
[$c8, $r8] = pedir_e05("$base/incidencia/resumen");
revisar_e05('Resumen de 11 anios', $c8 === 200 && count($r8['por_anio'] ?? []) === 11 && ($r8['resumen']['incidencia_total'] ?? 0) === 269269);
revisar_e05('Resumen de 132 meses', $c8 === 200 && count($r8['por_mes'] ?? []) === 132);

// 10. Inventario de 3 fuentes
[$c10, $r10] = pedir_e05("$base/fuentes");
revisar_e05('Inventario de tres fuentes', $c10 === 200 && ($r10['meta']['total'] ?? 0) === 3 && count($r10['datos'] ?? []) === 3);

// 11-12. GeoJSON municipal EPSG:4326
[$c11, $r11] = pedir_e05("$base/geo/municipio");
$feat = $r11['features'][0] ?? [];
revisar_e05('GeoJSON municipal', $c11 === 200 && ($r11['type'] ?? '') === 'FeatureCollection' && ($feat['properties']['clave'] ?? '') === '24028' && !empty($feat['geometry']['coordinates']));
revisar_e05('Cartografia EPSG 4326', $c11 === 200 && ($feat['properties']['srid'] ?? 0) === 4326 && ($r11['crs'] ?? '') === 'EPSG:4326');

// 13-17. Validación de parámetros y solo lectura
[$c13] = pedir_e05("$base/incidencia?anio=2010");
revisar_e05('Anio fuera del periodo = 400', $c13 === 400);

[$c14] = pedir_e05("$base/incidencia?mes=13");
revisar_e05('Mes invalido = 400', $c14 === 400);

[$c15] = pedir_e05("$base/incidencia?por_pagina=500");
revisar_e05('Paginacion mayor al limite = 400', $c15 === 400);

[$c16] = pedir_e05("$base/incidencia?colonia=1");
revisar_e05('Incidencia no disponible por colonia = 400', $c16 === 400);

[$c17] = pedir_e05("$base/incidencia", 'POST', ['anio' => 2025]);
revisar_e05('POST no permitido = 404', $c17 === 404);

// 18-20. Privacidad, separación y rechazo de arreglos
$primero = $r['datos'][0] ?? [];
revisar_e05('Sin informacion individual de delitos', !isset($primero['lat']) && !isset($primero['lon']) && !isset($primero['descripcion']) && !isset($primero['folio']));
revisar_e05('Sin homologaciones no autorizadas', array_key_exists('clave_e01', $primero) && $primero['clave_e01'] === null);

[$c20] = pedir_e05("$base/incidencia?anio[]=2025");
revisar_e05('Parametro tipo arreglo rechazado = 400', $c20 === 400);

echo $fallas === 0 ? "TODAS LAS PRUEBAS API E05 SUPERADAS (20/20)\n" : "Fallas E05: $fallas\n";
exit($fallas ? 1 : 0);
