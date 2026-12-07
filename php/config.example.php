<?php

return [
    'db_host'     => '127.0.0.1',
    'db_name'     => 'vigiaslp',
    'db_user'     => 'root',
    'db_pass'     => '',
    'cors_origin' => 'http://localhost:5173',
    // --- E09: seguridad ---
    'jwt_secret'              => '',    // obligatorio, mínimo 32 caracteres; solo en config.local.php
    'jwt_minutos'             => 30,
    'auth_local_bypass'       => false, // true solo en desarrollo: omite el login desde localhost
    'limite_reportes_max'     => 10,    // máximo de POST /reportes por IP...
    'limite_reportes_minutos' => 10,    // ...en esta ventana de minutos
    // --- E02/E08: notificaciones por correo (Resend API) ---
    'resend_api_key'          => '',    // API Key de Resend (re_...); solo en config.local.php
    'resend_from'             => 'VigíaSLP <onboarding@resend.dev>',
    'portal_url'              => 'http://localhost/vigiaslp',
];