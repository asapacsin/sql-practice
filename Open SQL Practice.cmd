@echo off
cd /d "%~dp0"
python practice.py web
if errorlevel 1 pause
