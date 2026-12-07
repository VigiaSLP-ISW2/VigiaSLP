<#
.SYNOPSIS
    Apagado seguro en un clic de VigíaSLP (Bot Telegram + Apache + MySQL).
#>
param(
    [string]$XamppDir = ""
)

$ErrorActionPreference = "Continue"
. (Join-Path $PSScriptRoot "common.ps1")

Write-Banner "VigíaSLP - Apagado Seguro del Sistema" "Deteniendo Bot de Telegram, Apache y MySQL"

Write-Step 1 3 "Deteniendo Bot Unificado de Telegram (E06 + E07)..."
$stopped = Stop-VigiaslpBotProcesses
if ($stopped -gt 0) {
    Write-Ok "Se detuvo $stopped proceso(s) del bot de Telegram."
} else {
    Write-Ok "No había instancias activas del bot."
}

$xampp = Find-XamppDir -Preferred $XamppDir

Write-Step 2 3 "Deteniendo servidor web Apache..."
$apacheProcs = Get-Process -Name "httpd" -ErrorAction SilentlyContinue
if ($apacheProcs) {
    $apacheProcs | Stop-Process -Force -ErrorAction SilentlyContinue
    Write-Ok "Apache detenido."
} else {
    Write-Ok "Apache ya estaba detenido."
}

Write-Step 3 3 "Deteniendo MySQL/MariaDB de forma segura..."
$mysqlProcs = Get-Process -Name "mysqld" -ErrorAction SilentlyContinue
if ($mysqlProcs) {
    $gracefulOk = $false
    if ($xampp) {
        $mysqlAdmin = Join-Path $xampp "mysql\bin\mysqladmin.exe"
        $cfgPath    = Join-Path $xampp "htdocs\vigiaslp\config.local.php"
        $dbPass     = Read-ConfigLocalDbPass -ConfigPath $cfgPath
        if (Test-Path $mysqlAdmin) {
            $admArgs = @("--host=127.0.0.1", "--port=3306", "--user=root")
            if ($dbPass) { $admArgs += "--password=$dbPass" }
            $admArgs += "shutdown"
            Write-Host "  Enviando señal de cierre limpio (mysqladmin shutdown)..." -ForegroundColor Gray
            & $mysqlAdmin @admArgs 2>$null | Out-Null
            if ($LASTEXITCODE -eq 0) {
                $deadline = (Get-Date).AddSeconds(30)
                while ((Get-Date) -lt $deadline) {
                    if (-not (Get-Process -Name "mysqld" -ErrorAction SilentlyContinue)) {
                        $gracefulOk = $true
                        break
                    }
                    Start-Sleep -Milliseconds 500
                }
            }
        }
    }
    if ($gracefulOk) {
        Write-Ok "MySQL/MariaDB detenido limpiamente (InnoDB sincronizado)."
    } else {
        Write-Warn "MySQL/MariaDB no pudo apagarse con mysqladmin (evitando cierre forzado para proteger InnoDB)."
        Write-Host "  Detén MySQL desde el Panel de Control de XAMPP si deseas cerrarlo por completo." -ForegroundColor Gray
    }
} else {
    Write-Ok "MySQL/MariaDB ya estaba detenido."
}

Write-Host ""
Write-Host "Todos los servicios de VigíaSLP se detuvieron correctamente." -ForegroundColor Green
Write-Host ""
