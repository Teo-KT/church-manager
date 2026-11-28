; 교회관리 프로그램 설치 파일 (Inno Setup 6)
; 만들기: powershell -ExecutionPolicy Bypass -File tools\build_installer.ps1

#define AppName "교회관리 프로그램"
#define AppVer "2.2.0"
#define AppExe "python\pythonw.exe"

[Setup]
AppId={{6C1C9C2E-6F4B-4E3A-9B7E-2C5D8A1F0B21}
AppName={#AppName}
AppVersion={#AppVer}
AppPublisher=Church Manager
DefaultDirName={sd}\교회관리프로그램
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; 관리자 권한 없이 설치 (교회 사무실 PC에서도 바로 설치)
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
OutputBaseFilename=교회관리프로그램_설치_{#AppVer}
SetupIconFile=..\program\static\icon.ico
UninstallDisplayIcon={app}\program\static\icon.ico
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0

[Languages]
Name: "korean"; MessagesFile: "compiler:Languages\Korean.isl"

[Tasks]
Name: "desktopicon"; Description: "바탕화면에 바로가기 만들기"; GroupDescription: "바로가기:"

[Dirs]
; 자료 폴더 — 제거할 때도 지우지 않음
Name: "{app}\데이터"; Flags: uninsneveruninstall
Name: "{app}\백업"; Flags: uninsneveruninstall
Name: "{app}\보고서"; Flags: uninsneveruninstall
Name: "{app}\DB"; Flags: uninsneveruninstall

[Files]
Source: "..\program\*"; DestDir: "{app}\program"; Excludes: "__pycache__\*,.deps_ok"; Flags: recursesubdirs ignoreversion
Source: "..\python\*"; DestDir: "{app}\python"; Excludes: "__pycache__\*,Lib\site-packages\pytest*,Lib\site-packages\_pytest\*,Lib\site-packages\pluggy*,Lib\site-packages\iniconfig*"; Flags: recursesubdirs ignoreversion
Source: "..\실행.bat"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\사용매뉴얼.html"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\사용설명서.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\설치안내.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\NOTICE.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\SECURITY.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; Parameters: """{app}\program\server.py"" --desktop --log"; WorkingDir: "{app}"; IconFilename: "{app}\program\static\icon.ico"; AppUserModelID: "ChurchManager.ChurchApp"
Name: "{group}\사용 매뉴얼"; Filename: "{app}\사용매뉴얼.html"
Name: "{group}\자료 폴더 열기"; Filename: "{app}\데이터"
Name: "{group}\SC2000 백업 넣는 폴더"; Filename: "{app}\DB"
Name: "{group}\처음 설치 안내"; Filename: "{app}\설치안내.md"
Name: "{group}\{#AppName} 제거"; Filename: "{uninstallexe}"
Name: "{userdesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Parameters: """{app}\program\server.py"" --desktop --log"; WorkingDir: "{app}"; IconFilename: "{app}\program\static\icon.ico"; AppUserModelID: "ChurchManager.ChurchApp"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Parameters: """{app}\program\server.py"" --desktop --log"; WorkingDir: "{app}"; Description: "지금 {#AppName} 실행"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\program\__pycache__"
Type: filesandordirs; Name: "{app}\python"
Type: files; Name: "{app}\.port"

[Messages]
korean.FinishedLabel=설치를 마쳤습니다. 담당자에게 받은 아이디로 로그인한 뒤 새 비밀번호로 바꾸세요.%n%n교회 자료(데이터·백업 폴더)는 프로그램을 제거해도 지워지지 않습니다.

[Code]
function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if CurPageID = wpSelectDir then
    if FileExists(AddBackslash(WizardDirValue) + 'tools\build_installer.ps1') then
    begin
      MsgBox('이 폴더는 프로그램을 개발하는 원본 폴더입니다.' + #13#10 + '다른 폴더를 골라 설치하세요.', mbError, MB_OK);
      Result := False;
    end;
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
  if WizardSilent and FileExists(ExpandConstant('{sd}\교회관리프로그램\tools\build_installer.ps1')) and (Pos('/DIR=', UpperCase(GetCmdTail)) = 0) then
  begin
    Log('개발 원본 폴더에는 설치하지 않습니다.');
    Result := False;
  end;
end;