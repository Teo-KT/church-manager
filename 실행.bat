@echo off
rem Church Manager launcher — Windows 7 / 8 / 10 / 11
setlocal EnableExtensions
cd /d "%~dp0"
set "LOG=%~dp0실행로그.txt"
set "PY="
set "MODE=--desktop"

> "%LOG%" echo ===== start %date% %time% =====

rem Prefer UTF-8 console; ignore failure on very old systems
chcp 65001 >nul 2>nul

rem ---- 1) Bundled Python (portable) ----
if exist "%~dp0python\python.exe" (
  "%~dp0python\python.exe" -V >> "%LOG%" 2>&1
  if not errorlevel 1 (
    set "PY=%~dp0python\python.exe"
    goto have_python
  )
  >> "%LOG%" echo bundled python failed to start
)

rem ---- 2) System Python 3.8+ ----
where py >nul 2>nul
if not errorlevel 1 (
  for %%V in (3.12 3.11 3.10 3.9 3.8) do (
    if not defined PY (
      py -%%V -V >nul 2>nul
      if not errorlevel 1 set "PY=py -%%V"
    )
  )
)
if not defined PY (
  where python >nul 2>nul
  if not errorlevel 1 set "PY=python"
)
if not defined PY (
  where python3 >nul 2>nul
  if not errorlevel 1 set "PY=python3"
)
if not defined PY goto nopython

%PY% -V >> "%LOG%" 2>&1
if errorlevel 1 goto nopython

rem Reject Python older than 3.8
%PY% -c "import sys; raise SystemExit(0 if sys.version_info>=(3,8) else 1)" >> "%LOG%" 2>&1
if errorlevel 1 goto oldpython

:have_python
rem On Windows 7 / Server 2008 R2 prefer browser mode (no WebView2)
for /f "tokens=2 delims=[]" %%A in ('ver') do set "VERSTR=%%A"
echo %VERSTR% | find "6.1." >nul
if not errorlevel 1 set "MODE=--browser"
echo %VERSTR% | find "6.0." >nul
if not errorlevel 1 set "MODE=--browser"

rem First-run dependency install (system Python only; portable already has packages)
if exist "%~dp0program\.deps_ok" goto run
if exist "%~dp0python\python.exe" (
  echo ok> "%~dp0program\.deps_ok"
  goto run
)
echo Installing required packages. Please wait...
%PY% -m pip install "flask==3.0.3" "werkzeug==3.0.6" "openpyxl==3.1.5" "dbfread==2.0.7" "jinja2==3.1.4" "markupsafe==2.1.5" >> "%LOG%" 2>&1
%PY% -c "import flask, openpyxl, dbfread" >> "%LOG%" 2>&1
if errorlevel 1 goto pipfail
echo ok> "%~dp0program\.deps_ok"

:run
echo.
echo  Starting Church Manager...
echo  (Close the app window or browser tab when finished)
echo.
%PY% program\server.py %MODE% >> "%LOG%" 2>&1
if errorlevel 1 goto crashed
exit /b 0

:crashed
echo.
echo  [Error] The program did not exit normally.
echo  Opening 실행로그.txt ...
del "%~dp0program\.deps_ok" >nul 2>nul
start "" notepad "%LOG%"
pause
exit /b 1

:pipfail
echo.
echo  [Error] Package install failed. Check internet connection.
start "" notepad "%LOG%"
pause
exit /b 1

:oldpython
echo.
echo  [안내] Python 3.8 이상이 필요합니다.
echo  포터블 zip(church-manager-windows-portable.zip)을 사용하거나
echo  https://www.python.org/downloads/release/python-3810/ 에서 3.8.10 을 설치하세요.
echo  (Windows 7 은 Python 3.9 이상이 동작하지 않습니다)
pause
exit /b 1

:nopython
echo.
echo  [안내] Python 을 찾지 못했습니다.
echo  1. 포터블 배포본을 쓰거나
echo  2. Python 3.8.10 설치 (Windows 7 포함) 후 PATH 에 추가
echo     https://www.python.org/downloads/release/python-3810/
pause
exit /b 1
