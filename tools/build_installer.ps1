<#
  설치 파일(setup.exe) 만들기 — Inno Setup 6 필요
  1) python\ 런타임이 없으면 build_portable.ps1 로 만듭니다
  2) installer\church-manager.iss 를 컴파일 → dist\ChurchManager-Setup-버전.exe
#>
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$iscc = @(
  "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
  "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
  "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
  "$root\tools\innosetup\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 (ISCC.exe) 를 찾지 못했습니다. https://jrsoftware.org/isdl.php 에서 설치하세요." }
if (-not (Test-Path "$root\python\pythonw.exe")) {
  & powershell -NoProfile -ExecutionPolicy Bypass -File "$root\tools\build_portable.ps1"
}
# 앱 창(pywebview)이 열리는 런타임인지 확인 — 부품이 빠지면 엣지 창으로 열리고 작업표시줄 아이콘이 엣지가 됨
& "$root\python\python.exe" -c "import webview, flask, openpyxl, dbfread, python_calamine, korean_lunar_calendar; import webview.platforms.winforms"
if ($LASTEXITCODE -ne 0) { throw "python\ 런타임에 빠진 패키지가 있습니다. tools\build_portable.ps1 -Force 로 다시 만드세요." }
& "$root\python\python.exe" "$root\tools\make_manual.py"
New-Item -ItemType Directory -Force "$root\dist" | Out-Null
& $iscc "/Q" "$root\installer\church-manager.iss"
if ($LASTEXITCODE -ne 0) { throw "설치 파일 만들기 실패" }
Get-ChildItem "$root\dist" -Filter "*.exe" | Sort-Object LastWriteTime -Descending | Select-Object -First 1 |
  ForEach-Object { "만들었습니다: {0} ({1:N1} MB)" -f $_.FullName, ($_.Length / 1MB) }
