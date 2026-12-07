<?php
// VigiaSLP - Equipo 10 - Prueba de punta a punta (E2E) contra la API
// Uso: php tests\e2e_e10.php http://localhost:8000/api/v1
//
// Flujo: crear un reporte sintetico y comprobar que aparece al consultar por radio.
//  1) La API responde en /health
//  2) Se cuenta cuantos reportes hay en un radio de 500 m de un punto (antes)
//  3) Se crea un reporte con POST /reportes en ese punto (debe responder 201 y un folio)
//  4) Se vuelve a contar: debe haber exactamente uno mas (despues = antes + 1)
//  5) La respuesta publica no debe mostrar la descripcion del reporte (privacidad)

$base = rtrim($argv[1] ?? 'http://localhost:8000/api/v1', '/');

function peticion($metodo, $url, $cuerpo = null) {
    $http = ['method' => $metodo, 'timeout' => 15, 'ignore_errors' => true];
    if ($cuerpo !== null) {
        $http['header']  = "Content-Type: application/json\r\n";
        $http['content'] = json_encode($cuerpo);
    }
    $ctx  = stream_context_create(['http' => $http]);
    $resp = @file_get_contents($url, false, $ctx);
    $codigo = 0;
    if (isset($http_response_header[0]) && preg_match('/\s(\d{3})\s/', $http_response_header[0], $m)) {
        $codigo = (int)$m[1];
    }
    return [$codigo, $resp];
}

function aleatorio($min, $max) {
    return $min + (mt_rand() / mt_getrandmax()) * ($max - $min);
}

// Busca el campo total en cualquier nivel de la respuesta JSON
function buscar_total($datos) {
    if (!is_array($datos)) { return null; }
    foreach (['total', 'count', 'cantidad'] as $k) {
        if (isset($datos[$k]) && is_numeric($datos[$k])) { return (int)$datos[$k]; }
    }
    foreach ($datos as $v) {
        if (is_array($v)) {
            $r = buscar_total($v);
            if ($r !== null) { return $r; }
        }
    }
    return null;
}

$fallos = 0;
function paso($ok, $texto) {
    global $fallos;
    echo ($ok ? "OK     " : "FALLA  ") . $texto . "\n";
    if (!$ok) { $fallos++; }
}

$lat = round(aleatorio(22.11, 22.19), 5);
$lon = round(aleatorio(-101.02, -100.91), 5);
$marca = 'E2E-E10-' . date('YmdHis');
$urlRadio = "$base/reportes/radio?lat=$lat&lon=$lon&metros=500";

echo "Prueba de punta a punta: crear un reporte y encontrarlo por radio\n";
echo "Punto de prueba: lat $lat, lon $lon\n\n";

// 1) health
list($c) = peticion('GET', "$base/health");
paso($c === 200, "1. La API responde en /health (codigo $c)");
if ($c !== 200) {
    echo "\nRESULTADO E2E: FALLO (la API no responde)\n";
    exit(1);
}

// 2) conteo antes
list($c, $resp) = peticion('GET', $urlRadio);
$antes = json_decode((string)$resp, true);
$totalAntes = buscar_total($antes);
paso($c === 200 && $totalAntes !== null, "2. Consulta por radio antes de crear (codigo $c, total: " . ($totalAntes === null ? 'no encontrado' : $totalAntes) . ")");
if ($totalAntes === null) {
    echo "\nInicio de la respuesta recibida (para revisar su formato):\n";
    echo substr((string)$resp, 0, 500) . "\n";
    echo "\nRESULTADO E2E: FALLO (la respuesta del radio no trae el campo total)\n";
    exit(1);
}

// 3) crear reporte
$cuerpo = [
    'tipo'        => 'RTR',
    'lat'         => $lat,
    'lon'         => $lon,
    'fecha_hecho' => date('Y-m-d H:i:s', time() - 86400),
    'descripcion' => $marca,
    'canal'       => 'web',
];
list($c, $resp) = peticion('POST', "$base/reportes", $cuerpo);
$tieneFolio = (stripos((string)$resp, 'folio') !== false);
paso($c === 201 && $tieneFolio, "3. Crear reporte con POST /reportes (codigo $c, folio en la respuesta: " . ($tieneFolio ? 'si' : 'no') . ")");

// 4) conteo despues
list($c, $resp) = peticion('GET', $urlRadio);
$despues = json_decode((string)$resp, true);
$totalDespues = buscar_total($despues);
paso($c === 200 && $totalDespues === $totalAntes + 1,
     "4. El reporte aparece por radio (antes: $totalAntes, despues: " . ($totalDespues === null ? 'no encontrado' : $totalDespues) . ")");

// 5) privacidad: la descripcion no debe aparecer
$visible = (strpos((string)$resp, $marca) !== false);
paso(!$visible, "5. La descripcion del reporte no se expone en la consulta publica");

echo "\n";
if ($fallos === 0) {
    echo "RESULTADO E2E: PASO (5 de 5 comprobaciones)\n";
    exit(0);
}
echo "RESULTADO E2E: FALLO ($fallos comprobacion(es) con falla)\n";
exit(1);
