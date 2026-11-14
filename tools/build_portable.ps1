<#
  포터블 런타임 만들기
  - python.org 공식 embeddable Python 을 프로젝트의 python\ 폴더에 풀고
  - requirements.txt 의 패키지를 그 안에 설치합니다.
  - 관리자 권한·시스템 설치·PATH 변경이 필요 없습니다.

  사용:  powershell -ExecutionPolicy Bypass -File tools\build_portable.ps1
         (-Zip 을 붙이면 dist\church-manager-portable.zip 까지 만듭니다)
#>
param(
  [string]$PythonVersion = "3.12.10",
  [switch]$Zip,
  [switch]$Force
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = "Tls12"

$root = Split-Path -Parent $PSScriptRoot
$py   = Join-Path $root "python"
$tmp  = Join-Path $env:TEMP ("church_build_" + [guid]::NewGuid().ToString("N").Substring(0, 8))
New-Item -ItemType Directory -Force $tmp | Out-Null

try {
  if ((Test-Path "$py\python.exe") -and -not $Force) {
    Write-Host "python\ 폴더가 이미 있습니다. 패키지만 갱신합니다. (새로 만들려면 -Force)"
  } else {
    if (Test-Path $py) { Remove-Item -Recurse -Force $py }
    $zipUrl = "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip"
    Write-Host "Python $PythonVersion 내려받는 중..."
    Invoke-WebRequest -UseBasicParsing $zipUrl -OutFile "$tmp\py.zip"
    Expand-Archive -Force "$tmp\py.zip" $py
    # site-packages 사용 허용
    $pth = Get-ChildItem $py -Filter "python*._pth" | Select-Object -First 1
    (Get-Content $pth.FullName) -replace '^#\s*import site', 'import site' |
      Set-Content -Encoding ascii $pth.FullName
    Write-Host "pip 설치 중..."
    Invoke-WebRequest -UseBasicParsing "https://bootstrap.pypa.io/get-pip.py" -OutFile "$tmp\get-pip.py"
    & "$py\python.exe" "$tmp\get-pip.py" --no-warn-script-location -q
    if ($LASTEXITCODE -ne 0) { throw "pip 설치 실패" }
  }

  Write-Host "패키지 설치 중..."
  # embeddable Python 은 격리 빌드가 동작하지 않으므로 빌드 도구를 먼저 넣고 격리 없이 설치
  & "$py\python.exe" -m pip install -q --no-warn-script-location setuptools wheel
  if ($LASTEXITCODE -ne 0) { throw "빌드 도구 설치 실패" }
  & "$py\python.exe" -m pip install -q --no-warn-script-location --no-build-isolation -r "$root\requirements.txt"
  if ($LASTEXITCODE -ne 0) { throw "패키지 설치 실패" }

  & "$py\python.exe" -c "import flask, openpyxl, dbfread, python_calamine, korean_lunar_calendar; print('필수 패키지 확인 완료')"
  if ($LASTEXITCODE -ne 0) { throw "패키지 확인 실패" }
  & "$py\python.exe" -c "import webview; print('pywebview 확인 완료')"
  if ($LASTEXITCODE -ne 0) { Write-Warning "pywebview 를 불러오지 못했습니다. 브라우저 창 모드로 실행됩니다." }

  # 배포본에 필요 없는 캐시 정리
  Get-ChildItem $py -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force
  Write-Host "완료: $py"

  if ($Zip) {
    $dist = Join-Path $root "dist"
    New-Item -ItemType Directory -Force $dist | Out-Null
    $stage = Join-Path $tmp "church-manager"
    New-Item -ItemType Directory -Force $stage | Out-Null
    foreach ($item in @("program", "python", "실행.bat", "바로가기 만들기.bat", "사용매뉴얼.html",
                        "사용설명서.md", "설치안내.md", "README.md", "LICENSE", "NOTICE.md", "SECURITY.md", "requirements.txt")) {
      $src = Join-Path $root $item
      if (Test-Path $src) { Copy-Item -Recurse -Force $src $stage }
    }
    foreach ($d in @("데이터", "백업", "보고서", "DB")) { New-Item -ItemType Directory -Force (Join-Path $stage $d) | Out-Null }
    Set-Content -Encoding utf8 (Join-Path $stage "DB\여기에_SC2000백업을_넣으세요.txt") "SC2000 백업 파일(예: B261108.rar)을 이 폴더에 두고 프로그램의 [설정 → 데이터관리 → SC2000 백업 가져오기]에서 선택하세요."
    Get-ChildItem $stage -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force
    # 개발용 테스트 도구는 배포본에서 뺌
    Get-ChildItem (Join-Path $stage "python\Lib\site-packages") -Directory |
      Where-Object { $_.Name -match "^(_?pytest|pluggy|iniconfig)" } | Remove-Item -Recurse -Force
    Get-ChildItem (Join-Path $stage "python\Lib\site-packages") -File -Filter "py.py" -ErrorAction SilentlyContinue | Remove-Item -Force
    $out = Join-Path $dist "church-manager-portable.zip"
    if (Test-Path $out) { Remove-Item -Force $out }
    Compress-Archive -Path "$stage\*" -DestinationPath $out
    Write-Host "배포 파일: $out"
  }
}
finally {
  Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}
