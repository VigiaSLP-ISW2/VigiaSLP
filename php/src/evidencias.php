<?php
// E02 + E08 · Recepción, saneamiento EXIF y entrega autenticada de evidencias fotográficas (RF-02.5).
// Reglas: máx. 2 imágenes JPG/PNG, ≤ 5 MB c/u, sin metadatos EXIF y nunca públicas sin JWT de moderación.

const EVIDENCIAS_MAX_ARCHIVOS = 2;
const EVIDENCIAS_MAX_BYTES    = 5 * 1024 * 1024;
const EVIDENCIAS_MIMES        = [
    'image/jpeg' => 'jpg',
    'image/png'  => 'png',
];

function directorio_evidencias(): string {
    return __DIR__ . '/../storage/evidencias';
}

/**
 * Elimina de forma sin pérdida todos los segmentos APP1..APP15 (EXIF, GPS, XMP, IPTC)
 * y COM (comentarios) de un flujo JPEG, conservando únicamente los datos de imagen.
 */
function limpiar_metadatos_jpeg(string $bin): string {
    $len = strlen($bin);
    if ($len < 4 || $bin[0] !== "\xFF" || $bin[1] !== "\xD8") {
        error_api(400, 'evidencia_invalida', 'El archivo JPEG no tiene una cabecera válida');
    }

    $out = "\xFF\xD8";
    $pos = 2;

    while ($pos < $len) {
        // Avanzar hasta el siguiente marcador 0xFF
        if ($bin[$pos] !== "\xFF") {
            $pos++;
            continue;
        }
        while ($pos < $len && $bin[$pos] === "\xFF") {
            $pos++;
        }
        if ($pos >= $len) break;

        $marker = ord($bin[$pos]);
        $pos++;

        // EOI (0xD9): fin de imagen
        if ($marker === 0xD9) {
            $out .= "\xFF\xD9";
            break;
        }
        // Marcadores sin longitud (RST0..RST7, TEM)
        if ($marker === 0x01 || ($marker >= 0xD0 && $marker <= 0xD7)) {
            $out .= "\xFF" . chr($marker);
            continue;
        }
        // SOS (0xDA): a partir de aquí viene el flujo comprimido hasta EOI
        if ($marker === 0xDA) {
            $out .= "\xFF\xDA" . substr($bin, $pos);
            break;
        }

        if ($pos + 2 > $len) break;
        $segLen = unpack('n', substr($bin, $pos, 2))[1];
        if ($segLen < 2 || $pos + $segLen > $len) {
            error_api(400, 'evidencia_invalida', 'Estructura JPEG corrupta o incompleta');
        }

        // Descartar APP1..APP15 (EXIF/GPS/XMP/IPTC) y COM (0xFE); conservar APP0 (JFIF) y tablas de imagen
        $esMetadato = ($marker >= 0xE1 && $marker <= 0xEF) || $marker === 0xFE;
        if (!$esMetadato) {
            $out .= "\xFF" . chr($marker) . substr($bin, $pos, $segLen);
        }
        $pos += $segLen;
    }

    return $out;
}

/**
 * Conserva únicamente los chunks críticos y de color estándar de un PNG,
 * eliminando metadatos eXIf, tEXt, zTXt, iTXt y tIME.
 */
function limpiar_metadatos_png(string $bin): string {
    $firma = "\x89PNG\r\n\x1A\n";
    if (strlen($bin) < 24 || substr($bin, 0, 8) !== $firma) {
        error_api(400, 'evidencia_invalida', 'El archivo PNG no tiene una cabecera válida');
    }

    $permitidos = [
        'IHDR' => true,
        'PLTE' => true,
        'IDAT' => true,
        'IEND' => true,
        'tRNS' => true,
        'gAMA' => true,
        'cHRM' => true,
        'sRGB' => true,
        'bKGD' => true,
        'pHYs' => true,
    ];

    $out = $firma;
    $pos = 8;
    $len = strlen($bin);

    while ($pos + 12 <= $len) {
        $chunkLen = unpack('N', substr($bin, $pos, 4))[1];
        $chunkType = substr($bin, $pos + 4, 4);
        $totalChunk = 12 + $chunkLen;
        if ($chunkLen < 0 || $pos + $totalChunk > $len) {
            error_api(400, 'evidencia_invalida', 'Estructura PNG corrupta o incompleta');
        }
        if (isset($permitidos[$chunkType])) {
            $out .= substr($bin, $pos, $totalChunk);
        }
        $pos += $totalChunk;
        if ($chunkType === 'IEND') break;
    }

    return $out;
}

/**
 * Valida los archivos subidos en $_FILES['evidencias'] (máx. 2, JPG/PNG, ≤ 5 MB)
 * y devuelve los binarios ya saneados sin EXIF, listos para persistirse tras crear el reporte.
 */
function preparar_evidencias_subidas(): array {
    if (empty($_FILES) || !isset($_FILES['evidencias'])) {
        return [];
    }

    $raw = $_FILES['evidencias'];
    $entradas = [];

    if (is_array($raw['name'])) {
        $n = count($raw['name']);
        for ($i = 0; $i < $n; $i++) {
            $err = (int)($raw['error'][$i] ?? UPLOAD_ERR_NO_FILE);
            if ($err === UPLOAD_ERR_NO_FILE) continue;
            $entradas[] = [
                'name'     => (string)($raw['name'][$i] ?? ''),
                'tmp_name' => (string)($raw['tmp_name'][$i] ?? ''),
                'error'    => $err,
                'size'     => (int)($raw['size'][$i] ?? 0),
            ];
        }
    } else {
        $err = (int)($raw['error'] ?? UPLOAD_ERR_NO_FILE);
        if ($err !== UPLOAD_ERR_NO_FILE) {
            $entradas[] = [
                'name'     => (string)($raw['name'] ?? ''),
                'tmp_name' => (string)($raw['tmp_name'] ?? ''),
                'error'    => $err,
                'size'     => (int)($raw['size'] ?? 0),
            ];
        }
    }

    if (count($entradas) > EVIDENCIAS_MAX_ARCHIVOS) {
        error_api(400, 'evidencia_invalida', 'Solo se permiten hasta 2 evidencias fotográficas por reporte');
    }

    $finfo = new finfo(FILEINFO_MIME_TYPE);
    $preparadas = [];

    foreach ($entradas as $archivo) {
        if ($archivo['error'] !== UPLOAD_ERR_OK) {
            if ($archivo['error'] === UPLOAD_ERR_INI_SIZE || $archivo['error'] === UPLOAD_ERR_FORM_SIZE) {
                error_api(400, 'evidencia_invalida', 'Cada imagen debe pesar máximo 5 MB');
            }
            error_api(400, 'evidencia_invalida', 'No se pudo recibir una de las imágenes adjuntas');
        }
        if ($archivo['size'] <= 0 || $archivo['size'] > EVIDENCIAS_MAX_BYTES) {
            error_api(400, 'evidencia_invalida', 'Cada imagen debe pesar entre 1 byte y 5 MB');
        }
        if ($archivo['tmp_name'] === '' || !is_file($archivo['tmp_name'])) {
            error_api(400, 'evidencia_invalida', 'Archivo temporal de evidencia no encontrado');
        }

        $bin = file_get_contents($archivo['tmp_name']);
        if ($bin === false || strlen($bin) === 0 || strlen($bin) > EVIDENCIAS_MAX_BYTES) {
            error_api(400, 'evidencia_invalida', 'No se pudo leer el contenido de la imagen');
        }

        $mime = (string)$finfo->buffer($bin);
        if (!isset(EVIDENCIAS_MIMES[$mime])) {
            error_api(400, 'evidencia_invalida', 'Solo se permiten imágenes reales en formato JPG o PNG');
        }

        $dim = @getimagesizefromstring($bin);
        if (!is_array($dim) || ($dim[0] ?? 0) < 1 || ($dim[1] ?? 0) < 1) {
            error_api(400, 'evidencia_invalida', 'El archivo adjunto no es una imagen válida');
        }

        $limpio = $mime === 'image/jpeg'
            ? limpiar_metadatos_jpeg($bin)
            : limpiar_metadatos_png($bin);

        // Confirmar que la imagen saneada sigue siendo una imagen válida
        $dimPost = @getimagesizefromstring($limpio);
        if (!is_array($dimPost) || ($dimPost[0] ?? 0) < 1 || ($dimPost[1] ?? 0) < 1) {
            error_api(400, 'evidencia_invalida', 'Error al sanear los metadatos de la imagen');
        }

        $preparadas[] = [
            'bin'          => $limpio,
            'mime'         => $mime,
            'ext'          => EVIDENCIAS_MIMES[$mime],
            'tamano_bytes' => strlen($limpio),
        ];
    }

    return $preparadas;
}

function guardar_evidencias_reporte(string $folio, array $preparadas): array {
    if (!$preparadas) return [];

    $dir = directorio_evidencias();
    if (!is_dir($dir) && !mkdir($dir, 0750, true) && !is_dir($dir)) {
        throw new RuntimeException('No se pudo crear el directorio privado de evidencias');
    }

    $escritos = [];
    $guardadas = [];
    $stmt = db()->prepare(
        'INSERT INTO reporte_evidencia (folio, archivo, mime, tamano_bytes) VALUES (?, ?, ?, ?)'
    );

    try {
        foreach ($preparadas as $ev) {
            $nombre = bin2hex(random_bytes(16)) . '.' . $ev['ext'];
            $ruta = $dir . DIRECTORY_SEPARATOR . $nombre;
            if (file_put_contents($ruta, $ev['bin'], LOCK_EX) === false) {
                throw new RuntimeException('No se pudo escribir archivo de evidencia');
            }
            $escritos[] = $ruta;
            $stmt->execute([$folio, $nombre, $ev['mime'], $ev['tamano_bytes']]);
            $guardadas[] = [
                'id'           => (int)db()->lastInsertId(),
                'mime'         => $ev['mime'],
                'tamano_bytes' => $ev['tamano_bytes'],
            ];
        }
    } catch (Throwable $e) {
        foreach ($escritos as $ruta) {
            @unlink($ruta);
        }
        throw $e;
    }

    return $guardadas;
}

function listar_evidencias_folio(string $folio): array {
    $s = db()->prepare(
        'SELECT id, mime, tamano_bytes, creado_en FROM reporte_evidencia WHERE folio = ? ORDER BY id ASC'
    );
    $s->execute([$folio]);
    return array_map(static function (array $f): array {
        return [
            'id'           => (int)$f['id'],
            'mime'         => $f['mime'],
            'tamano_bytes' => (int)$f['tamano_bytes'],
            'creado_en'    => $f['creado_en'],
        ];
    }, $s->fetchAll());
}

// Endpoint privado (E08 + E09): entrega binaria de evidencia solo a moderador/administrador con JWT válido
function servir_evidencia_moderacion(string $folio, int $evidenciaId): never {
    exigir_moderador();
    $folio = folio_valido($folio);
    if ($evidenciaId < 1) {
        error_api(404, 'no_encontrado', 'Evidencia no encontrada');
    }

    $s = db()->prepare('SELECT archivo, mime, tamano_bytes FROM reporte_evidencia WHERE id = ? AND folio = ?');
    $s->execute([$evidenciaId, $folio]);
    $fila = $s->fetch();
    if (!$fila) {
        error_api(404, 'no_encontrado', 'Evidencia no encontrada');
    }

    $baseDir = realpath(directorio_evidencias());
    $ruta = $baseDir ? realpath($baseDir . DIRECTORY_SEPARATOR . $fila['archivo']) : false;
    if (!$baseDir || !$ruta || !str_starts_with($ruta, $baseDir . DIRECTORY_SEPARATOR) || !is_file($ruta)) {
        error_api(404, 'no_encontrado', 'Archivo de evidencia no disponible');
    }

    $mime = isset(EVIDENCIAS_MIMES[$fila['mime']]) ? $fila['mime'] : 'application/octet-stream';
    http_response_code(200);
    header('Content-Type: ' . $mime);
    header('Content-Length: ' . filesize($ruta));
    header('Content-Disposition: inline; filename="evidencia-' . $evidenciaId . '.' . (EVIDENCIAS_MIMES[$mime] ?? 'bin') . '"');
    header('Cache-Control: private, no-store, max-age=0');
    header('X-Content-Type-Options: nosniff');
    readfile($ruta);
    exit;
}
