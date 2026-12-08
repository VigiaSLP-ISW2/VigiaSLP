<?php
// E08 · Moderación: cola, ciclo de vida, duplicados y bitácora sobre la API y la BD centrales.
// Usa db(), responder(), error_api() de helpers.php y las tablas reporte, tipo_delito y
// auditoria_moderacion (database/e08_moderacion.sql).

const ESTADOS = [
    'pendiente'   => 'Recibido',
    'en_revision' => 'En revisión',
    'validado'    => 'Validado',
    'rechazado'   => 'Rechazado',
    'duplicado'   => 'Duplicado',
];
const TRANSICIONES = [
    'pendiente'   => ['en_revision'],
    'en_revision' => ['validado', 'rechazado', 'duplicado'],
];

// Acceso (RF-08.1): sesión de E09 (Authorization: Bearer) con rol moderador o administrador.
// La identidad que queda en la bitácora es la del token, no un nombre escrito a mano.
function exigir_moderador(): array {
    $t = exigir_rol('moderador', 'administrador');
    $id = (int)$t['sub'];
    if ($id === 0) return ['id' => null, 'nombre' => 'local-dev'];   // solo con auth_local_bypass (desarrollo)
    $s = db()->prepare('SELECT nombre_usuario FROM usuario WHERE id = ? AND activo = 1');
    $s->execute([$id]);
    $nombre = $s->fetchColumn();
    if ($nombre === false) error_api(401, 'no_autenticado', 'Inicia sesión para continuar');   // usuario dado de baja
    return ['id' => $id, 'nombre' => $nombre];
}

// Longitud en caracteres UTF-8 sin depender de la extensión mbstring
function largo(string $t): int {
    $n = preg_match_all('/./us', $t);
    if ($n === false) error_api(400, 'datos_invalidos', 'El texto debe estar en UTF-8');
    return $n;
}

function folio_valido(string $folio): string {
    if (!preg_match('/^[A-Za-z0-9-]{1,15}$/D', $folio)) error_api(404, 'no_encontrado', 'Folio no encontrado');
    return $folio;
}

function hora_iso(string $fecha): string {
    return (new DateTimeImmutable($fecha))->format('c');
}

function dar_formato(array $f): array {
    $f['lat'] = isset($f['lat']) ? (float)$f['lat'] : null;
    $f['lon'] = isset($f['lon']) ? (float)$f['lon'] : null;
    $f['estado_etiqueta'] = ESTADOS[$f['estado']] ?? $f['estado'];
    $f['modalidad'] = $f['modalidad'] ?? 'anonimo';
    $f['correo_enmascarado'] = enmascarar_correo($f['correo_contacto'] ?? null);
    unset($f['correo_contacto']);
    $f['evidencias_count'] = isset($f['evidencias_count']) ? (int)$f['evidencias_count'] : 0;
    return $f;
}

const COLUMNAS_MOD = 'r.folio, r.tipo, t.nombre AS tipo_nombre, ST_Y(r.ubicacion) AS lat, ST_X(r.ubicacion) AS lon,
    r.fecha_hecho, r.descripcion, r.canal, r.modalidad, r.correo_contacto, r.estado, r.creado_en,
    (SELECT COUNT(*) FROM reporte_evidencia e WHERE e.folio = r.folio) AS evidencias_count';

function buscar_reporte(string $folio): array {
    $s = db()->prepare('SELECT ' . COLUMNAS_MOD . ' FROM reporte r JOIN tipo_delito t ON t.clave = r.tipo WHERE r.folio = ?');
    $s->execute([folio_valido($folio)]);
    $f = $s->fetch();
    if (!$f) error_api(404, 'no_encontrado', 'Folio no encontrado');
    return dar_formato($f);
}

// RF-08.2 · Cola con filtros combinables de estado y tipo
function cola_moderacion(): never {
    exigir_moderador();
    $donde = ['1 = 1'];
    $args = [];
    $estado = parametro('estado');
    if ($estado !== null && $estado !== '') {
        if (!isset(ESTADOS[$estado])) error_api(400, 'parametro_invalido', 'estado: ' . implode(', ', array_keys(ESTADOS)));
        $donde[] = 'r.estado = ?';
        $args[] = $estado;
    }
    $tipo = parametro('tipo');
    if ($tipo !== null && $tipo !== '') {
        if (!preg_match('/^[A-Z]{3}$/D', $tipo)) error_api(400, 'parametro_invalido', 'tipo: clave de 3 letras');
        $donde[] = 'r.tipo = ?';
        $args[] = $tipo;
    }
    $pagina = entero('pagina', 1, 1, 100000);
    $tam    = entero('por_pagina', 20, 1, 100);
    $salto  = ($pagina - 1) * $tam;
    $ordenes = [
        'pendientes'  => "CASE r.estado WHEN 'pendiente' THEN 0 WHEN 'en_revision' THEN 1 ELSE 2 END ASC, r.creado_en DESC, r.id DESC",
        'recientes'   => 'r.creado_en DESC, r.id DESC',
        'fecha_hecho' => 'r.fecha_hecho DESC, r.id DESC',
        'antiguos'    => 'r.creado_en ASC, r.id ASC',
    ];
    $orden = parametro('orden') ?? 'pendientes';
    if (!isset($ordenes[$orden])) {
        error_api(400, 'parametro_invalido', 'orden: ' . implode(', ', array_keys($ordenes)));
    }
    $base = 'FROM reporte r JOIN tipo_delito t ON t.clave = r.tipo WHERE ' . implode(' AND ', $donde);
    $s = db()->prepare("SELECT COUNT(*) $base");
    $s->execute($args);
    $total = (int)$s->fetchColumn();
    $s = db()->prepare('SELECT ' . COLUMNAS_MOD . " $base ORDER BY {$ordenes[$orden]} LIMIT $tam OFFSET $salto");
    $s->execute($args);
    responder(['datos' => array_map('dar_formato', $s->fetchAll()),
        'meta' => ['pagina' => $pagina, 'por_pagina' => $tam, 'total' => $total, 'aviso' => AVISO]]);
}

function detalle_moderacion(string $folio): never {
    exigir_moderador();
    $rep = buscar_reporte($folio);
    $rep['evidencias'] = listar_evidencias_folio($rep['folio']);
    $rep['evidencias_count'] = count($rep['evidencias']);
    responder(['datos' => $rep]);
}

// RF-08.3 + RF-08.7 · Cambio de estado y auditoría en una sola transacción
function cambiar_estado(string $folio): never {
    $quien = exigir_moderador();
    $folio = folio_valido($folio);
    $d = cuerpo_json();
    $nuevo = $d['estado'] ?? null;
    if (!is_string($nuevo) || !isset(ESTADOS[$nuevo])) {
        error_api(400, 'datos_invalidos', 'estado: ' . implode(', ', array_keys(ESTADOS)));
    }
    $motivo = $d['motivo'] ?? '';
    if (!is_string($motivo) || largo(trim($motivo)) > 1000) error_api(400, 'datos_invalidos', 'El motivo debe ser texto (máx. 1000)');
    $motivo = trim($motivo);
    if ($nuevo !== 'en_revision' && $motivo === '') {
        error_api(400, 'motivo_obligatorio', 'El motivo es obligatorio para los estados finales');
    }

    $pdo = db();
    $pdo->beginTransaction();
    $fechaCambio = (new DateTimeImmutable())->format('Y-m-d H:i:s');
    $filaReporte = null;
    try {
        $s = $pdo->prepare('SELECT r.estado, r.tipo, t.nombre AS tipo_nombre, r.fecha_hecho, r.modalidad, r.correo_contacto
            FROM reporte r JOIN tipo_delito t ON t.clave = r.tipo WHERE r.folio = ? FOR UPDATE');
        $s->execute([$folio]);
        $filaReporte = $s->fetch();
        if ($filaReporte === false) { $pdo->rollBack(); error_api(404, 'no_encontrado', 'Folio no encontrado'); }
        $anterior = (string)$filaReporte['estado'];
        if (!in_array($nuevo, TRANSICIONES[$anterior] ?? [], true)) {
            $pdo->rollBack();
            error_api(409, 'transicion_no_permitida', 'Transición no permitida: ' . (ESTADOS[$anterior] ?? $anterior) . ' → ' . ESTADOS[$nuevo]);
        }
        $pdo->prepare('UPDATE reporte SET estado = ? WHERE folio = ?')->execute([$nuevo, $folio]);
        $pdo->prepare('INSERT INTO auditoria_moderacion (folio, moderador, usuario_id, fecha, estado_anterior, estado_nuevo, motivo)
                       VALUES (?,?,?,?,?,?,?)')
            ->execute([$folio, $quien['nombre'], $quien['id'], $fechaCambio, $anterior, $nuevo, $motivo]);
        $pdo->commit();
    } catch (Throwable $e) {
        if ($pdo->inTransaction()) $pdo->rollBack();
        throw $e;
    }

    $resCorreo = notificar_correo_cambio_estado([
        'folio'           => $folio,
        'tipo'            => $filaReporte['tipo'],
        'tipo_nombre'     => $filaReporte['tipo_nombre'],
        'fecha_hecho'     => $filaReporte['fecha_hecho'],
        'modalidad'       => $filaReporte['modalidad'] ?? 'anonimo',
        'correo_contacto' => $filaReporte['correo_contacto'] ?? null,
        'estado_anterior' => $anterior,
        'estado_nuevo'    => $nuevo,
        'motivo'          => $motivo,
        'fecha_cambio'    => $fechaCambio,
    ]);

    responder([
        'folio'             => $folio,
        'estado'            => $nuevo,
        'estado_etiqueta'   => ESTADOS[$nuevo],
        'correo_notificado' => (bool)$resCorreo['enviado'],
        'correo_estado'     => $resCorreo['estado'],
        'correo_detalle'    => $resCorreo['detalle'] ?? null,
    ]);
}

function distancia_m(float $lat1, float $lon1, float $lat2, float $lon2): float {
    $p1 = deg2rad($lat1); $p2 = deg2rad($lat2);
    $h = sin(($p2 - $p1) / 2) ** 2 + cos($p1) * cos($p2) * sin(deg2rad($lon2 - $lon1) / 2) ** 2;
    return 6371000 * 2 * asin(sqrt(min(1, max(0, $h))));
}

// RF-08.4 · Mismo tipo, a menos de 100 m y a menos de 2 h. Solo sugiere; no cambia estados.
function posibles_duplicados(string $folio): never {
    exigir_moderador();
    $r = buscar_reporte($folio);
    $t0 = new DateTimeImmutable($r['fecha_hecho']);
    $dy = 0.0012;                                  // ≈ 133 m: filtro previo por caja con lat/lon (sin índice espacial: MariaDB devuelve el error 1207 al combinarlo con estas columnas); la distancia exacta se calcula abajo
    $dx = $dy / cos(deg2rad($r['lat']));
    $s = db()->prepare('SELECT c.folio, c.estado, c.fecha_hecho, ST_Y(c.ubicacion) AS lat, ST_X(c.ubicacion) AS lon
        FROM reporte c
        WHERE c.tipo = ? AND c.folio <> ? AND c.fecha_hecho > ? AND c.fecha_hecho < ?
          AND ST_Y(c.ubicacion) BETWEEN ? AND ? AND ST_X(c.ubicacion) BETWEEN ? AND ?');
    $s->execute([$r['tipo'], $r['folio'],
        $t0->modify('-7200 seconds')->format('Y-m-d H:i:s'), $t0->modify('+7200 seconds')->format('Y-m-d H:i:s'),
        $r['lat'] - $dy, $r['lat'] + $dy, $r['lon'] - $dx, $r['lon'] + $dx]);
    $datos = [];
    foreach ($s->fetchAll() as $c) {
        $seg = abs($t0->getTimestamp() - (new DateTimeImmutable($c['fecha_hecho']))->getTimestamp());
        $m = distancia_m($r['lat'], $r['lon'], (float)$c['lat'], (float)$c['lon']);
        if ($m < 100 && $seg < 7200) {
            $datos[] = ['folio' => $c['folio'], 'estado' => $c['estado'], 'estado_etiqueta' => ESTADOS[$c['estado']] ?? $c['estado'],
                'distancia_m' => round($m, 2), 'diferencia_min' => round($seg / 60, 2)];
        }
    }
    usort($datos, fn($a, $b) => [$a['distancia_m'], $a['folio']] <=> [$b['distancia_m'], $b['folio']]);
    responder(['datos' => $datos]);
}

// RF-08.7 · Bitácora, de la más reciente a la más antigua
function consultar_auditoria(): never {
    exigir_moderador();
    $donde = '';
    $args = [];
    $folio = parametro('folio');
    if ($folio !== null && $folio !== '') { $donde = ' WHERE folio = ?'; $args[] = folio_valido($folio); }
    $pagina = entero('pagina', 1, 1, 100000);
    $tam    = entero('por_pagina', 50, 1, 100);
    $salto  = ($pagina - 1) * $tam;
    $s = db()->prepare("SELECT COUNT(*) FROM auditoria_moderacion$donde");
    $s->execute($args);
    $total = (int)$s->fetchColumn();
    $s = db()->prepare("SELECT folio, moderador, fecha, estado_anterior, estado_nuevo, motivo
        FROM auditoria_moderacion$donde ORDER BY id DESC LIMIT $tam OFFSET $salto");
    $s->execute($args);
    $datos = array_map(function (array $f) {
        $f['fecha'] = hora_iso($f['fecha']);
        return $f;
    }, $s->fetchAll());
    responder(['datos' => $datos, 'meta' => ['pagina' => $pagina, 'por_pagina' => $tam, 'total' => $total]]);
}

// Público (E2/E6): consulta de estado por folio, sin más datos del reporte
function estado_publico(string $folio): never {
    $s = db()->prepare('SELECT folio, estado FROM reporte WHERE folio = ?');
    $s->execute([folio_valido($folio)]);
    $f = $s->fetch();
    if (!$f) error_api(404, 'no_encontrado', 'Folio no encontrado');
    $f['estado_etiqueta'] = ESTADOS[$f['estado']] ?? $f['estado'];
    responder($f);
}
