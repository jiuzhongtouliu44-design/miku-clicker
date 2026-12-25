@echo off
cd /d "%~dp0"
python -m PyInstaller --noconfirm --onedir --windowed --name MikuClicker --icon "assets\chibi_miku_idle.ico" --add-data "assets;assets" main.py
echo.
echo Build finished: dist\MikuClicker\MikuClicker.exe
pause
