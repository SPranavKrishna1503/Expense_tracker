$runtime = Join-Path $PSScriptRoot ".runtime"
foreach ($name in @("backend", "frontend")) {
  $pidFile = Join-Path $runtime "$name.pid"
  if (Test-Path $pidFile) {
    $processId = 0
    if ([int]::TryParse((Get-Content $pidFile -Raw).Trim(), [ref]$processId)) {
      $process = Get-CimInstance Win32_Process -Filter "ProcessId = $processId" -ErrorAction SilentlyContinue
      $expectedCommand = if ($name -eq "backend") { "app.main:app" } else { "vite.js" }
      if ($process -and $process.CommandLine -like "*$expectedCommand*") {
        Stop-Process -Id $processId
      } elseif ($process) {
        Write-Warning "PID $processId no longer matches the managed $name command; leaving it untouched."
      }
    }
    Remove-Item $pidFile
    Write-Host "Stopped $name."
  }
}
