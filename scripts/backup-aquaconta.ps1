$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($env:DATABASE_URL)) {
    throw "Define DATABASE_URL en la sesión de PowerShell antes de ejecutar el respaldo."
}

$backupDirectory = Join-Path $HOME "AquaContaBackups"
New-Item -ItemType Directory -Path $backupDirectory -Force | Out-Null

$timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$backupFile = Join-Path $backupDirectory "aquaconta-$timestamp.dump"

Write-Host "Creando respaldo PostgreSQL..."
& pg_dump --format=custom --no-owner --no-acl --file $backupFile $env:DATABASE_URL
if ($LASTEXITCODE -ne 0) {
    Remove-Item $backupFile -Force -ErrorAction SilentlyContinue
    throw "pg_dump terminó con error. No se considera válido el respaldo."
}

Write-Host "Verificando estructura del archivo..."
& pg_restore --list $backupFile | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "El archivo no pasó la verificación de pg_restore."
}

$hash = Get-FileHash -Path $backupFile -Algorithm SHA256
Write-Host ""
Write-Host "Respaldo verificado:"
Write-Host $backupFile
Write-Host "SHA256: $($hash.Hash)"
Write-Host "Copia el archivo a almacenamiento externo cifrado. No lo subas al repositorio."
