<#
.SYNOPSIS
    Carga masivamente los ítems del backlog de la rama integration al GitHub Project "VigiaSLP - Backlog".
.DESCRIPTION
    Lee scripts\backlog\integration_backlog.csv, crea los Issues correspondientes en el repositorio
    (omitiendo títulos ya existentes en el proyecto para evitar duplicados), los vincula al GitHub
    Project v2 y asigna automáticamente los campos Status y Estimate.
.EXAMPLE
    # 1) Simulación previa sin modificar GitHub (cambia -ProjectNumber por el número en la URL de tu Project)
    powershell -ExecutionPolicy Bypass -File scripts\backlog\cargar_backlog_github.ps1 -ProjectNumber 1 -DryRun

    # 2) Carga real creando Issues en VigiaSLP-ISW2/VigiaSLP y asignándolos a JosuEmLL
    powershell -ExecutionPolicy Bypass -File scripts\backlog\cargar_backlog_github.ps1 -ProjectNumber 1 -Assignee JosuEmLL
#>
param(
    [Parameter(Mandatory = $true)]
    [int]$ProjectNumber,

    [string]$Owner = "VigiaSLP-ISW2",

    [string]$Repo = "VigiaSLP-ISW2/VigiaSLP",

    [string]$Assignee = "",

    [string]$CsvPath = "",

    [switch]$SoloDraft,

    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

if (-not $CsvPath) {
    $CsvPath = Join-Path $PSScriptRoot "integration_backlog.csv"
}
if (-not (Test-Path $CsvPath)) {
    throw "No se encontró el archivo CSV en: $CsvPath"
}

$gh = Get-Command "gh" -ErrorAction SilentlyContinue
if (-not $gh) {
    Write-Host ""
    Write-Host "[ERROR] No se encontró GitHub CLI (gh)." -ForegroundColor Red
    Write-Host "Instálalo en PowerShell con:" -ForegroundColor Yellow
    Write-Host "  winget install --id GitHub.cli -e" -ForegroundColor White
    Write-Host "Luego cierra y vuelve a abrir la terminal, y ejecuta:" -ForegroundColor Yellow
    Write-Host "  gh auth login" -ForegroundColor White
    Write-Host "  gh auth refresh -s project" -ForegroundColor White
    exit 1
}

$items = Import-Csv -Path $CsvPath -Encoding UTF8
if (-not $items -or $items.Count -eq 0) {
    throw "El archivo CSV no contiene filas."
}

Write-Host ""
Write-Host "==================================================================" -ForegroundColor DarkGray
Write-Host "  VigíaSLP - Carga de Backlog de integration a GitHub Projects" -ForegroundColor White
Write-Host "  Owner: $Owner | Project: #$ProjectNumber | Repo: $Repo" -ForegroundColor Gray
if ($DryRun) {
    Write-Host "  MODO SIMULACION (-DryRun): no se creará nada en GitHub" -ForegroundColor Yellow
}
Write-Host "==================================================================" -ForegroundColor DarkGray
Write-Host ""

if ($DryRun) {
    $i = 0
    foreach ($row in $items) {
        $i++
        Write-Host ("[{0,2}/{1}] (DRY-RUN) {2}" -f $i, $items.Count, $row.Title) -ForegroundColor Cyan
        Write-Host ("        Status={0} | Estimate={1} | Módulos={2}" -f $row.Status, $row.Estimate, $row.Modulos) -ForegroundColor Gray
    }
    Write-Host ""
    Write-Host "Simulación completada ($($items.Count) ítems listos). Quita -DryRun para cargarlos a GitHub." -ForegroundColor Green
    exit 0
}

# Verificar autenticación y permisos sobre Projects v2
& gh auth status 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "No has iniciado sesión en gh. Ejecuta: gh auth login  y luego: gh auth refresh -s project"
}

Write-Host "[1/3] Consultando estructura del proyecto #$ProjectNumber en $Owner..." -ForegroundColor Cyan
$projJson = & gh project view $ProjectNumber --owner $Owner --format json 2>&1
if ($LASTEXITCODE -ne 0) {
    throw "No se pudo leer el proyecto #$ProjectNumber en '$Owner'. Verifica el número y ejecuta 'gh auth refresh -s project'. Detalle: $projJson"
}
$proj = $projJson | ConvertFrom-Json
$projectId = $proj.id

$fieldsJson = & gh project field-list $ProjectNumber --owner $Owner --format json 2>&1
if ($LASTEXITCODE -ne 0) {
    throw "No se pudieron listar los campos del proyecto: $fieldsJson"
}
$fields = ($fieldsJson | ConvertFrom-Json).fields

$statusField   = $fields | Where-Object { $_.name -eq "Status" } | Select-Object -First 1
$estimateField = $fields | Where-Object { $_.name -eq "Estimate" } | Select-Object -First 1

$statusOptions = @{}
if ($statusField -and $statusField.options) {
    foreach ($opt in $statusField.options) {
        $statusOptions[$opt.name.ToLowerInvariant()] = $opt.id
    }
}

Write-Host "[2/3] Revisando ítems existentes para evitar duplicados..." -ForegroundColor Cyan
$existingTitles = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
$listJson = & gh project item-list $ProjectNumber --owner $Owner --limit 200 --format json 2>&1
if ($LASTEXITCODE -eq 0 -and $listJson) {
    $listObj = $listJson | ConvertFrom-Json
    foreach ($it in $listObj.items) {
        if ($it.title) { [void]$existingTitles.Add([string]$it.title) }
    }
}
Write-Host "  Ítems ya presentes en el backlog: $($existingTitles.Count)" -ForegroundColor Gray

Write-Host "[3/3] Cargando ítems de integration..." -ForegroundColor Cyan
$creados = 0
$omitidos = 0
$idx = 0

foreach ($row in $items) {
    $idx++
    $titulo = [string]$row.Title
    if ($existingTitles.Contains($titulo)) {
        Write-Host ("[{0,2}/{1}] OMITIDO (ya existe): {2}" -f $idx, $items.Count, $titulo) -ForegroundColor Yellow
        $omitidos++
        continue
    }

    $criterios = ([string]$row.CriteriosAceptacion).Replace("\n", "`n")
    $body = @"
### Objetivo (Rama ``integration``)
$($row.Descripcion)

### Módulos involucrados
$($row.Modulos)

### Criterios de aceptación
$criterios
"@

    $itemId = $null
    if ($SoloDraft) {
        $draftJson = & gh project item-create $ProjectNumber --owner $Owner --title $titulo --body $body --format json 2>&1
        if ($LASTEXITCODE -ne 0) {
            Write-Host ("[{0,2}/{1}] ERROR creando draft: {2}" -f $idx, $items.Count, $draftJson) -ForegroundColor Red
            continue
        }
        $itemId = ($draftJson | ConvertFrom-Json).id
    } else {
        $issueArgs = @("issue", "create", "--repo", $Repo, "--title", $titulo, "--body", $body)
        if ($Assignee) { $issueArgs += @("--assignee", $Assignee) }
        $issueUrl = (& gh @issueArgs 2>&1 | Select-Object -Last 1).ToString().Trim()
        if ($LASTEXITCODE -ne 0 -or -not ($issueUrl -match "^https://")) {
            Write-Host ("[{0,2}/{1}] ERROR creando issue: {2}" -f $idx, $items.Count, $issueUrl) -ForegroundColor Red
            continue
        }
        $addJson = & gh project item-add $ProjectNumber --owner $Owner --url $issueUrl --format json 2>&1
        if ($LASTEXITCODE -ne 0) {
            Write-Host ("[{0,2}/{1}] AVISO: Issue creado ($issueUrl) pero falló al añadir al project: {2}" -f $idx, $items.Count, $addJson) -ForegroundColor Yellow
            continue
        }
        $itemId = ($addJson | ConvertFrom-Json).id
    }

    # Asignar Status (Todo / In Progress / Done)
    if ($itemId -and $statusField) {
        $stKey = ([string]$row.Status).Trim().ToLowerInvariant()
        if ($statusOptions.ContainsKey($stKey)) {
            & gh project item-edit --project-id $projectId --id $itemId --field-id $statusField.id --single-select-option-id $statusOptions[$stKey] 2>$null | Out-Null
        }
    }

    # Asignar Estimate (número Fibonacci)
    if ($itemId -and $estimateField -and ($row.Estimate -match "^\d+$")) {
        & gh project item-edit --project-id $projectId --id $itemId --field-id $estimateField.id --number ([double]$row.Estimate) 2>$null | Out-Null
    }

    Write-Host ("[{0,2}/{1}] OK  {2}  [Status={3}, Estimate={4}]" -f $idx, $items.Count, $titulo, $row.Status, $row.Estimate) -ForegroundColor Green
    $creados++
}

Write-Host ""
Write-Host "Resumen: $creados creados, $omitidos omitidos por ya existir." -ForegroundColor Cyan
Write-Host "Abre tu tablero en: https://github.com/orgs/$Owner/projects/$ProjectNumber" -ForegroundColor White
