@echo off
rem AutoCAD urun katalogu: yerel sunucuyu acar ve tarayicida gosterir (http://127.0.0.1:8797).
rem Kapatmak icin bu pencereyi kapat.
chcp 65001 >nul
cd /d "%~dp0"
title AutoCAD Urun Katalogu
where python >nul 2>nul
if errorlevel 1 (
  echo Python bulunamadi. Python 3 kurulu olmali.
  pause
  exit /b 1
)
python -X utf8 sunucu.py --ac
if errorlevel 1 pause
