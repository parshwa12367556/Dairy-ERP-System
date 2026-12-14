param(
    [switch]$Enterprise
)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
$envFile = Join-Path $PSScriptRoot ".env"

if (-not (Test-Path -LiteralPath $venvPython)) {
    throw "The backend virtual environment was not found."
}
if (-not (Test-Path -LiteralPath $envFile)) {
    throw "backend/.env is missing. Configure the runtime database DSN and protected secrets outside Git."
}

$values = @{}
foreach ($line in Get-Content -LiteralPath $envFile) {
    if ($line -match '^([A-Za-z_][A-Za-z0-9_]*)=(.*)$') {
        $values[$matches[1]] = $matches[2]
    }
}

if (($values["DATABASE_URL"] -notmatch '^postgresql\+psycopg://smb_erp_runtime@127\.0\.0\.1:5432/smb_erp_dev$')) {
    throw "DATABASE_URL must use smb_erp_runtime and smb_erp_dev."
}
foreach ($name in @("JWT_SECRET_KEY", "AUTH_TOTP_KEY")) {
    if (-not $values.ContainsKey($name) -or [string]::IsNullOrWhiteSpace($values[$name])) {
        throw "$name is required for authenticated development and must be stored outside Git."
    }
}
if ($values["APP_ENV"] -ne "development") {
    throw "APP_ENV must be development."
}

$env:DATABASE_URL = $values["DATABASE_URL"]
$env:APP_ENV = $values["APP_ENV"]
$env:JWT_SECRET_KEY = $values["JWT_SECRET_KEY"]
$env:AUTH_TOTP_KEY = $values["AUTH_TOTP_KEY"]
$env:PGPASSFILE = $values["PGPASSFILE"]
$env:ENTERPRISE_DEV_ENABLED = $(if ($Enterprise) { "1" } else { "0" })

& (Join-Path $PSScriptRoot ".venv\Scripts\flask.exe") --app app run --host 127.0.0.1 --port 5000 --no-reload
