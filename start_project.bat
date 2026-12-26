@echo off
title KLC Project - START

set "PROJECT_DIR=%~dp0"

echo Starting KLC Project with ngrok publishing...

powershell -NoProfile -ExecutionPolicy Bypass -Command "$root=$env:PROJECT_DIR; $python=Join-Path $root '.venv\Scripts\python.exe'; $entry=Join-Path $root 'main_app.py'; $pidFile=Join-Path $root 'uvicorn.pid'; if(!(Test-Path $python)){Write-Host 'Python environment not found: .venv'; exit 1}; if(Test-Path $pidFile){$old=Get-Content $pidFile; $existing=Get-CimInstance Win32_Process -Filter ('ProcessId = ' + $old) -ErrorAction SilentlyContinue; if($existing -and $existing.ExecutablePath -ieq $python -and ($existing.CommandLine -match [regex]::Escape($entry) -or $existing.CommandLine -match 'main_app:app')){Write-Host 'Project is already running. Stop it first to restart with the main_app.py/ngrok launcher.'; exit 0}else{Remove-Item $pidFile -Force}}; $p=Start-Process -FilePath $python -ArgumentList ([char]34 + $entry + [char]34) -WorkingDirectory $root -PassThru; Set-Content -LiteralPath $pidFile -Value $p.Id"

if errorlevel 1 pause
if exist "%PROJECT_DIR%uvicorn.pid" (
    timeout /t 3 /nobreak >nul
    start "" http://127.0.0.1:8000/klc/admin
)