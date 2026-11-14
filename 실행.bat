@echo off
rem 교회관리 프로그램 실행 — Windows 10 / 11
setlocal EnableExtensions
chcp 65001 >nul 2>nul
cd /d "%~dp0"

rem ---- 1) 동봉된 포터블 파이썬 (python 폴더) ----
if exist "%~dp0python\pythonw.exe" (
  start "" "%~dp0python\pythonw.exe" "%~dp0program\server.py" --desktop --log
  exit /b 0
)

rem ---- 2) 이 PC에 설치된 파이썬 3.10 이상 ----
set "PY="
where py >nul 2>nul && (
  for %%V in (3.13 3.12 3.11 3.10) do (
    if not defined PY ( py -%%V -V >nul 2>nul && set "PY=py -%%V" )
  )
)
if not defined PY ( where python >nul 2>nul && python -c "import sys; raise SystemExit(0 if sys.version_info>=(3,10) else 1)" >nul 2>nul && set "PY=python" )
if not defined PY goto nopython

if not exist "%~dp0program\.deps_ok" (
  echo  처음 실행 — 필요한 구성 요소를 설치합니다. 잠시 기다려 주세요...
  %PY% -m pip install -q -r "%~dp0requirements.txt" > "%~dp0실행로그.txt" 2>&1
  %PY% -c "import flask, openpyxl, dbfread" >> "%~dp0실행로그.txt" 2>&1 || goto pipfail
  echo ok> "%~dp0program\.deps_ok"
)
start "" %PY% "%~dp0program\server.py" --desktop --log
exit /b 0

:pipfail
echo.
echo  [오류] 구성 요소 설치에 실패했습니다. 인터넷 연결을 확인하세요.
start "" notepad "%~dp0실행로그.txt"
pause
exit /b 1

:nopython
echo.
echo  [안내] 프로그램을 실행할 파이썬을 찾지 못했습니다.
echo   - 포터블 배포본(church-manager-portable.zip)을 내려받아 압축을 풀고 다시 실행하거나,
echo   - 개발자라면 tools\build_portable.ps1 로 python 폴더를 만드세요.
pause
exit /b 1
