@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"

echo ========================================
echo IMAP Mail Viewer
echo ========================================
echo.
echo Input format examples:
echo   email----password----client_id----refresh_token
echo   email----password
echo   email----x----client_id----refresh_token
echo.
set /p "ACCOUNT_LINE=Paste account line and press Enter: "
if not defined ACCOUNT_LINE (
    echo No account line entered.
    pause
    exit /b 1
)

set /p "MAIL_LIMIT=How many recent mails to read [default 5]: "
if not defined MAIL_LIMIT set "MAIL_LIMIT=5"

set "TEMP_ACCOUNT_FILE=%TEMP%\imap_receiver_account_%RANDOM%%RANDOM%.txt"
set "PYTHONPATH=%~dp0src"
python -c "import os, pathlib; pathlib.Path(os.environ['TEMP_ACCOUNT_FILE']).write_text(os.environ['ACCOUNT_LINE'], encoding='utf-8')"
if errorlevel 1 (
    echo Failed to write temporary account file.
    pause
    exit /b 1
)

echo.
echo Checking account format first...
python -m mailtool.cli --accounts "%TEMP_ACCOUNT_FILE%" parse-test
if errorlevel 1 (
    set "EXIT_CODE=%ERRORLEVEL%"
    del "%TEMP_ACCOUNT_FILE%" >nul 2>nul
    echo.
    echo Account format check failed.
    pause
    exit /b %EXIT_CODE%
)

if /I "%MAIL_LIMIT%"=="parse" (
    del "%TEMP_ACCOUNT_FILE%" >nul 2>nul
    echo.
    echo Parse-only check completed. No network connection was attempted.
    pause
    exit /b 0
)

set "OUTPUT_DIR=%~dp0mail_output"

echo.
echo Connecting to IMAP server. This can take 10-60 seconds if the network or token is slow...
echo Press Ctrl+C if you want to cancel.
echo Full email HTML, text, and attachments will be saved to: %OUTPUT_DIR%
echo.
python -m mailtool.cli --accounts "%TEMP_ACCOUNT_FILE%" receive --limit %MAIL_LIMIT% --output-dir "%OUTPUT_DIR%"
set "EXIT_CODE=%ERRORLEVEL%"

del "%TEMP_ACCOUNT_FILE%" >nul 2>nul
echo.
if not "%EXIT_CODE%"=="0" (
    echo Read failed. Exit code: %EXIT_CODE%
    echo Check email, client_id, refresh_token, IMAP enabled, and network access to outlook.office365.com.
) else (
    echo Done. Opening output folder...
    start "" "%OUTPUT_DIR%"
)
echo.
pause
exit /b %EXIT_CODE%
