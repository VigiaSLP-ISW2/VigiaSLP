<?php
function listar_tipos(): never {
    $total  = (int)db()->query('SELECT COUNT(*) FROM tipo_delito WHERE activo = 1')->fetchColumn();
    $pagina = entero('pagina', 1, 1, 100000);
    $tam    = entero('por_pagina', 50, 1, 100);
    $salto  = ($pagina - 1) * $tam;
    $datos  = db()->query("SELECT clave, nombre, publicacion FROM tipo_delito
        WHERE activo = 1 ORDER BY clave LIMIT $tam OFFSET $salto")->fetchAll();
    responder(['datos' => $datos, 'meta' => ['pagina' => $pagina, 'por_pagina' => $tam, 'total' => $total]]);
}

function alta_tipo(): never {
   exigir_rol('administrador');
    $d = cuerpo_json();
    $clave  = $d['clave'] ?? null;
    $nombre = is_string($d['nombre'] ?? null) ? trim($d['nombre']) : '';
    $pub    = $d['publicacion'] ?? null;
    if (!is_string($clave) || !preg_match('/^[A-Z]{3}$/D', $clave) || $nombre === '' || strlen($nombre) > 80
        || !in_array($pub, ['punto', 'aproximado', 'colonia', 'no'], true)) {
        error_api(400, 'datos_invalidos', 'Revisa clave, nombre (máx. 80) y publicacion');
    }
    try {
        db()->prepare('INSERT INTO tipo_delito (clave, nombre, publicacion) VALUES (?,?,?)')
            ->execute([$clave, $nombre, $pub]);
    } catch (PDOException $e) {
        if ($e->getCode() === '23000') error_api(409, 'duplicado', 'La clave ya existe');
        throw $e;
    }
    responder(['clave' => $clave], 201);
}

function baja_tipo(string $clave): never {
    exigir_rol('administrador');
    $s = db()->prepare('UPDATE tipo_delito SET activo = 0 WHERE clave = ? AND activo = 1');
    $s->execute([$clave]);
    if ($s->rowCount() === 0) error_api(404, 'no_encontrado', 'Tipo inexistente o ya dado de baja');
    responder(['clave' => $clave, 'activo' => false]);
}
