@echo off
cd /d "%~dp0"
if exist "venv\Scripts\activate.bat" call "venv\Scripts\activate.bat"
echo Starting gesture control (controls the active media player)...
python gesture_control.py --mode system %*
if errorlevel 1 pause
pause
