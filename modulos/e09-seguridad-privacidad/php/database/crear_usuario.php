<?php
// Uso: php database\crear_usuario.php <usuario> <administrador|moderador>
// La contraseña se pide por teclado (mínimo 12 caracteres). Solo para desarrollo local.
if (PHP_SAPI !== 'cli') exit(1);
require __DIR__ . '/../src/helpers.php';

[, $usuario, $rol] = $argv + [null, '', ''];
if (!preg_match('/^[a-z0-9_.-]{3,50}$/D', $usuario) || !in_array($rol, ['administrador', 'moderador'], true)) {
    fwrite(STDERR, "Uso: php database\\crear_usuario.php <usuario> <administrador|moderador>\n");
    exit(1);
}
echo 'Contrasena (minimo 12 caracteres, se vera al escribirla): ';
$clave = rtrim((string)fgets(STDIN), "\r\n");
if (strlen($clave) < 12) {
    fwrite(STDERR, "La contrasena es muy corta.\n");
    exit(1);
}
try {
    db()->prepare('INSERT INTO usuario (nombre_usuario, password_hash, rol) VALUES (?,?,?)')
        ->execute([$usuario, password_hash($clave, PASSWORD_ARGON2ID), $rol]);
    echo "Usuario creado.\n";
} catch (PDOException $e) {
    fwrite(STDERR, $e->getCode() === '23000' ? "Ese usuario ya existe.\n" : "Error al guardar.\n");
    exit(1);
}