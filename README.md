# 교회관리 프로그램 (Church Manager) 2.4

교적·재정·출결·심방을 한 곳에서 관리하는 **한국어 교회 관리 프로그램**입니다.
설치 없이 실행되고, 모든 자료는 **엑셀 파일**로 저장됩니다. 보고서는 A4 인쇄 미리보기로 바로 인쇄하고, 같은 내용의 엑셀 파일도 함께 남습니다.

> 옛 FoxPro 기반 교회 관리 프로그램(SC2000)을 쓰던 교회를 위해, 그 백업 파일(rar/zip)을 읽어
> 모든 자료를 옮겨 오는 기능을 함께 제공합니다. 이 프로젝트는 해당 제품·회사와 제휴 관계가 없는
> **독립 구현물**입니다. ([NOTICE.md](NOTICE.md))

## 특징

- **설치 불필요** — 포터블 zip을 풀고 `실행.bat` 더블클릭 (파이썬 동봉, 관리자 권한 불필요)
- **SC2000 자료 그대로** — 백업(rar/zip)을 읽고, 변환한 엑셀을 **다시 읽어 장부별 건수·금액을 원본과 대조**한 뒤에만 교체
- **SC2000으로 되돌리기** — 고친 자료를 SC2000용 rar 백업으로 만들고, 만든 파일을 다시 읽어 대조
- **빠른 헌금 입력** — 이름 → `Enter` → 금액 → `Enter` 반복 (한 건 약 0.1초), 명단 붙여넣기
- **엑셀로 올리고 확인 후 등록** — 재정(은행 거래내역 포함)·교인 엑셀을 올리면 미리보기에서 줄마다 확인·수정한 뒤 등록, 중복 의심 자동 표시
- **재정 현황 화면** — 계표(일·주·월·연·기간) · 예산대비 · 전년대비를 관/항/목 단계로 바로 확인
- **교적카드** — 사진, 가족·심방·출결·경력·헌금·기도(교역자란) 탭, 변경 이력 자동 기록, 분가·번호변경 시 모든 기록의 번호 자동 갱신
- **예배(모임)별 출결** — 주차를 날짜와 함께 고르는 주간 점검, 53주 연간 출석표, 결석자명부
- **일정·생일** — 음력 생일 자동 환산 달력, 기념일, 다가오는 생일
- **보고서 30여 종** — 출납보고서·계표·수지보고서·예산서·예산대비·전년대비·개인별헌금·주일통계서·
  지출내역·헌금자명단·**기부금영수증(일련번호 발급대장)**·각종 명부·카드·라벨·일정표
- **바로 인쇄** — 보고서를 만들면 A4 인쇄 미리보기가 열림. 실제 쪽 나눔·쪽마다 반복되는 머리글·쪽 번호,
  컬러/흑백, 용지 방향, 한 쪽 맞춤, 시트 선택. 엑셀이 없어도 인쇄·PDF 저장 가능
- **계정·권한** — 계정마다 메뉴 지정, 서버에서도 차단. 비밀번호는 암호화 저장, 첫 로그인 때 변경 강제
- **안전한 저장** — 바뀐 내용은 즉시 대기본(JSON)에 기록하고 엑셀은 뒤에서 저장. 갑자기 꺼져도 다음 실행 때 복구.
  종료 시·매주 자동 백업, 화면에서 원하는 시점으로 복원
- **외부 전송 없음** — 인터넷으로 자료를 보내지 않는 로컬 전용 프로그램

## 설치 (일반 사용자)

1. [Releases](../../releases/latest)에서 **`ChurchManager-Setup-2.4.0.exe`**를 내려받아 더블클릭
   ("Windows의 PC 보호" 창이 뜨면 [추가 정보] → [실행])
2. 설치가 끝나면 프로그램이 열립니다 → 담당자에게 받은 아이디로 로그인 → **새 비밀번호로 바꾸기**
3. SC2000을 쓰던 교회: 시작 메뉴의 **SC2000 백업 넣는 폴더**에 백업 파일(예: `B261108.rar`)을 넣고
   [설정·기초자료 → 데이터관리 → SC2000 백업 가져오기]
4. 새로 시작하는 교회: 처음 화면에서 **엑셀 서식**을 내려받아 채우고 올리기

👉 자세한 순서는 **[처음 설치 안내](설치안내.md)**, 전체 사용법은 [사용설명서](사용설명서.md)를 보세요.
설치 없이 쓰려면 Releases의 `church-manager-windows-portable.zip`을 풀고 `실행.bat`을 실행합니다.
## 개발자용

```powershell
# 1) 포터블 런타임 만들기 (python\ 폴더, 한 번만)
powershell -ExecutionPolicy Bypass -File tools\build_portable.ps1

# 2) 실행
python\python.exe program\server.py            # 브라우저로 열기
python\python.exe program\server.py --desktop  # 앱 창으로 열기

# 3) 자동 테스트 (가짜 SC2000 백업으로 가져오기·API·권한·보고서 전부 점검)
python\python.exe -m pip install -r requirements-dev.txt
python\python.exe -m pytest tests -q

# 4) 실제 백업으로 전체 점검 (임시 폴더에서 실행, 실제 데이터는 건드리지 않음)
python\python.exe tools\verify_backup.py DB\B261108.rar

# 5) 배포 zip 만들기 → dist\church-manager-portable.zip
powershell -ExecutionPolicy Bypass -File tools\build_portable.ps1 -Zip

# 6) 설치 파일 만들기 (Inno Setup 6 필요) → dist\ChurchManager-Setup-2.4.0.exe
powershell -ExecutionPolicy Bypass -File tools\build_installer.ps1
```

환경변수: `CHURCH_BASE`(프로그램 폴더 대신 쓸 자료 폴더), `CHURCH_PORT`(기본 8399), `CHURCH_SYNC_SAVE=1`(엑셀 즉시 저장).

## 구조

```
program/
├── server.py       # Flask API · 로그인/권한 표(RULES) · 앱 창 구동 · 자동 백업
├── store.py        # 엑셀 DB 계층 (제목 행 기준 읽기, 값 정규화, 대기본+백그라운드 저장)
├── finance.py      # 재정 집계 (화면과 보고서가 같은 계산 사용)
├── importer.py     # SC2000 백업 → 엑셀 변환 + 다시 읽어 대조
├── sc2000.py       # 엑셀 자료 → SC2000용 백업(rar): 바탕 백업에서 달라진 줄만 고치고 다시 읽어 대조
├── foxfile.py      # DBF·FPT·CDX 쓰기, 저장 방식 RAR 쓰기
├── receipt.py      # 기부금영수증 대상·가족 합산·발급 전 검토 규칙
├── reports.py      # 엑셀 보고서 (A4 인쇄 설정, 기부금영수증 발급대장)
├── printview.py    # 보고서 엑셀 → A4 인쇄 미리보기 HTML (/print/<파일>, static/print.css·print.js)
├── setup_excel.py  # 처음 시작하기 서식 생성·반영
├── util.py         # 날짜·주차·음력·파일명 도우미
├── bin/UnRAR.exe   # RAR 해제 (RARLAB 프리웨어)
└── static/         # 화면 (core.js 공통 · v_fin 재정 · v_mem 교적 · v_rep 보고서 · v_receipt 영수증 발급 · v_set 설정)
tests/              # pytest — fixture_dbf.py 가 가짜 SC2000 백업을 만든다
tools/              # build_portable.ps1, verify_backup.py
```

### 데이터 파일 (`데이터/`)

| 파일 | 시트 |
|------|------|
| 설정DB.xlsx | 교회정보, 기초코드, 사용자(암호화된 비밀번호), 영수증발급, 기념일 |
| 교적DB.xlsx | 교인, 가족, 구역, 분가, 심방, 이력, 기도, 행사연혁 |
| 재정DB.xlsx | 장부(구분·전년이월 포함), 계정과목 |
| 거래내역/거래_{장부번호}.xlsx | 장부별 거래 (유형: 성도·무명·방문) |
| 출결DB.xlsx | 교인 × 연도 × 모임별 53주 출결 |
| 비품DB.xlsx | 비품 |
| 사진/ | 교인 사진 |
| .저장대기/ | 엑셀로 옮겨 적기 전의 대기본 (평소에는 비어 있음) |

장부번호 = 연도 4자리 + 순번 2자리 (예: `202601`), 교인번호 = 가족번호 4자리 + 순번 2자리.
엑셀로 직접 고쳐도 됩니다(첫 줄 제목만 그대로 두면 열 순서가 바뀌어도 읽힘). 프로그램을 쓰는 중에는 파일을 닫아 두세요.

## 기여

- **교회 실제 데이터를 절대 포함하지 마세요.** (`데이터/`, `백업/`, `보고서/`, `*.rar` 는 `.gitignore`로 제외)
- 스크린샷의 교인 이름·금액은 가려 주세요.
- `python\python.exe -m pytest tests -q`가 모두 통과해야 합니다.

## 라이선스

[MIT](LICENSE). 동봉된 UnRAR.exe는 RARLAB 프리웨어로 별도 라이선스를 따릅니다 ([NOTICE.md](NOTICE.md)).
