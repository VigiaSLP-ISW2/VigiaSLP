# VigíaSLP - Utilidades compartidas de instalación y operación (Windows PowerShell 5.1+)

Set-StrictMode -Version Latest
# Evitar que PowerShell 5.1 bajo chcp 65001 inyecte BOM UTF-8 al hacer pipe hacia ejecutables nativos (php/mysql/python)
$script:Utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$OutputEncoding = $script:Utf8NoBom
try { [Console]::OutputEncoding = $script:Utf8NoBom } catch {}

function Get-VigiaslpRepoRoot {
    return (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
}

function Write-Banner {
    param([string]$Titulo, [string]$Subtitulo = "")
    Write-Host ""
    Write-Host "==================================================================" -ForegroundColor DarkGray
    Write-Host "  $Titulo" -ForegroundColor White
    if ($Subtitulo) {
        Write-Host "  $Subtitulo" -ForegroundColor Gray
    }
    Write-Host "==================================================================" -ForegroundColor DarkGray
    Write-Host ""
}

function Write-Step {
    param([int]$Actual, [int]$Total, [string]$Texto)
    Write-Host "[$Actual/$Total] $Texto" -ForegroundColor Cyan
}

function Write-Ok {
    param([string]$Texto)
    Write-Host "  [OK] $Texto" -ForegroundColor Green
}

function Write-Warn {
    param([string]$Texto)
    Write-Host "  [AVISO] $Texto" -ForegroundColor Yellow
}

function Write-Err {
    param([string]$Texto)
    Write-Host "  [ERROR] $Texto" -ForegroundColor Red
}

function Write-Utf8NoBom {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$Content
    )
    $dir = Split-Path -Parent $Path
    if ($dir -and -not (Test-Path $dir)) {
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
    }
    $enc = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($Path, $Content, $enc)
}

function New-RandomHex {
    param([int]$Bytes = 32)
    $buf = New-Object byte[] $Bytes
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $rng.GetBytes($buf)
    } finally {
        $rng.Dispose()
    }
    return (($buf | ForEach-Object { $_.ToString("x2") }) -join "")
}

function Find-XamppDir {
    param([string]$Preferred = "")
    $candidates = New-Object System.Collections.Generic.List[string]
    if ($Preferred) { $candidates.Add($Preferred) }
    if ($env:XAMPP_HOME) { $candidates.Add($env:XAMPP_HOME) }
    $candidates.Add("C:\xampp")
    $candidates.Add("D:\xampp")
    $candidates.Add("E:\xampp")

    foreach ($p in $candidates) {
        if ($p -and (Test-Path (Join-Path $p "php\php.exe")) -and (Test-Path (Join-Path $p "mysql\bin\mysql.exe"))) {
            return (Resolve-Path $p).Path
        }
    }
    return $null
}

function Test-ValidPython {
    param([string]$ExePath, [string[]]$PrefixArgs = @())
    if (-not $ExePath) { return $false }
    if ($ExePath -match "WindowsApps\\python") { return $false }
    try {
        $allArgs = @()
        if ($PrefixArgs.Count -gt 0) { $allArgs += $PrefixArgs }
        $allArgs += @("-c", "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}'); sys.exit(0 if sys.version_info >= (3,10) else 1)")
        $ver = & $ExePath @allArgs 2>$null
        if ($LASTEXITCODE -eq 0 -and $ver) {
            return $true
        }
    } catch {
        return $false
    }
    return $false
}

function Find-SystemPython {
    # 1. py launcher (Windows)
    $pyCmd = Get-Command "py.exe" -ErrorAction SilentlyContinue
    if ($pyCmd -and (Test-ValidPython -ExePath $pyCmd.Source -PrefixArgs @("-3"))) {
        $realExe = (& $pyCmd.Source -3 -c "import sys; print(sys.executable)" 2>$null | Select-Object -First 1)
        if ($realExe -and (Test-Path $realExe)) { return $realExe.Trim() }
    }

    # 2. python / python3 en PATH (ignorando el stub de Microsoft Store)
    foreach ($name in @("python.exe", "python3.exe")) {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd -and $cmd.Source -notmatch "WindowsApps" -and (Test-ValidPython -ExePath $cmd.Source)) {
            return $cmd.Source
        }
    }

    # 3. Rutas estándar de instalación de Python en Windows (incluye Python Install Manager 3.14+)
    $searchRoots = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Python"),
        (Join-Path $env:LOCALAPPDATA "Python"),
        "C:\Program Files",
        "C:\Program Files (x86)",
        "C:\"
    )
    $found = @()
    foreach ($root in $searchRoots) {
        if (Test-Path $root) {
            $dirs = Get-ChildItem -Path $root -Directory -Filter "python*" -ErrorAction SilentlyContinue
            foreach ($d in $dirs) {
                $exe = Join-Path $d.FullName "python.exe"
                if (Test-Path $exe) { $found += $exe }
            }
        }
    }
    # Probar de la versión más reciente hacia atrás
    foreach ($exe in ($found | Sort-Object -Descending | Select-Object -Unique)) {
        if (Test-ValidPython -ExePath $exe) {
            return $exe
        }
    }

    # 4. Respaldo: si ya existe un .venv dentro del repo, leer su base_executable o usarlo directamente
    $repoRoot = Get-VigiaslpRepoRoot
    $venvPy = Join-Path $repoRoot "modulos\e06-bot-reporte\.venv\Scripts\python.exe"
    if (Test-Path $venvPy) {
        try {
            $basePy = (& $venvPy -c "import sys; print(sys._base_executable)" 2>$null | Select-Object -First 1)
            if ($basePy -and (Test-Path $basePy.Trim()) -and (Test-ValidPython -ExePath $basePy.Trim())) {
                return $basePy.Trim()
            }
        } catch {}
        if (Test-ValidPython -ExePath $venvPy) {
            return $venvPy
        }
    }

    return $null
}

function Test-TcpPort {
    param([string]$HostName = "127.0.0.1", [int]$Port = 80, [int]$TimeoutMs = 800)
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $client.BeginConnect($HostName, $Port, $null, $null)
        $wait = $iar.AsyncWaitHandle.WaitOne($TimeoutMs, $false)
        if (-not $wait) { return $false }
        $client.EndConnect($iar)
        return $true
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

function Wait-TcpPort {
    param([string]$HostName = "127.0.0.1", [int]$Port = 80, [int]$MaxSeconds = 20)
    $deadline = (Get-Date).AddSeconds($MaxSeconds)
    while ((Get-Date) -lt $deadline) {
        if (Test-TcpPort -HostName $HostName -Port $Port) { return $true }
        Start-Sleep -Milliseconds 500
    }
    return $false
}

function Start-XamppServices {
    param([Parameter(Mandatory = $true)][string]$XamppDir)

    # MySQL / MariaDB (puerto 3306)
    if (Test-TcpPort -Port 3306) {
        Write-Ok "MySQL/MariaDB ya está encendido (puerto 3306)."
    } else {
        # Evitar doble instancia sobre ibdata1 si un mysqld previo aún está cerrando o iniciando
        if (Get-Process -Name "mysqld" -ErrorAction SilentlyContinue) {
            Write-Host "  Esperando a que finalice una instancia previa de MySQL/MariaDB..." -ForegroundColor Gray
            $esperaPrev = (Get-Date).AddSeconds(15)
            while ((Get-Date) -lt $esperaPrev) {
                if (Test-TcpPort -Port 3306 -TimeoutMs 400) { break }
                if (-not (Get-Process -Name "mysqld" -ErrorAction SilentlyContinue)) { break }
                Start-Sleep -Milliseconds 400
            }
        }
        if (Test-TcpPort -Port 3306) {
            Write-Ok "MySQL/MariaDB ya está encendido (puerto 3306)."
        } else {
            Write-Host "  Iniciando MySQL/MariaDB desde XAMPP..." -ForegroundColor Gray
            $mysqld = Join-Path $XamppDir "mysql\bin\mysqld.exe"
            $myIni  = Join-Path $XamppDir "mysql\bin\my.ini"
            if (-not (Test-Path $mysqld)) {
                throw "No se encontró mysqld.exe en $mysqld"
            }
            $argsList = @("--defaults-file=`"$myIni`"", "--standalone")
            $mProc = Start-Process -FilePath $mysqld -ArgumentList $argsList -WorkingDirectory $XamppDir -WindowStyle Hidden -PassThru
            $mysqlAdmin = Join-Path $XamppDir "mysql\bin\mysqladmin.exe"
            $deadline = (Get-Date).AddSeconds(25)
            $ready = $false
            while ((Get-Date) -lt $deadline) {
                if ($mProc.HasExited) { break }
                if (Test-TcpPort -Port 3306 -TimeoutMs 500) {
                    if (Test-Path $mysqlAdmin) {
                        $prevEAP = $ErrorActionPreference
                        $ErrorActionPreference = "Continue"
                        $pingOut = (& $mysqlAdmin --host=127.0.0.1 --port=3306 --user=root ping 2>&1) -join " "
                        $pingCode = $LASTEXITCODE
                        $ErrorActionPreference = $prevEAP
                        # 'alive' o 'Access denied' confirman que el handshake SQL ya está 100% listo
                        if ($pingCode -eq 0 -or $pingOut -match "alive|Access denied") {
                            Start-Sleep -Milliseconds 1200
                            $ready = $true
                            break
                        }
                    } else {
                        Start-Sleep -Milliseconds 1000
                        $ready = $true
                        break
                    }
                }
                Start-Sleep -Milliseconds 400
            }
            if (-not $ready) {
                $errLog = Join-Path $XamppDir "mysql\data\mysql_error.log"
                $tail = ""
                if (Test-Path $errLog) {
                    $tail = (Get-Content -Path $errLog -Tail 8 -ErrorAction SilentlyContinue) -join "`n"
                }
                throw "MySQL no pudo iniciar en el puerto 3306. Últimas líneas de mysql_error.log:`n$tail"
            }
            Write-Ok "MySQL/MariaDB iniciado correctamente."
        }
    }

    # Apache (puerto 80)
    if (Test-TcpPort -Port 80) {
        Write-Ok "Apache ya está encendido (puerto 80)."
    } else {
        Write-Host "  Iniciando Apache desde XAMPP..." -ForegroundColor Gray
        $httpd = Join-Path $XamppDir "apache\bin\httpd.exe"
        if (-not (Test-Path $httpd)) {
            throw "No se encontró httpd.exe en $httpd"
        }
        $aProc = Start-Process -FilePath $httpd -WorkingDirectory $XamppDir -WindowStyle Hidden -PassThru
        $deadline = (Get-Date).AddSeconds(20)
        $aReady = $false
        while ((Get-Date) -lt $deadline) {
            if (Test-TcpPort -Port 80) { $aReady = $true; break }
            if ($aProc.HasExited) { break }
            Start-Sleep -Milliseconds 400
        }
        if (-not $aReady) {
            throw "Apache no respondió en el puerto 80. Revisa en el Panel de Control de XAMPP si otra aplicación ocupa el puerto 80."
        }
        Write-Ok "Apache iniciado correctamente."
    }
}

function Invoke-LocalJsonGet {
    param([Parameter(Mandatory = $true)][string]$Url, [int]$TimeoutSec = 6)
    $prevHttp  = $env:HTTP_PROXY
    $prevHttps = $env:HTTPS_PROXY
    $prevNo    = $env:NO_PROXY
    try {
        $env:HTTP_PROXY  = ""
        $env:HTTPS_PROXY = ""
        $env:NO_PROXY    = "localhost,127.0.0.1"
        return Invoke-RestMethod -Uri $Url -Method Get -TimeoutSec $TimeoutSec -ErrorAction Stop
    } finally {
        $env:HTTP_PROXY  = $prevHttp
        $env:HTTPS_PROXY = $prevHttps
        $env:NO_PROXY    = $prevNo
    }
}

function Read-DotEnv {
    param([string]$Path)
    $map = @{}
    if (-not (Test-Path $Path)) { return $map }
    foreach ($raw in (Get-Content -Path $Path -Encoding UTF8)) {
        $line = $raw.Trim()
        if (-not $line -or $line.StartsWith("#")) { continue }
        $idx = $line.IndexOf("=")
        if ($idx -lt 1) { continue }
        $k = $line.Substring(0, $idx).Trim()
        $v = $line.Substring($idx + 1).Trim().Trim('"').Trim("'")
        $map[$k] = $v
    }
    return $map
}

function Test-IsRealTelegramToken {
    param([string]$Token)
    if (-not $Token) { return $false }
    if ($Token -match "REEMPLAZAR|TU_TOKEN|123456789:") { return $false }
    return ($Token -match "^\d{6,15}:[A-Za-z0-9_-]{20,}$")
}

function Get-TelegramBotUsername {
    param([string]$Token)
    if (-not (Test-IsRealTelegramToken $Token)) { return $null }
    try {
        $res = Invoke-RestMethod -Uri "https://api.telegram.org/bot$Token/getMe" -Method Get -TimeoutSec 5 -ErrorAction Stop
        if ($res.ok -and $res.result.username) {
            return $res.result.username
        }
    } catch {
        return $null
    }
    return $null
}

function Stop-VigiaslpBotProcesses {
    $stopped = 0
    try {
        $procs = Get-CimInstance Win32_Process -Filter "Name = 'python.exe' OR Name = 'pythonw.exe'" -ErrorAction SilentlyContinue
        foreach ($p in $procs) {
            $cmd = [string]$p.CommandLine
            if ($cmd -and ($cmd -match "e06-bot-reporte.*main\.py" -or $cmd -match "e07-bot-consulta-alertas.*bot\.py")) {
                Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
                $stopped++
            }
        }
    } catch {}
    return $stopped
}

function Read-ConfigLocalDbPass {
    param([string]$ConfigPath)
    if (-not (Test-Path $ConfigPath)) { return "" }
    $txt = Get-Content -Path $ConfigPath -Raw -Encoding UTF8
    if ($txt -match "'db_pass'\s*=>\s*'([^']*)'") {
        return $Matches[1]
    }
    return ""
}

function Test-IsRealResendKey {
    param([string]$ApiKey)
    if (-not $ApiKey) { return $false }
    if ($ApiKey -match "REEMPLAZAR|TU_API_KEY|EJEMPLO") { return $false }
    return ($ApiKey.Trim() -match "^re_[A-Za-z0-9_]{12,}$")
}

function Read-ConfigLocalValue {
    param([string]$ConfigPath, [string]$KeyName)
    if (-not (Test-Path $ConfigPath)) { return "" }
    $txt = Get-Content -Path $ConfigPath -Raw -Encoding UTF8
    $pat = "'" + [regex]::Escape($KeyName) + "'\s*=>\s*'([^']*)'"
    if ($txt -match $pat) {
        return $Matches[1]
    }
    return ""
}

function Set-ConfigLocalResend {
    param(
        [Parameter(Mandatory = $true)][string]$PhpExe,
        [Parameter(Mandatory = $true)][string]$ConfigPath,
        [Parameter(Mandatory = $true)][string]$ApiKey,
        [string]$FromAddress = "VigíaSLP <onboarding@resend.dev>",
        [string]$PortalUrl = "http://localhost/vigiaslp"
    )
    $tmpPhp = Join-Path $env:TEMP ("vigiaslp_cfg_" + [guid]::NewGuid().ToString("N") + ".php")
    $phpBody = @'
<?php
$path = getenv('VIGIA_CFG_PATH');
$cfg = require $path;
if (!is_array($cfg)) { exit(1); }
$cfg['resend_api_key'] = getenv('VIGIA_RESEND_KEY') ?: '';
$cfg['resend_from']    = getenv('VIGIA_RESEND_FROM') ?: 'VigíaSLP <onboarding@resend.dev>';
$cfg['portal_url']     = getenv('VIGIA_PORTAL_URL') ?: 'http://localhost/vigiaslp';
$out = "<?php\n\nreturn " . var_export($cfg, true) . ";\n";
if (file_put_contents($path, $out) === false) { exit(2); }
'@
    $prevCfg  = $env:VIGIA_CFG_PATH
    $prevKey  = $env:VIGIA_RESEND_KEY
    $prevFrom = $env:VIGIA_RESEND_FROM
    $prevUrl  = $env:VIGIA_PORTAL_URL
    try {
        Write-Utf8NoBom -Path $tmpPhp -Content $phpBody
        $env:VIGIA_CFG_PATH    = $ConfigPath
        $env:VIGIA_RESEND_KEY  = $ApiKey.Trim()
        $env:VIGIA_RESEND_FROM = if ($FromAddress.Trim()) { $FromAddress.Trim() } else { "VigíaSLP <onboarding@resend.dev>" }
        $env:VIGIA_PORTAL_URL  = if ($PortalUrl.Trim()) { $PortalUrl.Trim() } else { "http://localhost/vigiaslp" }
        & $PhpExe $tmpPhp
        if ($LASTEXITCODE -ne 0) {
            throw "PHP no pudo actualizar $ConfigPath (código $LASTEXITCODE)."
        }
    } finally {
        $env:VIGIA_CFG_PATH    = $prevCfg
        $env:VIGIA_RESEND_KEY  = $prevKey
        $env:VIGIA_RESEND_FROM = $prevFrom
        $env:VIGIA_PORTAL_URL  = $prevUrl
        Remove-Item -Path $tmpPhp -Force -ErrorAction SilentlyContinue
    }
}
