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
$apacheSvcs = Get-Service -ErrorAction SilentlyContinue | Where-Object { $_.Name -match "^Apache" -and $_.Status -eq "Running" }
foreach ($svc in $apacheSvcs) {
    try { Stop-Service -Name $svc.Name -Force -ErrorAction SilentlyContinue } catch {}
}
$apacheProcs = Get-Process -Name "httpd" -ErrorAction SilentlyContinue
if ($apacheProcs) {
    $apacheProcs | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 400
    Write-Ok "Apache detenido."
} elseif ($apacheSvcs) {
    Write-Ok "Servicio Apache detenido."
} else {
    Write-Ok "Apache ya estaba detenido."
}

function Wait-MysqldExit {
    param([int]$MaxSeconds = 15)
    $deadline = (Get-Date).AddSeconds($MaxSeconds)
    while ((Get-Date) -lt $deadline) {
        if (-not (Get-Process -Name "mysqld" -ErrorAction SilentlyContinue)) {
            return $true
        }
        Start-Sleep -Milliseconds 350
    }
    return (-not (Get-Process -Name "mysqld" -ErrorAction SilentlyContinue))
}

Write-Step 3 3 "Deteniendo MySQL/MariaDB de forma segura..."
$mysqlSvcs = Get-Service -ErrorAction SilentlyContinue | Where-Object { $_.Name -match "mysql|mariadb" -and $_.Status -eq "Running" }
foreach ($svc in $mysqlSvcs) {
    Write-Host "  Deteniendo servicio de Windows '$($svc.Name)'..." -ForegroundColor Gray
    try { Stop-Service -Name $svc.Name -ErrorAction SilentlyContinue } catch {}
}

$mysqlProcs = Get-Process -Name "mysqld" -ErrorAction SilentlyContinue
if ($mysqlProcs) {
    $gracefulOk = $false
    $ultimoDetalle = ""

    if ($xampp) {
        $mysqlAdmin = Join-Path $xampp "mysql\bin\mysqladmin.exe"
        $mysqlCli   = Join-Path $xampp "mysql\bin\mysql.exe"
        $cfgPath    = Join-Path $xampp "htdocs\vigiaslp\config.local.php"
        $dbUser     = Read-ConfigLocalValue -ConfigPath $cfgPath -KeyName "db_user"
        if (-not $dbUser) { $dbUser = "root" }
        $dbPass     = Read-ConfigLocalDbPass -ConfigPath $cfgPath

        # Intento 1: mysqladmin shutdown por TCP 127.0.0.1 (esperar siempre salida aunque MariaDB cierre socket)
        if (Test-Path $mysqlAdmin) {
            $admArgs = @("--protocol=tcp", "--host=127.0.0.1", "--port=3306", "--user=$dbUser")
            if ($dbPass) { $admArgs += "--password=$dbPass" }
            $admArgs += "shutdown"
            Write-Host "  Enviando señal de cierre limpio (mysqladmin shutdown)..." -ForegroundColor Gray
            $out1 = (& $mysqlAdmin @admArgs 2>&1) -join " "
            if ($out1) { $ultimoDetalle = $out1.Trim() }
            if (Wait-MysqldExit -MaxSeconds 15) {
                $gracefulOk = $true
            }
        }

        # Intento 2: sentencia SQL SHUTDOWN directa (útil si mysqladmin falló por protocolo/socket)
        if (-not $gracefulOk -and (Test-Path $mysqlCli)) {
            $cliArgs = @("--protocol=tcp", "--host=127.0.0.1", "--port=3306", "--user=$dbUser")
            if ($dbPass) { $cliArgs += "--password=$dbPass" }
            $cliArgs += @("-e", "SHUTDOWN;")
            Write-Host "  Reintentando cierre limpio mediante SQL SHUTDOWN..." -ForegroundColor Gray
            $out2 = (& $mysqlCli @cliArgs 2>&1) -join " "
            if ($out2) { $ultimoDetalle = $out2.Trim() }
            if (Wait-MysqldExit -MaxSeconds 15) {
                $gracefulOk = $true
            }
        }

        # Intento 3: mysqladmin contra localhost (IPv6 ::1 / pipe local en Windows)
        if (-not $gracefulOk -and (Test-Path $mysqlAdmin)) {
            $admLocal = @("--host=localhost", "--port=3306", "--user=$dbUser")
            if ($dbPass) { $admLocal += "--password=$dbPass" }
            $admLocal += "shutdown"
            $out3 = (& $mysqlAdmin @admLocal 2>&1) -join " "
            if ($out3) { $ultimoDetalle = $out3.Trim() }
            if (Wait-MysqldExit -MaxSeconds 10) {
                $gracefulOk = $true
            }
        }
    }

    # Intento 4: señal cortés del SO (taskkill sin /F) si el proceso quedó huérfano sin escuchar en 3306
    if (-not $gracefulOk) {
        $restantes = Get-Process -Name "mysqld" -ErrorAction SilentlyContinue
        foreach ($proc in $restantes) {
            & taskkill.exe /PID $proc.Id 2>$null | Out-Null
        }
        if (Wait-MysqldExit -MaxSeconds 10) {
            $gracefulOk = $true
        }
    }

    if ($gracefulOk) {
        Write-Ok "MySQL/MariaDB detenido limpiamente (InnoDB sincronizado)."
    } else {
        Write-Warn "MySQL/MariaDB no pudo apagarse limpiamente (se evita cierre forzado para proteger InnoDB)."
        if ($ultimoDetalle) {
            Write-Host "  Detalle: $ultimoDetalle" -ForegroundColor DarkGray
        }
        Write-Host "  Verifica en el Panel de Control de XAMPP si MySQL fue iniciado como administrador o con otra contraseña." -ForegroundColor Gray
    }
} else {
    Write-Ok "MySQL/MariaDB ya estaba detenido."
}

Write-Host ""
Write-Host "Proceso de apagado de VigíaSLP finalizado." -ForegroundColor Green
Write-Host ""
