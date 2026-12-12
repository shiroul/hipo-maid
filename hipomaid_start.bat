@echo off
REM Hipomaid one-button start: starts the scheduled task if the bot is not running.
powershell -NoProfile -Command "if (Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { $_.CommandLine -like '*main.py*' }) { Write-Host 'Hipomaid is already running.' } else { Start-ScheduledTask Hipomaid; Start-Sleep 4; if (Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { $_.CommandLine -like '*main.py*' }) { Write-Host 'Hipomaid started - gateway connecting.' } else { Write-Host 'Start failed - check .superpowers\hipomaid.log' } }"
timeout /t 3 >nul 2>&1 || ping -n 4 127.0.0.1 >nul
