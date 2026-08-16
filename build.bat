@echo off
setlocal
python -m venv .venv
call .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install pyinstaller
pyinstaller --noconfirm --clean --windowed --name TrueConfHello --collect-all customtkinter --collect-all pystray --collect-all PIL --hidden-import=win32timezone app\main.py
echo.
echo EXE: dist\Hello\TrueConfHello.exe
pause
