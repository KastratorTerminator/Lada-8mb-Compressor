@echo off
setlocal
cd /d "%~dp0"
echo ================================================================
echo   Installing 8MB Compressor into Windows Explorer Context Menu
echo ================================================================
python context_menu.py
echo.
pause
