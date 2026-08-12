@echo off
chcp 65001 >nul
title 교회관리 프로그램
cd /d "%~dp0"
set LOG=실행로그.txt
echo ===== 실행 시작 %date% %time% ===== > "%LOG%"

rem ---- 동봉된 파이썬 우선 (포터블) ----
if exist "%~dp0python\python.exe" (
    set PY="%~dp0python\python.exe"
    goto run
)

rem ---- 시스템 파이썬 ----
set PY=
py -3 -V >nul 2>nul && set PY=py -3
if not defined PY ( python -V >nul 2>nul && set PY=python )
if not defined PY ( python3 -V >nul 2>nul && set PY=python3 )
if not defined PY goto nopython
%PY% -V >> "%LOG%" 2>&1

rem ---- 구성요소 확인은 최초 1회만 (이후엔 바로 실행 = 빠른 시작) ----
if exist "%~dp0program\.deps_ok" goto run
%PY% -c "import flask, openpyxl, dbfread" >nul 2>nul
if errorlevel 1 (
    echo 프로그램 구성요소를 설치하는 중입니다. 잠시만 기다려 주세요...
    %PY% -m pip install flask openpyxl dbfread >> "%LOG%" 2>&1
    %PY% -c "import flask, openpyxl, dbfread" >nul 2>nul
    if errorlevel 1 goto pipfail
)
rem 선택 구성요소(속도·앱창·RAR) - 실패해도 계속
%PY% -m pip install python-calamine pywebview unrar-cffi >> "%LOG%" 2>&1
echo ok > "%~dp0program\.deps_ok"

:run
echo.
echo  교회관리 프로그램을 시작합니다. 잠시만 기다려 주세요...
echo  (앱 창을 닫으면 프로그램이 종료됩니다)
echo.
%PY% program\server.py --desktop >> "%LOG%" 2>&1
if errorlevel 1 goto crashed
exit /b 0

:crashed
echo.
echo  [문제 발생] 프로그램이 정상 종료되지 않았습니다.
echo  잠시 후 열리는 실행로그.txt 내용을 확인해 주세요.
del "%~dp0program\.deps_ok" >nul 2>nul
start notepad "%LOG%"
pause
exit /b 1

:pipfail
echo.
echo  [문제 발생] 구성요소 설치에 실패했습니다. (인터넷 연결을 확인하세요)
start notepad "%LOG%"
pause
exit /b 1

:nopython
echo.
echo  [안내] 이 컴퓨터에서 Python을 찾지 못했습니다.
echo  1. https://www.python.org/downloads/ 에서 Python 설치
echo  2. 설치 첫 화면에서 "Add python.exe to PATH" 반드시 체크
echo  3. 설치 후 이 파일을 다시 더블클릭
echo.
pause
exit /b 1
