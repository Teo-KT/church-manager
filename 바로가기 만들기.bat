@echo off
chcp 65001 >nul
cd /d "%~dp0"
powershell -NoProfile -Command ^
  "$ws = New-Object -ComObject WScript.Shell;" ^
  "$desktop = [Environment]::GetFolderPath('Desktop');" ^
  "foreach ($dir in @($desktop, (Get-Location).Path)) {" ^
  "  $lnk = $ws.CreateShortcut((Join-Path $dir '교회관리 프로그램.lnk'));" ^
  "  $py = Join-Path (Get-Location).Path 'python\pythonw.exe';" ^
  "  if (Test-Path $py) { $lnk.TargetPath = $py; $lnk.Arguments = ('\"' + (Join-Path (Get-Location).Path 'program\server.py') + '\" --desktop --log') } else { $lnk.TargetPath = (Join-Path (Get-Location).Path '실행.bat') };" ^
  "  $lnk.WorkingDirectory = (Get-Location).Path;" ^
  "  $lnk.IconLocation = (Join-Path (Get-Location).Path 'program\static\icon.ico');" ^
  "  $lnk.Description = '교회관리 프로그램';" ^
  "  $lnk.WindowStyle = 7;" ^
  "  $lnk.Save() }"
echo.
echo  바탕화면과 이 폴더에 "교회관리 프로그램" 바로가기를 만들었습니다.
echo  이제 바탕화면의 교회 아이콘으로 실행하세요.
echo.
pause
