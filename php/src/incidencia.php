<?php
// E05 · Datos oficiales (SESNSP) y cartografía municipal (INEGI / RMGIR).
// Endpoints estrictamente de solo lectura (GET), separados de reportes ciudadanos (E01).

const INFO_OFICIAL_E05 = [
    'fuente'                  => 'SESNSP',
    'codigo_fuente'           => 'SESNSP_2015_2025',
    'nivel_geografico'        => 'municipal',
    'clave_municipio'         => '24028',
    'municipio'               => 'San Luis Potosí',
    'periodo'                 => '2015-2025',
    'metodologia'             => '2015-2025',
    'homologacion_definitiva' => false,
    'advertencia'             => 'Cifras estadísticas oficiales agregadas a nivel municipal (SESNSP). No constituyen reportes ciudadanos de VigíaSLP ni ubicaciones individuales de delitos.',
];

// Valida que únicamente lleguen parámetros permitidos y todos sean cadenas escalares (sin arreglos)
function e05_validar_parametros(array $permitidos): void {
    foreach ($_GET as $clave => $valor) {
        if (!is_string($valor)) {
            error_api(400, 'parametro_invalido', "El parámetro '$clave' debe ser un valor simple");
        }
        if ($clave === 'colonia' || $clave === 'ageb') {
            error_api(
                400,
                'parametro_no_disponible',
                'La incidencia oficial del SESNSP tiene nivel municipal y no está disponible por colonia o AGEB'
            );
        }
        if (!in_array($clave, $permitidos, true)) {
            error_api(400, 'parametro_invalido', "Parámetro no admitido: $clave");
        }
    }
}

function e05_entero_opcional(string $nombre, int $min, int $max): ?int {
    $v = parametro($nombre);
    if ($v === null) return null;
    if ($v === '' || !preg_match('/^\d+$/D', $v)) {
        error_api(400, 'parametro_invalido', "$nombre debe ser un entero entre $min y $max");
    }
    $n = (int)$v;
    if ($n < $min || $n > $max) {
        error_api(400, 'parametro_invalido', "$nombre debe estar entre $min y $max");
    }
    return $n;
}

function e05_texto_opcional(string $nombre, int $max = 150): ?string {
    $v = parametro($nombre);
    if ($v === null) return null;
    $t = trim($v);
    if ($t === '' || strlen($t) > $max) {
        error_api(400, 'parametro_invalido', "$nombre inválido (1 a $max caracteres)");
    }
    return $t;
}

function e05_construir_filtros_incidencia(): array {
    $donde = ["i.clave_municipio = '24028'", "i.metodologia = '2015-2025'"];
    $args  = [];

    $anio = e05_entero_opcional('anio', 2015, 2025);
    if ($anio !== null) {
        $donde[] = 'i.anio = ?';
        $args[]  = $anio;
    }
    $mes = e05_entero_opcional('mes', 1, 12);
    if ($mes !== null) {
        $donde[] = 'i.mes = ?';
        $args[]  = $mes;
    }
    $tipo = e05_texto_opcional('tipo');
    if ($tipo !== null) {
        $donde[] = 'i.tipo_delito_sesnsp = ?';
        $args[]  = $tipo;
    }
    $subtipo = e05_texto_opcional('subtipo');
    if ($subtipo !== null) {
        $donde[] = 'i.subtipo_delito = ?';
        $args[]  = $subtipo;
    }

    return ['WHERE ' . implode(' AND ', $donde), $args];
}

// GET /api/v1/incidencia
function listar_incidencia_oficial(): never {
    e05_validar_parametros(['anio', 'mes', 'tipo', 'subtipo', 'pagina', 'por_pagina']);
    $pagina = entero('pagina', 1, 1, 100000);
    $tam    = entero('por_pagina', 50, 1, 100);
    $salto  = ($pagina - 1) * $tam;

    [$where, $args] = e05_construir_filtros_incidencia();
    $base = "FROM incidencia_sesnsp i JOIN fuente_datos f ON f.id = i.fuente_id $where";

    $s = db()->prepare("SELECT COUNT(*) AS total, COALESCE(SUM(i.cantidad), 0) AS suma $base");
    $s->execute($args);
    $tot = $s->fetch();
    $total = (int)$tot['total'];
    $suma  = (int)$tot['suma'];

    $s = db()->prepare(
        "SELECT i.id, i.clave_municipio, i.anio, i.mes, i.bien_juridico,
                i.tipo_delito_sesnsp, i.subtipo_delito, i.modalidad,
                i.clave_e01, i.cantidad, i.metodologia, f.codigo AS fuente
         $base
         ORDER BY i.anio DESC, i.mes DESC, i.id ASC
         LIMIT $tam OFFSET $salto"
    );
    $s->execute($args);
    $datos = array_map(function (array $f): array {
        $f['id']       = (int)$f['id'];
        $f['anio']     = (int)$f['anio'];
        $f['mes']      = (int)$f['mes'];
        $f['cantidad'] = (int)$f['cantidad'];
        return $f;
    }, $s->fetchAll());

    responder([
        'datos' => $datos,
        'meta'  => [
            'pagina'           => $pagina,
            'por_pagina'       => $tam,
            'total'            => $total,
            'total_paginas'    => $total === 0 ? 0 : (int)ceil($total / $tam),
            'incidencia_total' => $suma,
        ],
        'informacion' => INFO_OFICIAL_E05,
    ]);
}

// GET /api/v1/incidencia/resumen
function resumen_incidencia_oficial(): never {
    e05_validar_parametros(['anio', 'mes', 'tipo', 'subtipo']);
    [$where, $args] = e05_construir_filtros_incidencia();
    $base = "FROM incidencia_sesnsp i $where";

    $s = db()->prepare("SELECT COUNT(*) AS registros, COALESCE(SUM(i.cantidad), 0) AS incidencia_total $base");
    $s->execute($args);
    $gen = $s->fetch();

    $sAnio = db()->prepare(
        "SELECT i.anio, COUNT(*) AS registros, COALESCE(SUM(i.cantidad), 0) AS incidencia
         $base GROUP BY i.anio ORDER BY i.anio ASC"
    );
    $sAnio->execute($args);
    $porAnio = array_map(fn($r) => [
        'anio'       => (int)$r['anio'],
        'registros'  => (int)$r['registros'],
        'incidencia' => (int)$r['incidencia'],
    ], $sAnio->fetchAll());

    $sMes = db()->prepare(
        "SELECT i.anio, i.mes, COUNT(*) AS registros, COALESCE(SUM(i.cantidad), 0) AS incidencia
         $base GROUP BY i.anio, i.mes ORDER BY i.anio ASC, i.mes ASC"
    );
    $sMes->execute($args);
    $porMes = array_map(fn($r) => [
        'anio'       => (int)$r['anio'],
        'mes'        => (int)$r['mes'],
        'registros'  => (int)$r['registros'],
        'incidencia' => (int)$r['incidencia'],
    ], $sMes->fetchAll());

    $sTipo = db()->prepare(
        "SELECT i.tipo_delito_sesnsp, COUNT(*) AS registros, COALESCE(SUM(i.cantidad), 0) AS incidencia
         $base GROUP BY i.tipo_delito_sesnsp ORDER BY incidencia DESC, i.tipo_delito_sesnsp ASC"
    );
    $sTipo->execute($args);
    $porTipo = array_map(fn($r) => [
        'tipo_delito_sesnsp' => $r['tipo_delito_sesnsp'],
        'registros'          => (int)$r['registros'],
        'incidencia'         => (int)$r['incidencia'],
    ], $sTipo->fetchAll());

    responder([
        'resumen' => [
            'registros'        => (int)$gen['registros'],
            'incidencia_total' => (int)$gen['incidencia_total'],
        ],
        'por_anio'    => $porAnio,
        'por_mes'     => $porMes,
        'por_tipo'    => $porTipo,
        'informacion' => INFO_OFICIAL_E05,
    ]);
}

// GET /api/v1/fuentes
function listar_fuentes_oficiales(): never {
    e05_validar_parametros([]);
    $fuentes = db()->query(
        'SELECT id, codigo, nombre, institucion, version, url, fecha_descarga, estado_validacion, observaciones
         FROM fuente_datos ORDER BY id ASC'
    )->fetchAll();
    $fuentes = array_map(function (array $f): array {
        $f['id'] = (int)$f['id'];
        return $f;
    }, $fuentes);

    $bitacora = db()->query(
        'SELECT b.id, f.codigo AS fuente, b.proceso, b.archivo,
                b.registros_leidos, b.registros_cargados, b.registros_excluidos, b.estado, b.registrado_en
         FROM bitacora_carga b JOIN fuente_datos f ON f.id = b.fuente_id
         ORDER BY b.id ASC'
    )->fetchAll();

    responder([
        'datos'    => $fuentes,
        'bitacora' => $bitacora,
        'meta'     => ['total' => count($fuentes)],
    ]);
}

// Convierte WKT Polygon/MultiPolygon (respaldo si MariaDB no incluye ST_AsGeoJSON)
function e05_wkt_a_geojson(string $wkt): ?array {
    $wkt = trim($wkt);
    $parseRing = function (string $ringStr): array {
        $pts = [];
        foreach (explode(',', trim($ringStr)) as $pair) {
            $xy = preg_split('/\s+/', trim($pair));
            if (count($xy) >= 2) {
                $pts[] = [(float)$xy[0], (float)$xy[1]];
            }
        }
        return $pts;
    };

    if (stripos($wkt, 'MULTIPOLYGON') === 0) {
        $inner = trim(substr($wkt, strpos($wkt, '(') + 1, -1));
        $polys = [];
        $depth = 0;
        $start = null;
        $len = strlen($inner);
        for ($i = 0; $i < $len; $i++) {
            $ch = $inner[$i];
            if ($ch === '(') {
                if ($depth === 0) $start = $i;
                $depth++;
            } elseif ($ch === ')') {
                $depth--;
                if ($depth === 0 && $start !== null) {
                    $polyStr = trim(substr($inner, $start + 1, $i - $start - 1));
                    $rings = [];
                    preg_match_all('/\(([^()]+)\)/', $polyStr, $m);
                    foreach ($m[1] as $r) $rings[] = $parseRing($r);
                    $polys[] = $rings;
                    $start = null;
                }
            }
        }
        return ['type' => 'MultiPolygon', 'coordinates' => $polys];
    }

    if (stripos($wkt, 'POLYGON') === 0) {
        $inner = trim(substr($wkt, strpos($wkt, '(') + 1, -1));
        $rings = [];
        preg_match_all('/\(([^()]+)\)/', $inner, $m);
        foreach ($m[1] as $r) $rings[] = $parseRing($r);
        return ['type' => 'Polygon', 'coordinates' => $rings];
    }

    return null;
}

// GET /api/v1/geo/municipio
function geo_municipio_oficial(): never {
    e05_validar_parametros([]);
    $pdo = db();
    $fila = null;
    $geom = null;

    try {
        $fila = $pdo->query(
            "SELECT m.clave, m.nombre, m.poblacion, ST_SRID(m.area) AS srid,
                    ST_AsGeoJSON(m.area) AS geojson, m.fecha_procesamiento, f.codigo AS fuente
             FROM limite_municipal m
             LEFT JOIN fuente_datos f ON f.id = m.fuente_id
             WHERE m.clave = '24028' LIMIT 1"
        )->fetch();
        if ($fila && !empty($fila['geojson'])) {
            $geom = json_decode($fila['geojson'], true);
        }
    } catch (PDOException $e) {
        // Fallback para versiones antiguas de MariaDB sin ST_AsGeoJSON
        $fila = $pdo->query(
            "SELECT m.clave, m.nombre, m.poblacion, ST_SRID(m.area) AS srid,
                    ST_AsText(m.area) AS wkt, m.fecha_procesamiento, f.codigo AS fuente
             FROM limite_municipal m
             LEFT JOIN fuente_datos f ON f.id = m.fuente_id
             WHERE m.clave = '24028' LIMIT 1"
        )->fetch();
        if ($fila && !empty($fila['wkt'])) {
            $geom = e05_wkt_a_geojson($fila['wkt']);
        }
    }

    if (!$fila || !$geom) {
        error_api(404, 'no_encontrado', 'Cartografía municipal no disponible');
    }

    responder([
        'type'     => 'FeatureCollection',
        'crs'      => 'EPSG:4326',
        'features' => [
            [
                'type'       => 'Feature',
                'properties' => [
                    'clave'               => $fila['clave'],
                    'nombre'              => $fila['nombre'],
                    'poblacion'           => $fila['poblacion'] !== null ? (int)$fila['poblacion'] : null,
                    'srid'                => (int)$fila['srid'],
                    'crs'                 => 'EPSG:' . (int)$fila['srid'],
                    'fuente'              => $fila['fuente'] ?? 'INEGI_MG',
                    'fecha_procesamiento' => $fila['fecha_procesamiento'],
                ],
                'geometry' => $geom,
            ],
        ],
    ]);
}
