@echo off
setlocal
cd /d "%~dp0"
if not exist "%USERPROFILE%\anaconda3\condabin\conda.bat" (
  echo ERROR: Anaconda was not found at the expected location.
  echo Send a screenshot. No installation is needed now.
  pause
  exit /b 2
)
call "%USERPROFILE%\anaconda3\condabin\conda.bat" activate dti6302
if errorlevel 1 (
  echo ERROR: Cannot activate dti6302. Send this screenshot.
  pause
  exit /b 2
)
python -u "%~dp0batch_extract.py"
set "batch_exit_code=%ERRORLEVEL%"
echo.
if not "%batch_exit_code%"=="0" echo ERROR or incomplete run. Send the result ZIP or this screenshot.
echo Press any key to close this window.
pause >nul
exit /b %batch_exit_code%
