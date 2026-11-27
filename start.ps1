$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$runtime = Join-Path $root ".runtime"
New-Item -ItemType Directory -Force -Path $runtime | Out-Null
$envFile = Join-Path $root ".env"
if (-not (Test-Path $envFile)) { throw "Configuration is missing. Run .\setup.ps1 first." }
$backendPidFile = Join-Path $runtime "backend.pid"
$frontendPidFile = Join-Path $runtime "frontend.pid"
if ((Test-Path $backendPidFile) -or (Test-Path $frontendPidFile)) { throw "Application PID files already exist. Run .\stop.ps1 before starting again." }
$python = Join-Path $root "backend\venv\Scripts\python.exe"
if (-not (Test-Path $python)) { throw "Virtual environment missing. Run .\setup.ps1 first." }
if (-not (Test-Path (Join-Path $root "frontend\node_modules"))) { throw "Frontend dependencies missing. Run .\setup.ps1 first." }

$api = Start-Process -FilePath $python -ArgumentList "-m uvicorn app.main:app --host 127.0.0.1 --port 8000" -WorkingDirectory (Join-Path $root "backend") -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runtime "backend.log") -RedirectStandardError (Join-Path $runtime "backend-error.log")
$api.Id | Set-Content $backendPidFile
$node = (Get-Command node -ErrorAction Stop).Source
$vite = Join-Path $root "frontend\node_modules\vite\bin\vite.js"
$web = Start-Process -FilePath $node -ArgumentList "`"$vite`" --host 127.0.0.1" -WorkingDirectory (Join-Path $root "frontend") -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runtime "frontend.log") -RedirectStandardError (Join-Path $runtime "frontend-error.log")
$web.Id | Set-Content $frontendPidFile
Start-Sleep -Seconds 2
if (-not (Get-Process -Id $api.Id -ErrorAction SilentlyContinue)) {
  throw "Backend process exited during startup. Check .runtime\backend-error.log."
}
if (-not (Get-Process -Id $web.Id -ErrorAction SilentlyContinue)) {
  throw "Frontend process exited during startup. Check .runtime\frontend-error.log."
}
& $python "$root\scripts\health_check.py"
if ($LASTEXITCODE -ne 0) { throw "Application health checks failed. See .runtime logs and stop with .\stop.ps1." }
Write-Host "Backend: http://127.0.0.1:8000 (PID $($api.Id))"
Write-Host "Frontend: http://127.0.0.1:5173 (PID $($web.Id))"
Write-Host "Stop both application processes with .\stop.ps1. PostgreSQL is not managed by this script."
