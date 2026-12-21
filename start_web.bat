@echo off
setlocal
cd /d "%~dp0"
echo ===================================================
echo     Launching 8MB Local Web Studio...
echo ===================================================
python app.py --web
pause
