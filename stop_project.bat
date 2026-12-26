@echo off
title KLC Project - STOP

set "PROJECT_DIR=%~dp0"

echo Stopping KLC Project...

powershell -NoProfile -ExecutionPolicy Bypass -Command "$root=$env:PROJECT_DIR; $pidFile=Join-Path $root 'uvicorn.pid'; if(!(Test-Path $pidFile)){Write-Host 'No project PID file found'; exit 0}; $id=[int](Get-Content $pidFile); $p=Get-CimInstance Win32_Process -Filter ('ProcessId = ' + $id) -ErrorAction SilentlyContinue; $python=Join-Path $root '.venv\Scripts\python.exe'; $entry=Join-Path $root 'main_app.py'; if($p -and $p.ExecutablePath -ieq $python -and ($p.CommandLine -match [regex]::Escape($entry) -or $p.CommandLine -match 'main_app:app')){taskkill.exe /PID $id /T /F}else{Write-Host 'Project process not found or PID no longer matches'}; Remove-Item $pidFile -Force"

echo.
echo Project stopped.
pause