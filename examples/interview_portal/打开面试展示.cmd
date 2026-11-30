@echo off
cd /d "%~dp0"
python portal-assets/launch.py
if errorlevel 1 pause
