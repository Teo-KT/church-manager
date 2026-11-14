# 다른 PC에서 이어가기

- 저장소: https://github.com/Teo-KT/church-manager
- 웹 매뉴얼: https://teo-kt.github.io/church-manager/ (`docs/index.html` = `사용매뉴얼.html`)

## 개발 환경 만들기 (Windows 10/11)

```powershell
powershell -ExecutionPolicy Bypass -File tools\build_portable.ps1   # python\ 포터블 런타임
python\python.exe -m pip install -r requirements-dev.txt            # pytest
python\python.exe -m pytest tests -q                                # 테스트 (가짜 SC2000 백업 사용)
python\python.exe program\server.py                                 # 실행 (브라우저)
```

## 배포

```powershell
python\python.exe tools\make_manual.py                              # 사용설명서.md → 사용매뉴얼.html
powershell -ExecutionPolicy Bypass -File tools\build_portable.ps1 -Zip   # dist\church-manager-portable.zip
powershell -ExecutionPolicy Bypass -File tools\build_installer.ps1       # dist\교회관리프로그램_설치_버전.exe (Inno Setup 6)
```

릴리스에 올릴 때 파일 이름은 ASCII로: `ChurchManager-Setup-버전.exe`, `church-manager-windows-portable.zip`.
매뉴얼을 고치면 `docs/index.html`에도 `사용매뉴얼.html`을 복사할 것.

## 실제 백업으로 전체 점검

```powershell
python\python.exe tools\verify_backup.py DB\B261108.rar   # 임시 폴더에서 가져오기·대조·보고서 전부
```

## 주의

- 교회 실제 자료(데이터/백업/보고서/DB의 rar, 개발계획.md)는 절대 커밋하지 않는다 (`.gitignore`).
- 2.x 부터 Windows 10/11 전용 (Python 3.12). Windows 7 은 1.x 포터블을 쓴다.
