@echo off
rem Double-click to start the demo. Logic and Korean messages are in demo_start.ps1 (kept separate so the encoding cannot break).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0demo_start.ps1"
if errorlevel 1 pause
