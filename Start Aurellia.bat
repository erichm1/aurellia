@echo off
rem Starts the server. Keep this window open while you play. Ctrl+C saves everyone and stops it.
title Aurellia server
cd /d "%~dp0"
server\.venv\Scripts\python -u tools\dev.py
echo.
echo The server has stopped.
pause
