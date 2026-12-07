<?php
// E02 + E08 · Notificaciones automáticas por correo electrónico mediante Resend API (RF-02.4).
// Las credenciales se leen exclusivamente desde config.local.php (nunca en el repositorio).

const CORREO_ESTADOS_META = [
    'pendiente' => [
        'etiqueta' => 'Recibido (pendiente de revisión)',
        'color'    => '#60a5fa',
        'titulo'   => 'Reporte ciudadano registrado correctamente',
        'resumen'  => 'Tu reporte fue recibido en VigíaSLP y ha ingresado a la cola de moderación (E08) para revisión de coherencia y privacidad.',
    ],
    'en_revision' => [
        'etiqueta' => 'En revisión',
        'color'    => '#f59e0b',
        'titulo'   => 'Tu reporte se encuentra en revisión',
        'resumen'  => 'Un moderador ha tomado tu expediente para verificar la coherencia de la ubicación, categoría y posibles reportes duplicados.',
    ],
    'validado' => [
        'etiqueta' => 'Validado',
        'color'    => '#10b981',
        'titulo'   => 'Tu reporte fue validado y publicado',
        'resumen'  => 'El equipo de moderación validó tu reporte. Ya se refleja en la capa ciudadana del Mapa Interactivo (E03) y en el Tablero Analítico (E04) con ubicación aproximada para proteger tu privacidad.',
    ],
    'rechazado' => [
        'etiqueta' => 'Rechazado / Descartado',
        'color'    => '#ef4444',
        'titulo'   => 'Tu reporte fue descartado por moderación',
        'resumen'  => 'Tras la revisión, el reporte no pudo ser publicado en el mapa ciudadano. A continuación se detalla el motivo registrado por moderación.',
    ],
    'duplicado' => [
        'etiqueta' => 'Duplicado',
        'color'    => '#a1a1aa',
        'titulo'   => 'Tu reporte fue agrupado como duplicado',
        'resumen'  => 'Tu reporte coincide en ubicación y horario con otro incidente previamente registrado. Se conserva en la bitácora interna para evitar conteos dobles en las estadísticas.',
    ],
];

function normalizar_correo_contacto(mixed $valor): ?string {
    if (!is_string($valor)) return null;
    $limpio = trim($valor);
    if ($limpio === '') return null;
    if (strlen($limpio) > 254 || preg_match('/[\r\n]/', $limpio)) return null;
    return filter_var($limpio, FILTER_VALIDATE_EMAIL) ? strtolower($limpio) : null;
}

function enmascarar_correo(?string $correo): ?string {
    if ($correo === null || trim($correo) === '') return null;
    $partes = explode('@', trim($correo), 2);
    if (count($partes) !== 2) return '***';
    $local = $partes[0];
    $prefijo = substr($local, 0, min(2, strlen($local)));
    return $prefijo . '***@' . $partes[1];
}

function registrar_log_correo(array $evento): void {
    $evento['fecha'] = date('c');
    @file_put_contents(
        __DIR__ . '/../logs/correo.log',
        json_encode($evento, JSON_UNESCAPED_UNICODE) . PHP_EOL,
        FILE_APPEND | LOCK_EX
    );
}

function construir_html_correo(
    string $titulo,
    string $badgeTexto,
    string $badgeColor,
    string $resumen,
    array $detalles,
    ?string $motivoBloque,
    string $portalUrl
): string {
    $e = static fn(string $v): string => htmlspecialchars($v, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');

    $filasHtml = '';
    foreach ($detalles as $etiqueta => $valor) {
        $filasHtml .= '<tr>'
            . '<td style="padding:10px 12px;border-bottom:1px solid #27272a;color:#a1a1aa;font-size:12px;text-transform:uppercase;letter-spacing:0.06em;width:36%;">' . $e((string)$etiqueta) . '</td>'
            . '<td style="padding:10px 12px;border-bottom:1px solid #27272a;color:#f4f4f5;font-size:13px;font-family:Consolas,Menlo,monospace;">' . $e((string)$valor) . '</td>'
            . '</tr>';
    }

    $bloqueMotivo = '';
    if ($motivoBloque !== null && trim($motivoBloque) !== '') {
        $bloqueMotivo = '<div style="margin:20px 0;padding:14px 16px;background:#11131a;border:1px solid #27272a;border-left:3px solid ' . $e($badgeColor) . ';border-radius:4px;">'
            . '<div style="font-size:11px;text-transform:uppercase;letter-spacing:0.08em;color:#a1a1aa;margin-bottom:6px;">Detalle / Motivo de moderación</div>'
            . '<div style="font-size:13.5px;line-height:1.55;color:#e4e4e7;">' . nl2br($e(trim($motivoBloque))) . '</div>'
            . '</div>';
    }

    $urlConsulta = rtrim($portalUrl, '/') . '/#consultar';

    return '<!doctype html><html lang="es"><head><meta charset="utf-8"></head>'
        . '<body style="margin:0;padding:24px 12px;background:#050507;color:#e4e4e7;font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,Arial,sans-serif;">'
        . '<div style="max-width:600px;margin:0 auto;background:#0e1015;border:1px solid #27272a;border-radius:6px;overflow:hidden;">'
        . '<div style="padding:18px 24px;border-bottom:1px solid #27272a;background:#090a0e;">'
        . '<div style="font-size:11px;letter-spacing:0.14em;text-transform:uppercase;color:#a1a1aa;">VIGÍASLP · SAN LUIS POTOSÍ</div>'
        . '<div style="margin-top:6px;font-size:18px;font-weight:600;color:#ffffff;">' . $e($titulo) . '</div>'
        . '<div style="margin-top:10px;"><span style="display:inline-block;padding:4px 10px;border-radius:3px;font-size:11px;font-weight:600;letter-spacing:0.05em;text-transform:uppercase;background:#181b24;color:' . $e($badgeColor) . ';border:1px solid ' . $e($badgeColor) . ';">' . $e($badgeTexto) . '</span></div>'
        . '</div>'
        . '<div style="padding:22px 24px;">'
        . '<p style="margin:0 0 18px;font-size:14px;line-height:1.6;color:#d4d4d8;">' . $e($resumen) . '</p>'
        . '<table role="presentation" cellspacing="0" cellpadding="0" style="width:100%;border-collapse:collapse;background:#090a0e;border:1px solid #27272a;border-radius:4px;">'
        . $filasHtml
        . '</table>'
        . $bloqueMotivo
        . '<div style="margin-top:20px;">'
        . '<a href="' . $e($urlConsulta) . '" style="display:inline-block;padding:10px 18px;background:#ffffff;color:#050507;text-decoration:none;font-size:13px;font-weight:600;border-radius:4px;">Consultar seguimiento por folio</a>'
        . '</div>'
        . '</div>'
        . '<div style="padding:14px 24px;background:#090a0e;border-top:1px solid #27272a;font-size:11.5px;line-height:1.5;color:#71717a;">'
        . $e(AVISO) . '<br>Correo automático del sistema VigíaSLP. Por privacidad, no respondas con datos personales sensibles.'
        . '</div>'
        . '</div></body></html>';
}

function construir_texto_correo(
    string $titulo,
    string $resumen,
    array $detalles,
    ?string $motivoBloque,
    string $portalUrl
): string {
    $lineas = [
        'VIGIASLP - SAN LUIS POTOSI',
        $titulo,
        str_repeat('-', 48),
        $resumen,
        '',
    ];
    foreach ($detalles as $etiqueta => $valor) {
        $lineas[] = "$etiqueta: $valor";
    }
    if ($motivoBloque !== null && trim($motivoBloque) !== '') {
        $lineas[] = '';
        $lineas[] = 'Detalle / Motivo de moderacion:';
        $lineas[] = trim($motivoBloque);
    }
    $lineas[] = '';
    $lineas[] = 'Consultar seguimiento: ' . rtrim($portalUrl, '/') . '/#consultar';
    $lineas[] = '';
    $lineas[] = AVISO;
    return implode("\n", $lineas);
}

function enviar_correo_resend(string $para, string $asunto, string $html, string $texto): array {
    $cfg = config();
    $apiKey = trim((string)($cfg['resend_api_key'] ?? ''));
    $from   = trim((string)($cfg['resend_from'] ?? 'VigíaSLP <onboarding@resend.dev>'));
    $apiUrl = trim((string)($cfg['resend_api_url'] ?? 'https://api.resend.com/emails'));

    if ($apiKey === '') {
        registrar_log_correo([
            'para'    => enmascarar_correo($para),
            'asunto'  => $asunto,
            'enviado' => false,
            'estado'  => 'no_configurado',
        ]);
        return ['enviado' => false, 'estado' => 'no_configurado'];
    }

    if (!function_exists('curl_init')) {
        registrar_log_correo([
            'para'    => enmascarar_correo($para),
            'asunto'  => $asunto,
            'enviado' => false,
            'estado'  => 'sin_curl',
        ]);
        return ['enviado' => false, 'estado' => 'sin_curl'];
    }

    $payload = json_encode([
        'from'    => $from,
        'to'      => [$para],
        'subject' => $asunto,
        'html'    => $html,
        'text'    => $texto,
    ], JSON_UNESCAPED_UNICODE);

    $ch = curl_init($apiUrl);
    if ($ch === false) {
        return ['enviado' => false, 'estado' => 'error_curl_init'];
    }

    $curlOpts = [
        CURLOPT_POST           => true,
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_CONNECTTIMEOUT => 5,
        CURLOPT_TIMEOUT        => 8,
        CURLOPT_HTTPHEADER     => [
            'Authorization: Bearer ' . $apiKey,
            'Content-Type: application/json',
            'Accept: application/json',
        ],
        CURLOPT_POSTFIELDS     => $payload,
    ];
    if (defined('CURLSSLOPT_NATIVE_CA')) {
        $curlOpts[CURLOPT_SSL_OPTIONS] = CURLSSLOPT_NATIVE_CA;
    }
    $proxy = trim((string)($cfg['resend_proxy'] ?? ''));
    $curlOpts[CURLOPT_PROXY] = $proxy;
    curl_setopt_array($ch, $curlOpts);

    $respBody = curl_exec($ch);
    $curlErr  = curl_error($ch);
    $httpCode = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
    curl_close($ch);

    if ($respBody === false) {
        registrar_log_correo([
            'para'    => enmascarar_correo($para),
            'asunto'  => $asunto,
            'enviado' => false,
            'estado'  => 'error_red',
            'detalle' => $curlErr,
        ]);
        return ['enviado' => false, 'estado' => 'error_red'];
    }

    $json = json_decode((string)$respBody, true);
    $ok = $httpCode >= 200 && $httpCode < 300;

    registrar_log_correo([
        'para'      => enmascarar_correo($para),
        'asunto'    => $asunto,
        'http'      => $httpCode,
        'enviado'   => $ok,
        'resend_id' => $ok && is_array($json) ? ($json['id'] ?? null) : null,
        'detalle'   => !$ok && is_array($json) ? ($json['message'] ?? ($json['name'] ?? 'error_api')) : null,
    ]);

    return [
        'enviado'   => $ok,
        'estado'    => $ok ? 'enviado' : ('http_' . $httpCode),
        'resend_id' => $ok && is_array($json) ? ($json['id'] ?? null) : null,
    ];
}

function notificar_correo_reporte_creado(array $datos): array {
    $correo = normalizar_correo_contacto($datos['correo_contacto'] ?? null);
    if (($datos['modalidad'] ?? 'anonimo') !== 'identificado' || $correo === null) {
        return ['enviado' => false, 'estado' => 'no_aplica'];
    }

    $cfg = config();
    $portalUrl = (string)($cfg['portal_url'] ?? 'http://localhost/vigiaslp');
    $meta = CORREO_ESTADOS_META['pendiente'];
    $folio = (string)($datos['folio'] ?? '');
    $tipoTxt = trim((string)($datos['tipo'] ?? '') . (isset($datos['tipo_nombre']) ? ' · ' . $datos['tipo_nombre'] : ''));
    $numEv = (int)($datos['evidencias_count'] ?? 0);

    $detalles = [
        'Folio único'         => $folio,
        'Categoría'           => $tipoTxt,
        'Fecha del hecho'     => (string)($datos['fecha_hecho'] ?? ''),
        'Estado actual'       => $meta['etiqueta'],
        'Evidencia adjunta'   => $numEv > 0 ? "$numEv archivo(s) validados sin metadatos EXIF" : 'Sin archivos adjuntos',
        'Registrado en'       => date('Y-m-d H:i:s'),
    ];

    $asunto = "[VigíaSLP] Reporte registrado · Folio $folio";
    $html = construir_html_correo($meta['titulo'], $meta['etiqueta'], $meta['color'], $meta['resumen'], $detalles, null, $portalUrl);
    $texto = construir_texto_correo($meta['titulo'], $meta['resumen'], $detalles, null, $portalUrl);

    try {
        return enviar_correo_resend($correo, $asunto, $html, $texto);
    } catch (Throwable $e) {
        registrar_log_correo(['para' => enmascarar_correo($correo), 'asunto' => $asunto, 'enviado' => false, 'estado' => 'excepcion']);
        return ['enviado' => false, 'estado' => 'excepcion'];
    }
}

function notificar_correo_cambio_estado(array $datos): array {
    $correo = normalizar_correo_contacto($datos['correo_contacto'] ?? null);
    if (($datos['modalidad'] ?? 'anonimo') !== 'identificado' || $correo === null) {
        return ['enviado' => false, 'estado' => 'no_aplica'];
    }

    $cfg = config();
    $portalUrl = (string)($cfg['portal_url'] ?? 'http://localhost/vigiaslp');
    $nuevo = (string)($datos['estado_nuevo'] ?? 'en_revision');
    $anterior = (string)($datos['estado_anterior'] ?? '');
    $meta = CORREO_ESTADOS_META[$nuevo] ?? CORREO_ESTADOS_META['en_revision'];
    $metaAnt = CORREO_ESTADOS_META[$anterior]['etiqueta'] ?? $anterior;

    $folio = (string)($datos['folio'] ?? '');
    $tipoTxt = trim((string)($datos['tipo'] ?? '') . (isset($datos['tipo_nombre']) ? ' · ' . $datos['tipo_nombre'] : ''));
    $motivo = trim((string)($datos['motivo'] ?? ''));
    if ($motivo === '' && $nuevo === 'en_revision') {
        $motivo = 'Tu reporte fue asignado a un moderador para verificación de coherencia, ubicación y posibles duplicados.';
    }

    $detalles = [
        'Folio único'         => $folio,
        'Categoría'           => $tipoTxt,
        'Fecha del hecho'     => (string)($datos['fecha_hecho'] ?? ''),
        'Estado anterior'     => $metaAnt,
        'Estado actual'       => $meta['etiqueta'],
        'Actualizado en'      => (string)($datos['fecha_cambio'] ?? date('Y-m-d H:i:s')),
    ];

    $asunto = "[VigíaSLP] Actualización de reporte $folio · {$meta['etiqueta']}";
    $html = construir_html_correo($meta['titulo'], $meta['etiqueta'], $meta['color'], $meta['resumen'], $detalles, $motivo, $portalUrl);
    $texto = construir_texto_correo($meta['titulo'], $meta['resumen'], $detalles, $motivo, $portalUrl);

    try {
        return enviar_correo_resend($correo, $asunto, $html, $texto);
    } catch (Throwable $e) {
        registrar_log_correo(['para' => enmascarar_correo($correo), 'asunto' => $asunto, 'enviado' => false, 'estado' => 'excepcion']);
        return ['enviado' => false, 'estado' => 'excepcion'];
    }
}
