<#
.SYNOPSIS
    Arranque diario en un clic de VigíaSLP (Apache + MySQL + Navegador + Bot Telegram E06+E07).
#>
param(
    [string]$XamppDir = "",
    [switch]$SyncWeb,
    [switch]$NoBrowser,
    [switch]$NoBot
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "common.ps1")

$RepoRoot = Get-VigiaslpRepoRoot
$BotDir   = Join-Path $RepoRoot "modulos\e06-bot-reporte"

Write-Banner "VigíaSLP - Inicio Rápido del Sistema" "Encendiendo Portal Web, API Central y Bot Unificado E06 + E07"

$xampp = Find-XamppDir -Preferred $XamppDir
if (-not $xampp) {
    Write-Err "No se encontró XAMPP. Ejecuta primero instalar.bat."
    exit 1
}

$webDest = Join-Path $xampp "htdocs\vigiaslp"
$cfgPath = Join-Path $webDest "config.local.php"
if (-not (Test-Path $cfgPath)) {
    Write-Warn "Parece que es la primera vez que ejecutas VigíaSLP en esta computadora."
    $resp = Read-Host "¿Deseas ejecutar el instalador automático ahora? [S/n]"
    if (-not $resp -or $resp -match "^[sSyY]") {
        & (Join-Path $PSScriptRoot "instalar.ps1") -XamppDir $xampp
        exit $LASTEXITCODE
    }
    exit 1
}

if ($SyncWeb) {
    Write-Host "Sincronizando cambios de php/ hacia $webDest..." -ForegroundColor Gray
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
    Write-Ok "Portal Web actualizado."
}

Write-Step 1 3 "Verificando Apache y MySQL..."
Start-XamppServices -XamppDir $xampp

Write-Step 2 3 "Comprobando salud de la API Central..."
$health = Invoke-LocalJsonGet -Url "http://localhost/vigiaslp/api/v1/health" -TimeoutSec 8
if ($health.estado -ne "ok") {
    throw "La API respondió con un estado inesperado."
}
Write-Ok "API Central operativa en http://localhost/vigiaslp/api/v1"

if (-not $NoBrowser) {
    Write-Host "  Abriendo http://localhost/vigiaslp/ en tu navegador..." -ForegroundColor Gray
    Start-Process "http://localhost/vigiaslp/"
}

Write-Step 3 3 "Iniciando Bot Unificado de Telegram (E06 + E07)..."
if ($NoBot) {
    Write-Ok "Arranque del bot omitido (-NoBot). El Portal Web está activo en http://localhost/vigiaslp/."
    exit 0
}

$venvPy  = Join-Path $BotDir ".venv\Scripts\python.exe"
$envPath = Join-Path $BotDir ".env"
$envMap  = Read-DotEnv -Path $envPath
$token   = if ($envMap.ContainsKey("TELEGRAM_BOT_TOKEN")) { $envMap["TELEGRAM_BOT_TOKEN"] } else { "" }

if (-not (Test-Path $venvPy) -or -not (Test-IsRealTelegramToken $token)) {
    Write-Warn "El Bot de Telegram aún no tiene token configurado (o falta .venv)."
    Write-Host "  El Portal Web YA está funcionando en: http://localhost/vigiaslp/" -ForegroundColor Green
    Write-Host "  Cuando tengas tu token de @BotFather, ejecuta instalar.bat para activarlo." -ForegroundColor Gray
    exit 0
}

$prevBots = Stop-VigiaslpBotProcesses
if ($prevBots -gt 0) {
    Write-Warn "Se cerró $prevBots instancia(s) previa(s) del bot para evitar conflictos de Telegram (409)."
    Start-Sleep -Seconds 1
}

Write-Ok "Sistema en línea. Mantén esta ventana abierta mientras uses el bot de Telegram."
Write-Host "  Presiona Ctrl + C para detener el bot (o ejecuta detener.bat para apagar todo)." -ForegroundColor DarkGray
Write-Host ""

& $venvPy (Join-Path $BotDir "main.py")
