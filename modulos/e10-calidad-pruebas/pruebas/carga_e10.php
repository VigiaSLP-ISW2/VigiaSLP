<?php
// VigiaSLP - Equipo 10 - Prueba de carga simple
// Uso: php tests\carga_e10.php http://localhost:8000/api/v1 [reportes_a_agregar] [consultas]
// 1) Agrega reportes sinteticos con POST /reportes
// 2) Mide el tiempo de GET /reportes/radio y calcula p50, p95 y maximo
// Criterio de E1: percentil 95 menor a 500 ms con 10,000 reportes.

$base      = rtrim($argv[1] ?? 'http://localhost:8000/api/v1', '/');
$agregar   = (int)($argv[2] ?? 9500);
$consultas = (int)($argv[3] ?? 200);

$tipos = ['RTR', 'RCH', 'RVE', 'RAP', 'RNE', 'RTP', 'LES', 'DAN', 'SOS'];

function aleatorio($min, $max) {
    return $min + (mt_rand() / mt_getrandmax()) * ($max - $min);
}

function peticion($metodo, $url, $cuerpo = null) {
    $http = ['method' => $metodo, 'timeout' => 15, 'ignore_errors' => true];
    if ($cuerpo !== null) {
        $http['header']  = "Content-Type: application/json\r\n";
        $http['content'] = json_encode($cuerpo);
    }
    $ctx  = stream_context_create(['http' => $http]);
    $ini  = hrtime(true);
    $resp = @file_get_contents($url, false, $ctx);
    $ms   = (hrtime(true) - $ini) / 1e6;
    $codigo = 0;
    if (isset($http_response_header[0]) && preg_match('/\s(\d{3})\s/', $http_response_header[0], $m)) {
        $codigo = (int)$m[1];
    }
    return [$codigo, $resp, $ms];
}

echo "Probando conexion con $base/health ...\n";
list($c) = peticion('GET', "$base/health");
if ($c !== 200) {
    echo "ERROR: la API no responde (codigo $c). Revisa que la API este iniciada.\n";
    exit(1);
}

echo "Agregando $agregar reportes sinteticos (puede tardar unos minutos)...\n";
$ok = 0;
$fallos = 0;
for ($i = 1; $i <= $agregar; $i++) {
    $segundos = mt_rand(3600, 150 * 86400);
    $cuerpo = [
        'tipo'        => $tipos[array_rand($tipos)],
        'lat'         => round(aleatorio(22.10, 22.20), 5),
        'lon'         => round(aleatorio(-101.03, -100.90), 5),
        'fecha_hecho' => date('Y-m-d H:i:s', time() - $segundos),
        'descripcion' => 'Dato sintetico de carga E10',
        'canal'       => 'web',
    ];
    list($codigo) = peticion('POST', "$base/reportes", $cuerpo);
    if ($codigo === 201) { $ok++; } else { $fallos++; }
    if ($i % 500 === 0) {
        echo "  $i enviados (ok: $ok, fallos: $fallos)\n";
    }
}
echo "Reportes agregados: $ok. Fallos: $fallos.\n\n";

echo "Midiendo $consultas consultas de radio (1000 m)...\n";
$tiempos = [];
$errores = 0;
for ($i = 0; $i < $consultas; $i++) {
    $lat = round(aleatorio(22.11, 22.19), 5);
    $lon = round(aleatorio(-101.02, -100.91), 5);
    list($codigo, , $ms) = peticion('GET', "$base/reportes/radio?lat=$lat&lon=$lon&metros=1000");
    if ($codigo === 200) { $tiempos[] = $ms; } else { $errores++; }
}

if (count($tiempos) === 0) {
    echo "ERROR: ninguna consulta respondio 200.\n";
    exit(1);
}

sort($tiempos);
$n   = count($tiempos);
$p50 = $tiempos[(int)floor(0.50 * ($n - 1))];
$p95 = $tiempos[(int)floor(0.95 * ($n - 1))];
$max = $tiempos[$n - 1];

printf("Consultas correctas: %d, con error: %d\n", $n, $errores);
printf("p50: %.1f ms | p95: %.1f ms | maximo: %.1f ms\n", $p50, $p95, $max);
echo ($p95 < 500 ? "RESULTADO: CUMPLE (p95 < 500 ms)\n" : "RESULTADO: NO CUMPLE (p95 >= 500 ms)\n");
