@echo off
chcp 65001 >nul
title VigiaSLP - Sistema Integrado
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\setup\iniciar.ps1" %*
set "EXIT_CODE=%ERRORLEVEL%"
echo.
pause
exit /b %EXIT_CODE%
