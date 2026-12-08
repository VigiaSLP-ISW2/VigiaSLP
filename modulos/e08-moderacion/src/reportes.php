<?php
function wkt_punto(float $lon, float $lat): string {
    return sprintf('POINT(%.6F %.6F)', $lon, $lat);
}

function crear_reporte(): never {
    $d = cuerpo_json();
    $tipo = $d['tipo'] ?? null;
    if (!is_string($tipo)) error_api(400, 'datos_invalidos', 'Falta el tipo');

    $s = db()->prepare('SELECT publicacion FROM tipo_delito WHERE clave = ? AND activo = 1');
    $s->execute([$tipo]);
    $pub = $s->fetchColumn();
    if ($pub === false) error_api(400, 'tipo_invalido', 'Tipo de delito inexistente o inactivo');

    // Violencia familiar o sexual: no se publica, se orienta
    if ($pub === 'no') {
        responder(['registrado' => false, 'mensaje' =>
            'Este caso no se registra en el mapa. Busca atención especializada; en una emergencia llama al 911.',
            'aviso' => AVISO]);
    }

    // Límites aproximados de la zona de la capital
    $lat = numero($d['lat'] ?? null, 'lat', 22.00, 22.30);
    $lon = numero($d['lon'] ?? null, 'lon', -101.15, -100.80);
    $hecho = fecha($d['fecha_hecho'] ?? null, 'Y-m-d H:i:s', 'fecha_hecho');
    if ($hecho > new DateTimeImmutable()) error_api(400, 'datos_invalidos', 'La fecha del hecho no puede ser futura');
    $desc  = $d['descripcion'] ?? null;
    $canal = $d['canal'] ?? null;
    if (!is_string($desc) || trim($desc) === '' || strlen($desc) > 1000) {
        error_api(400, 'datos_invalidos', 'La descripción es obligatoria (máx. 1000)');
    }
    if (!in_array($canal, ['web', 'telegram'], true)) error_api(400, 'datos_invalidos', 'canal: web o telegram');

    $folio = 'VS-' . strtoupper(bin2hex(random_bytes(5)));
    db()->prepare('INSERT INTO reporte
        (folio, tipo, ubicacion, ubicacion_publica, fecha_hecho, descripcion, canal)
        VALUES (?, ?, ST_GeomFromText(?,4326), ST_GeomFromText(?,4326), ?, ?, ?)')
        ->execute([$folio, $tipo, wkt_punto($lon, $lat), wkt_punto(round($lon, 3), round($lat, 3)),
                   $hecho->format('Y-m-d H:i:s'), trim($desc), $canal]);
    responder(['registrado' => true, 'folio' => $folio, 'estado' => 'pendiente', 'aviso' => AVISO], 201);
}

// Los filtros espaciales usan la ubicación aproximada para no revelar la exacta
function listar_reportes(bool $porRadio): never {
    $donde = ["r.estado = 'validado'"];   // E08: solo se publican los reportes Validados
    $args  = [];
    $puntos = "t.publicacion IN ('punto','aproximado')";

    if ($porRadio) {
        $lat = numero(parametro('lat'), 'lat', -80, 80);
        $lon = numero(parametro('lon'), 'lon', -180, 180);
        $m   = entero('metros', 500, 100, 5000);
        $dy = $m / 111000;
        $dx = $dy / cos(deg2rad($lat));
        $donde[] = $puntos;
        $donde[] = 'MBRIntersects(ST_GeomFromText(?,4326), r.ubicacion_publica)';
        $args[] = caja($lon - $dx, $lat - $dy, $lon + $dx, $lat + $dy);
        $donde[] = '12742000 * ASIN(SQRT(
            POW(SIN(RADIANS(ST_Y(r.ubicacion_publica) - ?) / 2), 2) +
            COS(RADIANS(?)) * COS(RADIANS(ST_Y(r.ubicacion_publica))) *
            POW(SIN(RADIANS(ST_X(r.ubicacion_publica) - ?) / 2), 2))) <= ?';
        array_push($args, $lat, $lat, $lon, $m);
    }

    $bbox = parametro('bbox');
    if ($bbox !== null) {
        $v = explode(',', $bbox);
        if (count($v) !== 4) error_api(400, 'parametro_invalido', 'bbox: minLon,minLat,maxLon,maxLat');
        $a = numero($v[0], 'minLon', -180, 180);
        $b = numero($v[1], 'minLat', -90, 90);
        $c = numero($v[2], 'maxLon', -180, 180);
        $e = numero($v[3], 'maxLat', -90, 90);
        if ($a >= $c || $b >= $e) error_api(400, 'parametro_invalido', 'bbox mal ordenada');
        $donde[] = $puntos;
        $donde[] = 'MBRIntersects(ST_GeomFromText(?,4326), r.ubicacion_publica)';
        $args[] = caja($a, $b, $c, $e);
    }

    $poligono = parametro('poligono');
    if ($poligono !== null) {
        $vertices = [];
        foreach (explode(',', $poligono) as $par) {
            $xy = preg_split('/\s+/', trim($par));
            if (count($xy) !== 2) error_api(400, 'parametro_invalido', 'poligono: "lon lat,lon lat,..."');
            $vertices[] = sprintf('%.6F %.6F', numero($xy[0], 'lon', -180, 180), numero($xy[1], 'lat', -90, 90));
        }
        if (count($vertices) < 4 || count($vertices) > 100 || $vertices[0] !== end($vertices)) {
            error_api(400, 'parametro_invalido', 'El polígono debe cerrarse y tener de 4 a 100 puntos');
        }
        $donde[] = $puntos;
        $donde[] = 'ST_Intersects(ST_GeomFromText(?,4326), r.ubicacion_publica)';
        $args[] = 'POLYGON((' . implode(',', $vertices) . '))';
    }

    if (parametro('colonia') !== null) {
        $donde[] = "t.publicacion <> 'no'";
        $donde[] = 'EXISTS (SELECT 1 FROM colonia c WHERE c.id = ? AND ST_Contains(c.area, r.ubicacion))';
        $args[] = entero('colonia', 1, 1, 1000000);
    }
    $donde[] = "t.publicacion <> 'no'";

    $desde = parametro('desde');
    $hasta = parametro('hasta');
    if ($desde !== null) {
        $donde[] = 'r.fecha_hecho >= ?';
        $args[] = fecha($desde, 'Y-m-d', 'desde')->format('Y-m-d 00:00:00');
    }
    if ($hasta !== null) {
        $donde[] = 'r.fecha_hecho < ?';
        $args[] = fecha($hasta, 'Y-m-d', 'hasta')->modify('+1 day')->format('Y-m-d 00:00:00');
    }
    if (parametro('tipo') !== null) {
        $donde[] = 'r.tipo = ?';
        $args[] = parametro('tipo');
    }

    $ordenes = ['fecha' => 'r.fecha_hecho ASC, r.id ASC', '-fecha' => 'r.fecha_hecho DESC, r.id DESC'];
    $orden = parametro('orden') ?? '-fecha';
    if (!isset($ordenes[$orden])) error_api(400, 'parametro_invalido', 'orden: fecha o -fecha');
    $pagina = entero('pagina', 1, 1, 100000);
    $tam    = entero('por_pagina', 20, 1, 100);
    $salto  = ($pagina - 1) * $tam;

    $base = 'FROM reporte r JOIN tipo_delito t ON t.clave = r.tipo WHERE ' . implode(' AND ', $donde);
    $s = db()->prepare("SELECT COUNT(*) $base");
    $s->execute($args);
    $total = (int)$s->fetchColumn();

    $s = db()->prepare("SELECT r.folio, r.tipo, r.fecha_hecho, r.estado, t.publicacion,
        ST_Y(r.ubicacion_publica) AS lat, ST_X(r.ubicacion_publica) AS lon
        $base ORDER BY {$ordenes[$orden]} LIMIT $tam OFFSET $salto");
    $s->execute($args);
    $datos = array_map(function (array $f) {
        $ver = in_array($f['publicacion'], ['punto', 'aproximado'], true);
        $f['lat'] = $ver ? round((float)$f['lat'], 3) : null;
        $f['lon'] = $ver ? round((float)$f['lon'], 3) : null;
        unset($f['publicacion']);
        return $f;
    }, $s->fetchAll());

    responder(['datos' => $datos,
        'meta' => ['pagina' => $pagina, 'por_pagina' => $tam, 'total' => $total, 'aviso' => AVISO]]);
}

function caja(float $x1, float $y1, float $x2, float $y2): string {
    return sprintf('POLYGON((%1$.6F %2$.6F,%3$.6F %2$.6F,%3$.6F %4$.6F,%1$.6F %4$.6F,%1$.6F %2$.6F))',
        $x1, $y1, $x2, $y2);
}

function geo_inversa(): never {
    $lat = numero(parametro('lat'), 'lat', -90, 90);
    $lon = numero(parametro('lon'), 'lon', -180, 180);
    $res = [];
    foreach (['colonia' => 'id, nombre', 'ageb' => 'id, clave'] as $tabla => $cols) {
        $s = db()->prepare("SELECT $cols FROM $tabla WHERE ST_Contains(area, ST_GeomFromText(?,4326)) LIMIT 1");
        $s->execute([wkt_punto($lon, $lat)]);
        $res[$tabla] = $s->fetch() ?: null;
    }
    responder($res);
}
