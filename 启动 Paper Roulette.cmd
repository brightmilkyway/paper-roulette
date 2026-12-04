@echo off
chcp 65001 >nul
cd /d "%~dp0"
where pwsh >nul 2>nul
if %errorlevel%==0 (
  pwsh -NoProfile -File "%~dp0start.ps1"
) else (
  powershell -NoProfile -File "%~dp0start.ps1"
)
if errorlevel 1 pause
