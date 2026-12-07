@echo off
cd /d "%~dp0"
if exist "venv\Scripts\activate.bat" call "venv\Scripts\activate.bat"
echo Starting gesture control (internal player demo)...
python gesture_control.py --mode internal %*
if errorlevel 1 pause
pause
