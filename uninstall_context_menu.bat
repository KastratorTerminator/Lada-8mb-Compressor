@echo off
setlocal
cd /d "%~dp0"
echo ================================================================
echo   Removing 8MB Compressor from Windows Explorer Context Menu
echo ================================================================
python context_menu.py --remove
echo.
pause
