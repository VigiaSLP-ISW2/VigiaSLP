<?php
// E09 · Seguridad: contraseñas Argon2id, JWT HS256, roles y límite de peticiones.

const ROLES_VALIDOS = ['moderador', 'administrador'];
const MAX_FALLOS_LOGIN = 5;
const VENTANA_LOGIN_MIN = 15;

function b64u(string $s): string {
    return rtrim(strtr(base64_encode($s), '+/', '-_'), '=');
}

function b64u_inv(string $s): string {
    return (string)base64_decode(strtr($s, '-_', '+/'), true);
}

function secreto_jwt(): string {
    $s = config()['jwt_secret'] ?? '';
    if (!is_string($s) || strlen($s) < 32) {
        throw new RuntimeException('jwt_secret ausente o menor a 32 caracteres');
    }
    return $s;
}

function jwt_emitir(int $id, string $rol, int $segundos): string {
    $ahora = time();
    $h = b64u(json_encode(['alg' => 'HS256', 'typ' => 'JWT']));
    $p = b64u(json_encode(['sub' => $id, 'rol' => $rol, 'iat' => $ahora, 'exp' => $ahora + $segundos]));
    return "$h.$p." . b64u(hash_hmac('sha256', "$h.$p", secreto_jwt(), true));
}

// Nunca se confía en el algoritmo que declare el token: solo se acepta HS256.
function jwt_verificar(string $token): ?array {
    $partes = explode('.', $token);
    if (count($partes) !== 3) return null;
    [$h, $p, $f] = $partes;
    $cab = json_decode(b64u_inv($h), true);
    if (!is_array($cab) || ($cab['alg'] ?? null) !== 'HS256') return null;
    $esperada = b64u(hash_hmac('sha256', "$h.$p", secreto_jwt(), true));
    if (!hash_equals($esperada, $f)) return null;
    $d = json_decode(b64u_inv($p), true);
    if (!is_array($d) || !is_int($d['exp'] ?? null) || !is_int($d['sub'] ?? null)
        || !in_array($d['rol'] ?? null, ROLES_VALIDOS, true) || $d['exp'] <= time()) {
        return null;
    }
    return $d;
}

// Solo se omite el login si la opción está encendida Y la petición es local.
function acceso_local_sin_clave(): bool {
    return (config()['auth_local_bypass'] ?? false) === true && es_local();
}

function token_bearer(): ?string {
    $h = $_SERVER['HTTP_AUTHORIZATION'] ?? $_SERVER['REDIRECT_HTTP_AUTHORIZATION'] ?? '';
    return preg_match('/^Bearer ([A-Za-z0-9_\-.]+)$/D', $h, $m) ? $m[1] : null;
}

function exigir_rol(string ...$roles): array {
    if (acceso_local_sin_clave()) return ['sub' => 0, 'rol' => 'administrador'];
    $token = token_bearer();
    $datos = $token === null ? null : jwt_verificar($token);
    if ($datos === null) {
        header('WWW-Authenticate: Bearer');
        error_api(401, 'no_autenticado', 'Inicia sesión para continuar');
    }
    if (!in_array($datos['rol'], $roles, true)) {
        error_api(403, 'prohibido', 'Operación no autorizada');
    }
    return $datos;
}

// ---- Límite de peticiones por IP ----
function ip_cliente(): string {
    return $_SERVER['REMOTE_ADDR'] ?? '0.0.0.0';
}

function exceso_de_tasa(string $accion, int $max, int $minutos): void {
    $s = db()->prepare("SELECT COUNT(*) FROM limite_tasa
        WHERE ip = ? AND accion = ? AND creado_en > (NOW() - INTERVAL $minutos MINUTE)");
    $s->execute([ip_cliente(), $accion]);
    if ((int)$s->fetchColumn() >= $max) {
        header('Retry-After: ' . ($minutos * 60));
        error_api(429, 'demasiadas_peticiones', 'Demasiadas peticiones. Intenta de nuevo más tarde.');
    }
}

function anotar_peticion(string $accion): void {
    db()->exec('DELETE FROM limite_tasa WHERE creado_en < (NOW() - INTERVAL 1 DAY)');
    db()->prepare('INSERT INTO limite_tasa (ip, accion) VALUES (?, ?)')->execute([ip_cliente(), $accion]);
}

// RF-09.2: cada intento de crear un reporte cuenta, sea válido o no.
function limitar_creacion_reportes(): void {
    $max = (int)(config()['limite_reportes_max'] ?? 10);
    $min = (int)(config()['limite_reportes_minutos'] ?? 10);
    exceso_de_tasa('reporte', $max, $min);
    anotar_peticion('reporte');
}

// ---- Login ----
function iniciar_sesion(): never {
    exceso_de_tasa('login', MAX_FALLOS_LOGIN, VENTANA_LOGIN_MIN);
    $d = cuerpo_json();
    $usuario = is_string($d['usuario'] ?? null) ? trim($d['usuario']) : '';
    $clave   = is_string($d['password'] ?? null) ? $d['password'] : '';
    if ($usuario === '' || strlen($usuario) > 50 || $clave === '' || strlen($clave) > 200) {
        error_api(400, 'datos_invalidos', 'Indica usuario y password');
    }

    $s = db()->prepare('SELECT id, password_hash, rol FROM usuario WHERE nombre_usuario = ? AND activo = 1');
    $s->execute([$usuario]);
    $fila = $s->fetch();

    // Con usuario inexistente se verifica contra un hash de relleno, para no revelar si existe.
    static $relleno = null;
    $hash = $fila ? $fila['password_hash'] : ($relleno ??= password_hash('relleno', PASSWORD_ARGON2ID));
    $correcta = password_verify($clave, $hash);

    if (!$fila || !$correcta) {
        anotar_peticion('login');
        error_api(401, 'credenciales_invalidas', 'Usuario o contraseña incorrectos');
    }

    db()->prepare("DELETE FROM limite_tasa WHERE ip = ? AND accion = 'login'")->execute([ip_cliente()]);
    $segundos = (int)(config()['jwt_minutos'] ?? 30) * 60;
    header('Cache-Control: no-store');
    responder([
        'token'     => jwt_emitir((int)$fila['id'], $fila['rol'], $segundos),
        'tipo'      => 'Bearer',
        'expira_en' => $segundos,
        'rol'       => $fila['rol'],
    ]);
}