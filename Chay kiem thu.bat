@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONDONTWRITEBYTECODE=1
set PYTHONIOENCODING=utf-8
py -3.13 -W ignore::ResourceWarning -m unittest discover -s tests -t tests
echo.
if errorlevel 1 (echo CO BAI THU HONG - xem chi tiet o tren) else (echo TAT CA DEU DAT)
pause
