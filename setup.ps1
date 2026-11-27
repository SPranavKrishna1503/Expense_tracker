$ErrorActionPreference = "Stop"
$root = $PSScriptRoot

function Step($name, [scriptblock]$action) {
  Write-Host "`n== $name ==" -ForegroundColor Cyan
  & $action
  if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) { throw "$name failed (exit code $LASTEXITCODE)." }
  Write-Host "OK: $name" -ForegroundColor Green
}

$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) { $python = Get-Command py -ErrorAction SilentlyContinue }
if (-not $python) { throw "Python 3.11+ is required. Install it from https://www.python.org/downloads/ and rerun setup." }
if (-not (Get-Command node -ErrorAction SilentlyContinue) -or -not (Get-Command npm -ErrorAction SilentlyContinue)) {
  throw "Node.js and npm are required. Install Node.js LTS from https://nodejs.org/ and rerun setup."
}

Step "Check environment" { & $python.Source "$root\scripts\check_environment.py" }
if (-not (Test-Path "$root\.env")) {
  Copy-Item "$root\.env.example" "$root\.env"
  $envAcl = Get-Acl "$root\.env"
  $envAcl.SetAccessRuleProtection($true, $false)
  foreach ($rule in @($envAcl.Access)) { $envAcl.RemoveAccessRuleSpecific($rule) | Out-Null }
  $currentUser = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
  $envAcl.SetAccessRule((New-Object System.Security.AccessControl.FileSystemAccessRule($currentUser, "FullControl", "Allow")))
  Set-Acl "$root\.env" $envAcl
  Write-Host "Created a user-private .env from the example without replacing an existing file."
}
if (-not (Test-Path "$root\backend\venv\Scripts\python.exe")) {
  Step "Create Python virtual environment" { & $python.Source -m venv "$root\backend\venv" }
}
$venvPython = "$root\backend\venv\Scripts\python.exe"
Step "Install backend dependencies" { & $venvPython -m pip install -r "$root\backend\requirements.txt" }
Step "Install frontend dependencies" { Push-Location "$root\frontend"; try { npm install } finally { Pop-Location } }
Step "Configure PostgreSQL and create database if approved" { & $venvPython "$root\scripts\setup_database.py" }
Step "Apply Alembic migrations" { Push-Location "$root\backend"; try { & $venvPython -m alembic upgrade head } finally { Pop-Location } }
Step "Seed predefined categories" { & $venvPython "$root\scripts\setup_database.py" --seed }
Step "Run backend verification tests" { Push-Location "$root\backend"; try { & $venvPython -m unittest discover -s tests } finally { Pop-Location } }
Step "Configure optional Groq AI" { & $venvPython "$root\scripts\setup_groq.py" }
if (Test-Path "$root\.env") {
  $envAcl = Get-Acl "$root\.env"
  $envAcl.SetAccessRuleProtection($true, $false)
  foreach ($rule in @($envAcl.Access)) { $envAcl.RemoveAccessRuleSpecific($rule) | Out-Null }
  $currentUser = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
  $envAcl.SetAccessRule((New-Object System.Security.AccessControl.FileSystemAccessRule($currentUser, "FullControl", "Allow")))
  Set-Acl "$root\.env" $envAcl
}
Step "Build frontend" { Push-Location "$root\frontend"; try { npm run build } finally { Pop-Location } }
Write-Host "`nSetup complete. Run .\start.ps1 to start the application." -ForegroundColor Green
