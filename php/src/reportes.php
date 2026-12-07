<?php
function wkt_punto(float $lon, float $lat): string {
    return sprintf('POINT(%.6F %.6F)', $lon, $lat);
}

/**
 * Redacta un breve resumen preventivo en español a partir de la categoría y descripción del reporte,
 * eliminando posibles datos personales (correos, teléfonos, URLs o placas) y sin exponer el texto crudo.
 */
function redactar_resumen_publico(string $tipoNombre, ?string $descripcion): string {
    $cat = trim($tipoNombre) !== '' ? trim($tipoNombre) : 'Incidente ciudadano';
    $txt = trim((string)$descripcion);
    if ($txt === '' || preg_match('/^(dato sint[eé]tico|reporte sint[eé]tico)/iu', $txt)) {
        return "Incidente reportado de {$cat} en la zona.";
    }

    // Saneamiento preventivo de posibles datos sensibles
    $txt = preg_replace('/https?:\/\/\S+/iu', '[enlace]', $txt) ?? $txt;
    $txt = preg_replace('/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/iu', '[correo]', $txt) ?? $txt;
    $txt = preg_replace('/\b(?:\+?\d[\d\s\-()]{7,}\d)\b/u', '[teléfono]', $txt) ?? $txt;
    $txt = preg_replace('/\b(?=[A-Z0-9\-]{5,10}\b)(?=.*\d)(?=.*[A-Z])[A-Z]{2,3}[-\s]?\d{2,4}[-\s]?[A-Z0-9]{0,2}\b/u', '[placas]', $txt) ?? $txt;
    $txt = preg_replace('/\s+/u', ' ', $txt) ?? $txt;
    $txt = trim($txt, " \t\n\r\0\x0B.;:-");

    // Evitar redundancia si la descripción solo repite el nombre de la categoría
    $norm = static function (string $s): string {
        $s = mb_strtolower($s, 'UTF-8');
        $s = strtr($s, ['á' => 'a', 'é' => 'e', 'í' => 'i', 'ó' => 'o', 'ú' => 'u', 'ü' => 'u', 'ñ' => 'n']);
        $s = preg_replace('/[^a-z0-9\s]/', '', $s) ?? '';
        return trim(preg_replace('/\s+/', ' ', $s) ?? '');
    };
    $normDesc = $norm($txt);
    $normCat  = $norm($cat);
    if ($normDesc === '' || $normDesc === $normCat || ($normCat !== '' && str_contains($normCat, $normDesc) && strlen($normDesc) < 28)) {
        return "Incidente reportado de {$cat} en la zona.";
    }

    // Tomar primera idea/oración breve (máx. 150 caracteres sin cortar palabras)
    if (preg_match('/^(.{25,150}?)[.!?](?:\s|$)/u', $txt, $m)) {
        $extracto = trim($m[1]);
    } elseif (mb_strlen($txt, 'UTF-8') > 150) {
        $corte = mb_substr($txt, 0, 149, 'UTF-8');
        $esp = mb_strrpos($corte, ' ', 0, 'UTF-8');
        $extracto = rtrim($esp !== false && $esp > 40 ? mb_substr($corte, 0, $esp, 'UTF-8') : $corte, ' ,;:-') . '…';
    } else {
        $extracto = $txt;
    }

    // Minúscula inicial tras los dos puntos salvo siglas/nombres en mayúscula sostenida
    $primera = mb_substr($extracto, 0, 1, 'UTF-8');
    $segunda = mb_substr($extracto, 1, 1, 'UTF-8');
    if ($primera !== '' && $segunda !== '' && mb_strtolower($segunda, 'UTF-8') === $segunda) {
        $extracto = mb_strtolower($primera, 'UTF-8') . mb_substr($extracto, 1, null, 'UTF-8');
    }
    if (!str_ends_with($extracto, '…') && !str_ends_with($extracto, '.')) {
        $extracto .= '.';
    }

    return "{$cat}: {$extracto}";
}

function crear_reporte(): never {
    $contentType = strtolower((string)($_SERVER['CONTENT_TYPE'] ?? ''));
    $esMultipart = str_starts_with($contentType, 'multipart/form-data');
    $d = $esMultipart ? $_POST : cuerpo_json();

    $tipo = $d['tipo'] ?? null;
    if (!is_string($tipo)) error_api(400, 'datos_invalidos', 'Falta el tipo');

    $s = db()->prepare('SELECT nombre, publicacion FROM tipo_delito WHERE clave = ? AND activo = 1');
    $s->execute([$tipo]);
    $tipoFila = $s->fetch();
    if ($tipoFila === false) error_api(400, 'tipo_invalido', 'Tipo de delito inexistente o inactivo');
    $tipoNombre = (string)$tipoFila['nombre'];
    $pub = (string)$tipoFila['publicacion'];

    // Violencia familiar o sexual: no se publica ni guarda evidencia/correo, se orienta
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

    // RF-02.4 · Modalidad y correo electrónico privado para seguimiento
    $modalidadRaw = $d['modalidad'] ?? 'anonimo';
    $modalidad = is_string($modalidadRaw) ? strtolower(trim($modalidadRaw)) : '';
    if ($modalidad === '') $modalidad = 'anonimo';
    if (!in_array($modalidad, ['anonimo', 'identificado'], true)) {
        error_api(400, 'datos_invalidos', 'modalidad: anonimo o identificado');
    }
    $correoContacto = null;
    if ($modalidad === 'identificado') {
        $correoRaw = $d['correo_contacto'] ?? ($d['correo_verificado'] ?? null);
        $correoContacto = normalizar_correo_contacto($correoRaw);
        if ($correoContacto === null) {
            error_api(400, 'datos_invalidos', 'Indica un correo electrónico válido para la modalidad identificada');
        }
    }

    // RF-02.5 · Validar y limpiar EXIF de imágenes adjuntas antes de insertar el reporte
    $evidenciasPreparadas = $esMultipart ? preparar_evidencias_subidas() : [];

    $folio = 'VS-' . strtoupper(bin2hex(random_bytes(5)));
    $pdo = db();
    $pdo->beginTransaction();
    try {
        $pdo->prepare('INSERT INTO reporte
            (folio, tipo, ubicacion, ubicacion_publica, fecha_hecho, descripcion, canal, modalidad, correo_contacto)
            VALUES (?, ?, ST_GeomFromText(?,4326), ST_GeomFromText(?,4326), ?, ?, ?, ?, ?)')
            ->execute([
                $folio,
                $tipo,
                wkt_punto($lon, $lat),
                wkt_punto(round($lon, 3), round($lat, 3)),
                $hecho->format('Y-m-d H:i:s'),
                trim($desc),
                $canal,
                $modalidad,
                $correoContacto,
            ]);
        $evidenciasGuardadas = guardar_evidencias_reporte($folio, $evidenciasPreparadas);
        $pdo->commit();
    } catch (Throwable $e) {
        if ($pdo->inTransaction()) $pdo->rollBack();
        throw $e;
    }

    $resCorreo = notificar_correo_reporte_creado([
        'folio'            => $folio,
        'tipo'             => $tipo,
        'tipo_nombre'      => $tipoNombre,
        'fecha_hecho'      => $hecho->format('Y-m-d H:i:s'),
        'modalidad'        => $modalidad,
        'correo_contacto'  => $correoContacto,
        'evidencias_count' => count($evidenciasGuardadas),
    ]);

    responder([
        'registrado'           => true,
        'folio'                => $folio,
        'estado'               => 'pendiente',
        'modalidad'            => $modalidad,
        'evidencias_guardadas' => count($evidenciasGuardadas),
        'correo_notificado'    => (bool)$resCorreo['enviado'],
        'correo_estado'        => $resCorreo['estado'],
        'aviso'                => AVISO,
    ], 201);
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

    $s = db()->prepare("SELECT r.folio, r.tipo, t.nombre AS tipo_nombre, r.fecha_hecho, r.estado,
        t.publicacion, r.descripcion,
        UNIX_TIMESTAMP(r.creado_en) AS creado_ts,
        (SELECT MAX(a.fecha) FROM auditoria_moderacion a
         WHERE a.folio = r.folio AND a.estado_nuevo = 'validado') AS validado_en,
        ST_Y(r.ubicacion_publica) AS lat, ST_X(r.ubicacion_publica) AS lon
        $base ORDER BY {$ordenes[$orden]} LIMIT $tam OFFSET $salto");
    $s->execute($args);
    $tzSlp = new DateTimeZone('America/Mexico_City');
    $datos = array_map(function (array $f) use ($tzSlp) {
        $ver = in_array($f['publicacion'], ['punto', 'aproximado'], true);
        $f['lat'] = $ver ? round((float)$f['lat'], 3) : null;
        $f['lon'] = $ver ? round((float)$f['lon'], 3) : null;
        $f['resumen'] = redactar_resumen_publico((string)$f['tipo_nombre'], $f['descripcion'] ?? null);

        $descRaw = trim((string)($f['descripcion'] ?? ''));
        $esSemilla = (bool)preg_match('/^VS-0{6,}\d+$/', (string)$f['folio'])
            || (bool)preg_match('/^(dato sint[eé]tico|reporte sint[eé]tico)/iu', $descRaw);

        $creadoTs = isset($f['creado_ts']) ? (int)$f['creado_ts'] : 0;
        $validadoTs = 0;
        if (!empty($f['validado_en'])) {
            try {
                $validadoTs = (new DateTimeImmutable((string)$f['validado_en'], $tzSlp))->getTimestamp();
            } catch (Throwable $e) {
                $validadoTs = 0;
            }
        }
        // Para filas semilla de seed.sql (validadas por carga-inicial-E08), usar siempre su fecha_hecho
        // histórica y nunca la hora de importación de la BD en un servidor nuevo.
        if ($esSemilla && !empty($f['fecha_hecho'])) {
            try {
                $hechoTs = (new DateTimeImmutable((string)$f['fecha_hecho'], $tzSlp))->getTimestamp();
                if ($hechoTs > 0) {
                    $creadoTs = $hechoTs;
                    $validadoTs = $hechoTs;
                }
            } catch (Throwable $e) {
                // conservar timestamps previos
            }
        }
        $publicadoTs = max($creadoTs, $validadoTs);
        $f['creado_en'] = $creadoTs > 0
            ? (new DateTimeImmutable('@' . $creadoTs))->setTimezone($tzSlp)->format(DateTimeInterface::ATOM)
            : null;
        $f['publicado_en'] = $publicadoTs > 0
            ? (new DateTimeImmutable('@' . $publicadoTs))->setTimezone($tzSlp)->format(DateTimeInterface::ATOM)
            : null;
        $f['publicado_ts'] = $publicadoTs > 0 ? $publicadoTs : null;
        $f['es_semilla'] = $esSemilla;

        unset($f['publicacion'], $f['descripcion'], $f['creado_ts'], $f['validado_en']);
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
