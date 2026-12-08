<#
.SYNOPSIS
    Instalador automático de VigíaSLP (Sistema Integrado E01+E02+E04+E05+E06+E07+E08+E09).
.DESCRIPTION
    Automatiza en un solo paso: detección de XAMPP/Python, arranque de Apache y MySQL,
    despliegue en C:\xampp\htdocs\vigiaslp, generación de config.local.php (UTF-8 sin BOM),
    carga ordenada de los 11 scripts SQL, creación de cuentas de prueba (admin/moderador1),
    creación del entorno Python (.venv + .env) del bot unificado y verificación en vivo.
#>
param(
    [string]$XamppDir = "",
    [string]$MySqlUser = "root",
    [string]$MySqlPass = "",
    [string]$TelegramToken = "",
    [string]$ResendApiKey = "",
    [string]$ResendFrom = "",
    [switch]$ResetDB,
    [switch]$SkipBot,
    [switch]$NoPrompt
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "common.ps1")

$RepoRoot = Get-VigiaslpRepoRoot
$BotDir   = Join-Path $RepoRoot "modulos\e06-bot-reporte"
$DefaultAdminPass = "VigiaSLP_Admin_2026!"
$DefaultModPass   = "VigiaSLP_Mod_2026!"

# Desbloquear scripts descargados como ZIP desde internet (Zone.Identifier) en futuras ejecuciones
Get-ChildItem -Path $RepoRoot -Include "*.bat","*.ps1" -Recurse -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -notmatch "\\(\.venv|node_modules|vendor)\\" } |
    Unblock-File -ErrorAction SilentlyContinue

Write-Banner "VigíaSLP - Instalador Automático del Sistema Integrado" "Módulos E01 · E02 · E04 · E05 · E06 + E07 · E08 · E09"

# ------------------------------------------------------------------
# [1/7] Verificar requisitos (XAMPP y Python)
# ------------------------------------------------------------------
Write-Step 1 7 "Verificando requisitos previos (XAMPP y Python)..."

$xampp = Find-XamppDir -Preferred $XamppDir
if (-not $xampp -and -not $NoPrompt) {
    Write-Warn "No se encontró XAMPP en C:\xampp ni D:\xampp."
    $manualXampp = Read-Host "  Si lo instalaste en otra ruta, escríbela aquí (o presiona Enter para ver dónde descargarlo)"
    if ($manualXampp) {
        $xampp = Find-XamppDir -Preferred $manualXampp.Trim('"')
    }
}
if (-not $xampp) {
    Write-Err "XAMPP (PHP 8.1+, Apache y MySQL) es obligatorio para ejecutar VigíaSLP."
    Write-Host "  Descárgalo gratis en: https://www.apachefriends.org/es/index.html" -ForegroundColor White
    Write-Host "  Instálalo en C:\xampp y vuelve a hacer doble clic en instalar.bat." -ForegroundColor Gray
    exit 1
}
Write-Ok "XAMPP encontrado en: $xampp"

$phpExe   = Join-Path $xampp "php\php.exe"
$mysqlExe = Join-Path $xampp "mysql\bin\mysql.exe"
$webDest  = Join-Path $xampp "htdocs\vigiaslp"

$pythonExe = $null
if (-not $SkipBot) {
    $pythonExe = Find-SystemPython
    if (-not $pythonExe -and -not $NoPrompt) {
        $winget = Get-Command "winget.exe" -ErrorAction SilentlyContinue
        Write-Warn "No se encontró Python 3.10+ en el sistema."
        if ($winget) {
            $respPy = Read-Host "  ¿Deseas instalar Python 3.12 automáticamente con winget ahora? [S/n]"
            if (-not $respPy -or $respPy -match "^[sSyY]") {
                Write-Host "  Instalando Python 3.12 (puede tardar 1-2 minutos)..." -ForegroundColor Gray
                & $winget.Source install --id Python.Python.3.12 --silent --accept-package-agreements --accept-source-agreements
                $pythonExe = Find-SystemPython
            }
        }
    }
    if ($pythonExe) {
        $pyVer = (& $pythonExe -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')" 2>$null)
        Write-Ok "Python $pyVer encontrado en: $pythonExe"
    } else {
        Write-Warn "Python 3.10+ no disponible. Se instalará el Portal Web completo y se omitirá el Bot de Telegram por ahora."
        Write-Host "  (Instala Python desde https://www.python.org/downloads/ marcando 'Add Python to PATH' y re-ejecuta instalar.bat)." -ForegroundColor Gray
        $SkipBot = $true
    }
}

# ------------------------------------------------------------------
# [2/7] Encender Apache y MySQL automáticamente
# ------------------------------------------------------------------
Write-Step 2 7 "Verificando e iniciando servicios de XAMPP (Apache y MySQL)..."
Start-XamppServices -XamppDir $xampp

# Validar acceso a MySQL (contraseña vacía por defecto en XAMPP)
function Invoke-MySqlQuery {
    param([string]$Query, [string]$Pass)
    $mysqlArgs = @("--host=127.0.0.1", "--port=3306", "--user=$MySqlUser", "--default-character-set=utf8mb4", "-N", "-B")
    if ($Pass) { $mysqlArgs += "--password=$Pass" }
    $mysqlArgs += @("-e", $Query)
    $prevEAP = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $out = & $mysqlExe @mysqlArgs 2>&1
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prevEAP
    }
    return @{ Code = $code; Output = ($out -join "`n") }
}

$cfgPath = Join-Path $webDest "config.local.php"
if (-not $MySqlPass -and (Test-Path $cfgPath)) {
    $MySqlPass = Read-ConfigLocalDbPass -ConfigPath $cfgPath
}

$probe = Invoke-MySqlQuery -Query "SELECT 1;" -Pass $MySqlPass
if ($probe.Code -ne 0) {
    if ($NoPrompt) {
        throw "No se pudo conectar a MySQL como '$MySqlUser'. Pasa -MySqlPass con tu contraseña."
    }
    Write-Warn "MySQL solicitó contraseña para el usuario '$MySqlUser'."
    $sec = Read-Host "  Ingresa la contraseña de MySQL para '$MySqlUser'" -AsSecureString
    $bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
    try { $MySqlPass = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr) } finally { [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
    $probe = Invoke-MySqlQuery -Query "SELECT 1;" -Pass $MySqlPass
    if ($probe.Code -ne 0) {
        throw "Credenciales de MySQL incorrectas: $($probe.Output)"
    }
}
Write-Ok "Conexión a MySQL verificada correctamente."

# ------------------------------------------------------------------
# [3/7] Desplegar Portal Web + API PHP en XAMPP y generar config.local.php
# ------------------------------------------------------------------
Write-Step 3 7 "Desplegando Portal Web y API en $webDest..."

if (-not (Test-Path $webDest)) {
    New-Item -ItemType Directory -Path $webDest -Force | Out-Null
}
Copy-Item -Path (Join-Path $RepoRoot "php\*") -Destination $webDest -Recurse -Force
foreach ($htRel in @(".htaccess", "storage\.htaccess", "api\v1\.htaccess")) {
    $srcHt = Join-Path $RepoRoot ("php\" + $htRel)
    $dstHt = Join-Path $webDest $htRel
    if (Test-Path $srcHt) {
        $dstDir = Split-Path -Parent $dstHt
        if ($dstDir -and -not (Test-Path $dstDir)) { New-Item -ItemType Directory -Path $dstDir -Force | Out-Null }
        Copy-Item -Path $srcHt -Destination $dstHt -Force
    }
}
Write-Ok "Archivos de php/ y reglas de protección (.htaccess) copiados a $webDest (config.local.php intacto)."

if (-not (Test-Path $cfgPath)) {
    $jwtSecret = New-RandomHex -Bytes 32
    $passEsc   = $MySqlPass.Replace("'", "\'")
    $cfgContent = @"
<?php

return [
    'db_host'                 => '127.0.0.1',
    'db_name'                 => 'vigiaslp',
    'db_user'                 => '$MySqlUser',
    'db_pass'                 => '$passEsc',
    'cors_origin'             => '*',
    'jwt_secret'              => '$jwtSecret',
    'jwt_minutos'             => 30,
    'auth_local_bypass'       => false,
    'limite_reportes_max'     => 10,
    'limite_reportes_minutos' => 10,
    'resend_api_key'          => '',
    'resend_from'             => 'VigíaSLP <onboarding@resend.dev>',
    'portal_url'              => 'http://localhost/vigiaslp',
];
"@
    Write-Utf8NoBom -Path $cfgPath -Content $cfgContent
    Write-Ok "Archivo config.local.php creado en UTF-8 sin BOM con jwt_secret aleatorio."
} else {
    Write-Ok "config.local.php ya existe; se conserva tu configuración actual."
}

# Configurar API Key de Resend (notificaciones por correo en reportes identificados, RF-02.4)
$resendActual  = Read-ConfigLocalValue -ConfigPath $cfgPath -KeyName "resend_api_key"
$fromActual    = Read-ConfigLocalValue -ConfigPath $cfgPath -KeyName "resend_from"
if (-not $fromActual) { $fromActual = "VigíaSLP <onboarding@resend.dev>" }
$resendConfigurado = Test-IsRealResendKey $resendActual

$resendObjetivo = if ($ResendApiKey) { $ResendApiKey.Trim() } else { $resendActual }
$fromObjetivo   = if ($ResendFrom) { $ResendFrom.Trim() } else { $fromActual }

if (-not (Test-IsRealResendKey $resendObjetivo) -and -not $NoPrompt) {
    Write-Host ""
    Write-Host "  [Opcional] Notificaciones automáticas por correo (Resend API - RF-02.4):" -ForegroundColor Gray
    Write-Host "  Permite enviar confirmación y avisos por fase en reportes Identificados." -ForegroundColor DarkGray
    Write-Host "  (Si aún no tienes API Key, presiona Enter para omitirlo; el resto funciona completo)." -ForegroundColor DarkGray
    $inputResend = Read-Host "  Pega tu API Key de Resend (re_...) (o Enter para omitir)"
    if ($inputResend) {
        $resendObjetivo = $inputResend.Trim()
        if (Test-IsRealResendKey $resendObjetivo) {
            $inputFrom = Read-Host "  Remitente 'from' verificado en Resend (Enter = VigíaSLP <onboarding@resend.dev>)"
            if ($inputFrom -and $inputFrom.Trim()) {
                $fromObjetivo = $inputFrom.Trim()
            }
        }
    }
}

if (Test-IsRealResendKey $resendObjetivo) {
    $necesitaGuardar = ($resendObjetivo -ne $resendActual) -or ($fromObjetivo -ne $fromActual) -or (-not (Read-ConfigLocalValue -ConfigPath $cfgPath -KeyName "portal_url"))
    if ($necesitaGuardar) {
        Set-ConfigLocalResend -PhpExe $phpExe -ConfigPath $cfgPath -ApiKey $resendObjetivo -FromAddress $fromObjetivo
        Write-Ok "Notificaciones por correo (Resend) configuradas en config.local.php ($fromObjetivo)."
    } else {
        Write-Ok "Notificaciones por correo (Resend) ya configuradas ($fromObjetivo)."
    }
    $resendConfigurado = $true
    $fromActual = $fromObjetivo
} elseif ($ResendApiKey) {
    Write-Warn "La API Key de Resend proporcionada no tiene el formato esperado (re_...); se omitió."
} else {
    Write-Warn "Correos automáticos (Resend) omitidos por ahora. Puedes activarlos luego con instalar.bat."
}

# ------------------------------------------------------------------
# [4/7] Inicializar Base de Datos vigiaslp (11 scripts SQL automáticos)
# ------------------------------------------------------------------
Write-Step 4 7 "Configurando base de datos MySQL 'vigiaslp'..."

$dbCheck = Invoke-MySqlQuery -Query "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='vigiaslp' AND table_name IN ('reporte','tipo_delito','usuario','colonia','incidencia_sesnsp');" -Pass $MySqlPass
$tablasPresentes = 0
if ($dbCheck.Code -eq 0 -and ($dbCheck.Output.Trim() -match "^\d+$")) {
    $tablasPresentes = [int]$dbCheck.Output.Trim()
}

$ejecutarSql = $true
if ($tablasPresentes -ge 5 -and -not $ResetDB) {
    if ($NoPrompt) {
        $ejecutarSql = $false
        Write-Ok "Base de datos 'vigiaslp' ya instalada (se conservan datos actuales)."
    } else {
        Write-Ok "La base de datos 'vigiaslp' ya existe y contiene sus tablas principales."
        $respDb = Read-Host "  ¿Deseas conservar los datos actuales [M] o reinstalar la BD desde cero [r]? (Enter = Mantener)"
        if ($respDb -match "^[rR]") {
            $ejecutarSql = $true
        } else {
            $ejecutarSql = $false
            Write-Ok "Se conservarán los datos existentes en 'vigiaslp'."
        }
    }
}

if ($ejecutarSql) {
    Write-Host "  Preparando base de datos limpia 'vigiaslp'..." -ForegroundColor Gray
    $prepSql = @(
        "CREATE DATABASE IF NOT EXISTS vigiaslp CHARACTER SET utf8mb4;",
        "USE vigiaslp;",
        "SET FOREIGN_KEY_CHECKS=0;",
        "DROP TABLE IF EXISTS incidencia_sesnsp;",
        "DROP TABLE IF EXISTS equivalencia_sesnsp;",
        "DROP TABLE IF EXISTS bitacora_carga;",
        "DROP TABLE IF EXISTS limite_municipal;",
        "DROP TABLE IF EXISTS reporte_evidencia;",
        "DROP TABLE IF EXISTS auditoria_moderacion;",
        "DROP TABLE IF EXISTS reporte;",
        "DROP TABLE IF EXISTS colonia;",
        "DROP TABLE IF EXISTS ageb;",
        "DROP TABLE IF EXISTS fuente_datos;",
        "DROP TABLE IF EXISTS limite_tasa;",
        "DROP TABLE IF EXISTS usuario;",
        "DROP TABLE IF EXISTS tipo_delito;",
        "SET FOREIGN_KEY_CHECKS=1;"
    ) -join " "
    $prep = Invoke-MySqlQuery -Query $prepSql -Pass $MySqlPass
    if ($prep.Code -ne 0) { throw "Error preparando base de datos: $($prep.Output)" }

    $sqlScripts = @(
        @{ File = "schema.sql";            Label = "Estructura base E01" },
        @{ File = "seed.sql";              Label = "Catálogo de 12 delitos y 500 reportes base" },
        @{ File = "e09_seguridad.sql";     Label = "Seguridad JWT y límite de tasa E09" },
        @{ File = "e08_moderacion.sql";    Label = "Estados y auditoría de moderación E08" },
        @{ File = "e08_demo.sql";          Label = "Validación inicial de reportes base E08" },
        @{ File = "e05_fuentes.sql";       Label = "Tablas oficiales y geometrías E05" },
        @{ File = "e05_carga.sql";         Label = "Cartografía real SLP (310 AGEB, 647 colonias)" },
        @{ File = "e05_limpieza.sql";      Label = "Limpieza de geometrías de prueba" },
        @{ File = "e05_incidencia.sql";    Label = "Serie histórica SESNSP 2015-2025 (12,936 filas)" },
        @{ File = "e05_equivalencias.sql"; Label = "Equivalencias oficiales SESNSP" },
        @{ File = "e05_bitacora.sql";      Label = "Bitácora de cargas E05" },
        @{ File = "e02_correo_evidencias.sql"; Label = "Soporte de correo (RF-02.4) y evidencias fotográficas (RF-02.5)" }
    )

    $dbDir = Join-Path $webDest "database"
    $tmpErr = Join-Path $env:TEMP "vigiaslp_sql_err.log"
    $idx = 0
    foreach ($item in $sqlScripts) {
        $idx++
        $rutaSql = Join-Path $dbDir $item.File
        Write-Host ("  ({0,2}/{1}) Aplicando {2} - {3}..." -f $idx, $sqlScripts.Count, $item.File, $item.Label) -ForegroundColor Gray
        $mysqlArgs = @("--host=127.0.0.1", "--port=3306", "--user=$MySqlUser", "--default-character-set=utf8mb4", "--database=vigiaslp")
        if ($MySqlPass) { $mysqlArgs += "--password=$MySqlPass" }
        $proc = Start-Process -FilePath $mysqlExe -ArgumentList $mysqlArgs -RedirectStandardInput $rutaSql -RedirectStandardError $tmpErr -NoNewWindow -Wait -PassThru
        if ($proc.ExitCode -ne 0) {
            $errMsg = if (Test-Path $tmpErr) { Get-Content -Path $tmpErr -Raw -ErrorAction SilentlyContinue } else { "Código $($proc.ExitCode)" }
            throw "Falló el script SQL $($item.File): $errMsg"
        }
    }
    Remove-Item -Path $tmpErr -Force -ErrorAction SilentlyContinue
    Write-Ok "Los $($sqlScripts.Count) scripts SQL de VigíaSLP se aplicaron sin errores."
} else {
    # Asegurar migración idempotente de columnas de correo y tabla de evidencias en bases existentes
    $rutaMig = Join-Path $webDest "database\e02_correo_evidencias.sql"
    if (Test-Path $rutaMig) {
        $tmpErrMig = Join-Path $env:TEMP "vigiaslp_sql_mig_err.log"
        $mysqlArgsMig = @("--host=127.0.0.1", "--port=3306", "--user=$MySqlUser", "--default-character-set=utf8mb4", "--database=vigiaslp")
        if ($MySqlPass) { $mysqlArgsMig += "--password=$MySqlPass" }
        $procMig = Start-Process -FilePath $mysqlExe -ArgumentList $mysqlArgsMig -RedirectStandardInput $rutaMig -RedirectStandardError $tmpErrMig -NoNewWindow -Wait -PassThru
        Remove-Item -Path $tmpErrMig -Force -ErrorAction SilentlyContinue
        if ($procMig.ExitCode -eq 0) {
            Write-Ok "Esquema de correo y evidencias fotográficas (E02/E08) verificado."
        }
    }
}

# ------------------------------------------------------------------
# [5/7] Crear cuentas locales de Moderación y Administración (E08 / E09)
# ------------------------------------------------------------------
Write-Step 5 7 "Verificando cuentas locales de acceso (admin y moderador1)..."

function Ensure-VigiaslpUser {
    param([string]$User, [string]$Rol, [string]$Password)
    $exists = Invoke-MySqlQuery -Query "SELECT COUNT(*) FROM vigiaslp.usuario WHERE nombre_usuario = '$User';" -Pass $MySqlPass
    if ($exists.Code -eq 0 -and $exists.Output.Trim() -eq "1") {
        Write-Ok "Cuenta '$User' ($Rol) ya existe."
        return
    }
    $crearScript = Join-Path $webDest "database\crear_usuario.php"
    $tmpPass = Join-Path $env:TEMP ("vigiaslp_u_" + [guid]::NewGuid().ToString("N") + ".tmp")
    $tmpErr  = Join-Path $env:TEMP ("vigiaslp_e_" + [guid]::NewGuid().ToString("N") + ".tmp")
    try {
        Write-Utf8NoBom -Path $tmpPass -Content ($Password + "`n")
        $proc = Start-Process -FilePath $phpExe -ArgumentList "`"$crearScript`"", $User, $Rol -RedirectStandardInput $tmpPass -RedirectStandardError $tmpErr -NoNewWindow -Wait -PassThru
        if ($proc.ExitCode -ne 0) {
            $errMsg = if (Test-Path $tmpErr) { Get-Content -Path $tmpErr -Raw -ErrorAction SilentlyContinue } else { "Código $($proc.ExitCode)" }
            throw "No se pudo crear la cuenta '$User': $errMsg"
        }
    } finally {
        Remove-Item -Path $tmpPass, $tmpErr -Force -ErrorAction SilentlyContinue
    }
    Write-Ok "Cuenta '$User' ($Rol) creada."
}

Ensure-VigiaslpUser -User "admin"      -Rol "administrador" -Password $DefaultAdminPass
Ensure-VigiaslpUser -User "moderador1" -Rol "moderador"     -Password $DefaultModPass

# ------------------------------------------------------------------
# [6/7] Configurar Bot Unificado de Telegram (E06 + E07)
# ------------------------------------------------------------------
$botConfigurado = $false
$botUsername    = $null

if (-not $SkipBot) {
    Write-Step 6 7 "Configurando entorno Python y Bot Unificado de Telegram (E06 + E07)..."
    $venvDir = Join-Path $BotDir ".venv"
    $venvPy  = Join-Path $venvDir "Scripts\python.exe"

    if (-not (Test-Path $venvPy)) {
        Write-Host "  Creando entorno virtual Python (.venv)..." -ForegroundColor Gray
        & $pythonExe -m venv $venvDir
        if ($LASTEXITCODE -ne 0) { throw "No se pudo crear el entorno virtual Python en $venvDir" }
    } else {
        Write-Ok "Entorno virtual Python ya existe."
    }

    # Instalar dependencias si falta telegram o dotenv
    $prevEAP = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    & $venvPy -c "import telegram, dotenv" 2>$null | Out-Null
    $depsExit = $LASTEXITCODE
    $ErrorActionPreference = $prevEAP
    if ($depsExit -ne 0) {
        Write-Host "  Instalando dependencias de Python (python-telegram-bot, python-dotenv, pytest)..." -ForegroundColor Gray
        & $venvPy -m pip install --upgrade pip --quiet
        & $venvPy -m pip install -r (Join-Path $BotDir "requirements.txt") --quiet
        if ($LASTEXITCODE -ne 0) { throw "Falló la instalación de dependencias Python. Verifica tu conexión a internet." }
        Write-Ok "Dependencias de Python instaladas."
    } else {
        Write-Ok "Dependencias de Python verificadas."
    }

    # Archivo .env del bot
    $envPath  = Join-Path $BotDir ".env"
    $envDatos = Read-DotEnv -Path $envPath
    $tokenActual = if ($TelegramToken) { $TelegramToken } elseif ($envDatos.ContainsKey("TELEGRAM_BOT_TOKEN")) { $envDatos["TELEGRAM_BOT_TOKEN"] } else { "" }
    $saltActual  = if ($envDatos.ContainsKey("HASH_SALT") -and $envDatos["HASH_SALT"].Length -ge 32 -and $envDatos["HASH_SALT"] -notmatch "cambiar_por") { $envDatos["HASH_SALT"] } else { New-RandomHex -Bytes 32 }

    if (-not (Test-IsRealTelegramToken $tokenActual)) {
        if (-not $NoPrompt) {
            Write-Host ""
            Write-Host "  Para activar el Bot de Telegram necesitas un token de @BotFather." -ForegroundColor Gray
            Write-Host "  (Si aún no lo tienes, presiona Enter para omitirlo; el Portal Web funcionará completo)." -ForegroundColor DarkGray
            $inputTok = Read-Host "  Pega tu TELEGRAM_BOT_TOKEN (o Enter para omitir)"
            if ($inputTok) { $tokenActual = $inputTok.Trim() }
        }
    }

    if (Test-IsRealTelegramToken $tokenActual) {
        $envContent = @"
TELEGRAM_BOT_TOKEN=$tokenActual
HASH_SALT=$saltActual
DB_PATH=vigiaslp_e06.db
E01_API_URL=http://localhost/vigiaslp/api/v1
E01_TIMEOUT_SEGUNDOS=5.0
"@
        Write-Utf8NoBom -Path $envPath -Content $envContent
        $botConfigurado = $true
        $botUsername = Get-TelegramBotUsername -Token $tokenActual
        if ($botUsername) {
            Write-Ok "Bot de Telegram validado en línea: @$botUsername"
            # Si usa un bot propio diferente al predeterminado, actualizar la copia desplegada en XAMPP (sin tocar el repo Git)
            if ($botUsername -ne "Vigia_Reporter_bot") {
                foreach ($rel in @("index.html", "portal\chatbot.js")) {
                    $destFile = Join-Path $webDest $rel
                    if (Test-Path $destFile) {
                        $txt = Get-Content -Path $destFile -Raw -Encoding UTF8
                        $txt = $txt.Replace("Vigia_Reporter_bot", $botUsername)
                        Write-Utf8NoBom -Path $destFile -Content $txt
                    }
                }
                Write-Ok "Enlaces del Portal Web en XAMPP ajustados automáticamente a @$botUsername."
            }
        } else {
            Write-Ok "Archivo .env guardado (no se pudo consultar Telegram en este momento; se probará al iniciar)."
        }
    } else {
        Write-Warn "Bot de Telegram omitido por ahora. Puedes volver a ejecutar instalar.bat cuando tengas tu token."
    }
} else {
    Write-Step 6 7 "Configuración del Bot de Telegram omitida (-SkipBot o sin Python)."
}

# ------------------------------------------------------------------
# [7/7] Autodiagnóstico final en vivo
# ------------------------------------------------------------------
Write-Step 7 7 "Ejecutando verificación automática del sistema..."

$healthOk = $false
try {
    $health = Invoke-LocalJsonGet -Url "http://localhost/vigiaslp/api/v1/health"
    if ($health.estado -eq "ok") {
        $healthOk = $true
        Write-Ok "API Central operativa: http://localhost/vigiaslp/api/v1/health -> estado=ok"
    }
} catch {
    Write-Err "La API no respondió en http://localhost/vigiaslp/api/v1/health ($($_.Exception.Message))"
    Write-Warn "Verifica que Apache esté corriendo en el puerto 80 y tenga mod_rewrite habilitado."
}

$counts = Invoke-MySqlQuery -Query "SELECT (SELECT COUNT(*) FROM vigiaslp.colonia), (SELECT COUNT(*) FROM vigiaslp.ageb), (SELECT COUNT(*) FROM vigiaslp.incidencia_sesnsp), (SELECT COUNT(*) FROM vigiaslp.reporte);" -Pass $MySqlPass
if ($counts.Code -eq 0) {
    $parts = $counts.Output.Trim() -split "`t"
    if ($parts.Count -eq 4) {
        Write-Ok "Base de datos lista: $($parts[0]) colonias · $($parts[1]) AGEB · $($parts[2]) registros SESNSP · $($parts[3]) reportes."
    }
}

Write-Host ""
Write-Host "==================================================================" -ForegroundColor Green
Write-Host "  INSTALACIÓN COMPLETADA - VIGÍASLP LISTO PARA USAR" -ForegroundColor Green
Write-Host "==================================================================" -ForegroundColor Green
Write-Host "  Portal Web Ciudadano : http://localhost/vigiaslp/" -ForegroundColor White
Write-Host "  Tablero Analítico E04: http://localhost/vigiaslp/#tablero" -ForegroundColor White
Write-Host "  Consola Moderación   : http://localhost/vigiaslp/#moderacion" -ForegroundColor White
Write-Host "  Usuario moderador    : moderador1   /  $DefaultModPass" -ForegroundColor Gray
Write-Host "  Usuario admin        : admin        /  $DefaultAdminPass" -ForegroundColor Gray
if ($botConfigurado) {
    $labelBot = if ($botUsername) { "@$botUsername" } else { "Configurado (.env listo)" }
    Write-Host "  Bot Telegram E06+E07 : $labelBot" -ForegroundColor White
} else {
    Write-Host "  Bot Telegram E06+E07 : Pendiente (ejecuta instalar.bat cuando tengas token)" -ForegroundColor Yellow
}
if ($resendConfigurado) {
    Write-Host "  Correos Resend E02   : Activo ($fromActual)" -ForegroundColor White
} else {
    Write-Host "  Correos Resend E02   : Pendiente (ejecuta instalar.bat cuando tengas API Key)" -ForegroundColor Yellow
}
Write-Host ""
Write-Host "  A partir de ahora solo necesitas hacer doble clic en:" -ForegroundColor Cyan
Write-Host "    - iniciar.bat  -> Encender todo y abrir el navegador" -ForegroundColor White
Write-Host "    - detener.bat  -> Apagar el bot y los servicios de XAMPP" -ForegroundColor White
Write-Host "==================================================================" -ForegroundColor Green
Write-Host ""

if (-not $NoPrompt -and $healthOk) {
    $arrancar = Read-Host "¿Deseas abrir VigíaSLP en tu navegador y encender el bot ahora? [S/n]"
    if (-not $arrancar -or $arrancar -match "^[sSyY]") {
        & (Join-Path $PSScriptRoot "iniciar.ps1") -XamppDir $xampp
    }
}
