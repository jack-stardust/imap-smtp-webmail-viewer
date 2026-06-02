@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "PYTHONPATH=%~dp0src"
echo ========================================
echo IMAP WebUI Mail Viewer
echo ========================================
echo.
echo Opening http://127.0.0.1:8765/
echo Keep this window open while using the WebUI.
echo Press Ctrl+C in this window to stop the server.
echo.
python -m mailtool.webui
pause
