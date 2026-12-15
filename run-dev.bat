@echo off
chcp 65001 >nul
cd /d "%~dp0app"
python -m pip install -q pystray Pillow
python main.py
