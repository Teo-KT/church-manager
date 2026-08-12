# -*- coding: utf-8 -*-
"""SC2000 백업(rar/zip) 가져오기: 압축 해제 → DBF 읽기 → 엑셀 DB 재생성"""
import os, re, glob, shutil, zipfile, tempfile, subprocess
from collections import Counter
from datetime import date, datetime

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

import store
from store import STORE, DATA_DIR, BACKUP_DIR

ENC = "cp949"
HEADER_FILL = PatternFill("solid", fgColor="1F3A5F")
HEADER_FONT = Font(name="맑은 고딕", size=10, bold=True, color="FFFFFF")


# ================= 압축 해제 =================
def _find_tool():
    """RAR을 풀 수 있는 프로그램 탐색 (동봉된 UnRAR.exe 최우선)"""
    candidates = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "bin", "UnRAR.exe")]
    pf = [os.environ.get("ProgramFiles", r"C:\Program Files"),
          os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")]
    for base in pf:
        candidates += [
            os.path.join(base, "WinRAR", "UnRAR.exe"),
            os.path.join(base, "WinRAR", "Rar.exe"),
            os.path.join(base, "7-Zip", "7z.exe"),
        ]
    for name in ("unrar", "rar", "7z", "unar", "bsdtar"):
        p = shutil.which(name)
        if p:
            candidates.append(p)
    return [c for c in candidates if os.path.exists(c)]


def extract_archive(path, dest):
    """zip/rar 압축을 dest에 푼다. 실패 시 RuntimeError."""
    low = path.lower()
    if low.endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            z.extractall(dest)
        return "zip"
    if not low.endswith(".rar"):
        raise RuntimeError("zip 또는 rar 파일만 가져올 수 있습니다.")
    # 1) 동봉/설치된 외부 프로그램 (UnRAR.exe / WinRAR / 7-Zip)
    for tool in _find_tool():
        name = os.path.basename(tool).lower()
        try:
            if "7z" in name:
                cmd = [tool, "x", "-y", f"-o{dest}", path]
            elif "bsdtar" in name:
                cmd = [tool, "-xf", path, "-C", dest]
            elif os.path.splitext(name)[0] == "unar":
                cmd = [tool, "-force-overwrite", "-o", dest, path]
            else:  # unrar / rar
                cmd = [tool, "x", "-y", path, dest + os.sep]
            r = subprocess.run(cmd, capture_output=True, timeout=600)
            if r.returncode == 0:
                return os.path.basename(tool)
        except Exception:
            continue
    # 2) unrar-cffi (파이썬 모듈)
    try:
        from unrar.cffi import rarfile as _rf
        rf = _rf.RarFile(path)
        for n in rf.namelist():
            out = os.path.join(dest, n.replace("\\", "/"))
            os.makedirs(os.path.dirname(out) or dest, exist_ok=True)
            with open(out, "wb") as f:
                f.write(rf.read(n))
        return "unrar-cffi"
    except ImportError:
        pass
    except Exception as e:
        raise RuntimeError(f"RAR 해제 중 오류: {e}")
    raise RuntimeError(
        "RAR 해제에 실패했습니다. program/bin/UnRAR.exe 파일이 있는지 확인하고, "
        "백신이 차단했다면 허용해 주세요. (대안: WinRAR/7-Zip 설치 또는 zip으로 변환)")


def _glob_ci(folder, pattern):
    """윈도우(대소문자 무시)에서 같은 파일이 두 번 잡히지 않는 glob"""
    seen = {}
    for f in glob.glob(os.path.join(folder, pattern)) + glob.glob(os.path.join(folder, pattern.lower())):
        seen[os.path.normcase(f)] = f
    return sorted(seen.values())


def _locate_data_dir(root):
    """MON_YEAR.DBF가 있는 폴더 탐색 (압축 안에 하위폴더가 있을 수 있음)"""
    for cur, _, files in os.walk(root):
        for f in files:
            if f.upper() == "MON_YEAR.DBF":
                return cur
    # MN 파일만이라도
    for cur, _, files in os.walk(root):
        if any(re.match(r"MN\d{6}\.DBF", f, re.I) for f in files):
            return cur
    return None


# ================= DBF 읽기 =================
def dbf_rows(path):
    if not path or not os.path.exists(path):
        return []
    from dbfread import DBF
    try:
        return list(DBF(path, encoding=ENC, char_decode_errors="replace"))
    except Exception:
        return list(DBF(path, encoding=ENC, char_decode_errors="replace",
                        ignore_missing_memofile=True))


def _find_file(src, name):
    """대소문자 무시하고 파일 찾기"""
    for f in os.listdir(src):
        if f.upper() == name.upper():
            return os.path.join(src, f)
    return None


def s(v):
    if v is None:
        return ""
    if isinstance(v, str):
        return v.strip()
    return v


def d(v):
    return v if isinstance(v, date) else None


# ================= 엑셀 쓰기 =================
def write_sheet(ws, headers, rows, widths=None):
    ws.append(headers)
    for c in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=c)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for row in rows:
        ws.append(row)
    if widths:
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}1"


def _jd(*parts):
    return "".join(parts)


# SC2000 설치본 SET.DBF에 남는 제작사 견본값(교회 자료 아님). 가져오기 때 해당 칸을 비움.
VENDOR_JUNK = {
    _jd("수원 권선구 ", "매산로2가 8-2"),
    _jd("02)704", "-2234"),
    _jd("704-", "2234"),
    _jd("원", "일연"),
    "실장",
    _jd("피엘", "소프트"),
}


def _clean_vendor(v):
    """구버전 SET.DBF에 남아있던 제작사 견본값 제거"""
    if v is None:
        return ""
    return "" if str(v).strip() in VENDOR_JUNK else v


def _prefer_clean(kept, imported):
    k = _clean_vendor(kept)
    if k:
        return k
    return _clean_vendor(imported)


def migrate(src, out):
    """SC2000 DBF 폴더(src) → 엑셀 데이터 폴더(out). 결과 요약 리스트 반환."""
    os.makedirs(out, exist_ok=True)
    os.makedirs(os.path.join(out, "거래내역"), exist_ok=True)
    report = []

    # ---------- 1. 설정DB ----------
    set_rows = dbf_rows(_find_file(src, "SET.DBF"))
    st = set_rows[0] if set_rows else {}
    saints = dbf_rows(_find_file(src, "SAINT.DBF"))
    church = pastor = ""
    for r in saints:
        if s(r.get("POSITION")) == "담임목사":
            church = s(r.get("COM"))
            pastor = s(r.get("NAME"))
            break
    # 기존 설정 보존(교회명/고유번호 등 사용자가 고쳐둔 값 우선)
    keep = {r["항목"]: r["값"] for r in STORE.data.get("교회정보", [])} if STORE.data.get("교회정보") else {}
    wb = Workbook()
    ws = wb.active
    ws.title = "교회정보"
    tel = (s(st.get("DDD")) + ")" + s(st.get("TEL"))) if s(st.get("TEL")) else ""
    info = [
        ("교회명", keep.get("교회명") or church or "교회명을 입력하세요"),
        ("담임목사", keep.get("담임목사") or pastor),
        ("주소", _prefer_clean(keep.get("주소", ""), s(st.get("ADDRESS")))),
        ("전화", _prefer_clean(keep.get("전화", ""), tel)),
        ("고유번호", keep.get("고유번호", "")),
        ("집례자", _prefer_clean(keep.get("집례자", ""), s(st.get("JIPRAE")))),
        ("직위", _prefer_clean(keep.get("직위", ""), s(st.get("JIKWHI")))),
        ("교구명칭", keep.get("교구명칭") or s(st.get("DATA1")) or "교구"),
        ("구역명칭", keep.get("구역명칭") or s(st.get("DATA2")) or "구역"),
        ("세례명칭", keep.get("세례명칭") or s(st.get("DATA3")) or "세례"),
        ("비밀번호", keep.get("비밀번호", "")),
        ("기부금단체유형", keep.get("기부금단체유형", "종교단체")),
        ("기부금코드", keep.get("기부금코드", "41")),
    ]
    write_sheet(ws, ["항목", "값"], info, [16, 50])
    PAGE_NAMES = {1: "기관", 2: "봉사부서", 3: "교육훈련기관", 4: "예배", 5: "직분",
                  6: "신급", 7: "학력", 8: "직업", 9: "가족관계", 10: "본적"}
    codes = dbf_rows(_find_file(src, "CODE.DBF"))
    rows = [[r["PAGE"], PAGE_NAMES.get(r["PAGE"], ""), r["CODE"], s(r["CONT"]),
             s(r.get("GUBUNCONT")), s(r.get("BIGO"))]
            for r in sorted(codes, key=lambda x: ((x["PAGE"] or 0), (x["CODE"] or 0)))]
    write_sheet(wb.create_sheet("기초코드"), ["분류번호", "분류명", "코드", "내용", "구분내용", "비고"],
                rows, [10, 14, 8, 24, 14, 20])
    users = STORE.data.get("사용자") or [
        {"아이디": "pastor", "비밀번호": "pastor", "권한": "마스터", "이름": "목회자", "메뉴권한": ""},
        {"아이디": "income", "비밀번호": "income", "권한": "일반", "이름": "재정부",
         "메뉴권한": "entry,ledger,accounts,books,finstats,reports"},
    ]
    write_sheet(wb.create_sheet("사용자"), ["아이디", "비밀번호", "권한", "이름", "메뉴권한"],
                [[u.get("아이디", ""), u.get("비밀번호", ""), u.get("권한", ""), u.get("이름", ""),
                  u.get("메뉴권한", "")] for u in users],
                [14, 14, 10, 14, 40])
    wb.save(os.path.join(out, "설정DB.xlsx"))
    report.append(("설정DB", "기초코드", len(rows)))

    # ---------- 2. 교적DB ----------
    wb = Workbook()
    headers = store.SCHEMA["교인"]
    gubun_txt = {1: "등록교인", 2: "새신자", 3: "전도대상", 4: "타교회",
                 5: "불출석", 6: "비등록", 7: "전출자", 8: "사망자"}
    sex_map = {1: "남", 2: "여"}
    yang_map = {1: "양", 2: "음"}
    rows = []
    for r in sorted(saints, key=lambda x: s(x["CODE"])):
        rows.append([
            s(r["CODE"]), s(r["NAME"]), s(r["CODE"])[:4], s(r["RELATION"]),
            gubun_txt.get(r["GUBUN"], s(r["GUBUN"])), s(r["ANO"]), d(r["R_DATE"]), s(r["LEADER"]),
            sex_map.get(r["SEX"], ""), yang_map.get(r["YANGUM"], ""), d(r["BIRTHDAY"]), d(r["REAL_BIR"]),
            d(r["MARRY"]), s(r["BONJUK"]), s(r["HAND"]), s(r["EMAIL"]),
            s(r["ADDRESS"]), s(r["POSTNO"]), s(r["TELEPHONE"]), s(r["COM"]), s(r["TEL2"]),
            s(r["ADDRESS2"]), s(r["POSTNO2"]),
            s(r["POSITION"]), s(r["JOB"]), s(r["SKILL"]), s(r["SCHOOL"]), s(r["SCHNAME"]),
            s(r["JIKBUN"]), d(r["JIKDATE"]), s(r["JIKMAN"]), s(r["SINGUB"]), d(r["SINDATE"]), s(r["SINMAN"]),
            s(r["GIKWAN"]), d(r["GK_DATE"]), s(r["GK_JIK"]), d(r["GK_JDATE"]),
            s(r["BUSU1"]), s(r["BU_JIK1"]), d(r["BU_DATE1"]), d(r["BU_JDATE1"]),
            s(r["BUSU2"]), s(r["BU_JIK2"]), d(r["BU_DATE2"]), d(r["BU_JDATE2"]),
            s(r["BUSU3"]), s(r["BU_JIK3"]), d(r["BU_DATE3"]), d(r["BU_JDATE3"]),
            s(r["ED1"]), s(r["EDYEAR1"]), d(r["EDSDATE1"]), d(r["EDFDATE1"]),
            s(r["ED2"]), s(r["EDYEAR2"]), d(r["EDSDATE2"]), d(r["EDFDATE2"]),
            s(r["ED3"]), s(r["EDYEAR3"]), d(r["EDSDATE3"]), d(r["EDFDATE3"]),
            s(r["CAR"]), s(r["CARNO"]), s(r["CARCOLOR"]), d(r["OUTDATE"]), d(r["DEADDATE"]),
            s(r["SAJIN"]), s(r["BIGO"]), s(r["USER1"]), s(r["USER2"]), s(r["USER3"]),
        ])
    ws = wb.active
    ws.title = "교인"
    write_sheet(ws, headers, rows, [9, 10, 8, 8, 8, 9, 11] + [10] * (len(headers) - 7))
    report.append(("교적DB", "교인", len(rows)))

    fams = dbf_rows(_find_file(src, "FAMILY.DBF"))
    rows = [[s(r["FCODE"]), s(r["FNAME"]), r["MEMBER"], s(r["SAJIN"]), s(r.get("GAJOK"))]
            for r in sorted(fams, key=lambda x: s(x["FCODE"]))]
    write_sheet(wb.create_sheet("가족"), store.SCHEMA["가족"], rows, [10, 12, 8, 40, 40])
    report.append(("교적DB", "가족", len(rows)))

    areas = dbf_rows(_find_file(src, "AREA.DBF"))
    rows = [[s(r["ANO"]), s(r["AREA1"]), s(r["AREA2"]), s(r["AREA3"]), r["TOT"]]
            for r in sorted(areas, key=lambda x: s(x["ANO"]))]
    write_sheet(wb.create_sheet("구역"), store.SCHEMA["구역"], rows, [10, 14, 14, 14, 8])
    report.append(("교적DB", "구역", len(rows)))

    bunga = dbf_rows(_find_file(src, "BUNGA.DBF"))
    rows = [[d(r["P_DATE"]), s(r["CODE"]), s(r["NAME"]), s(r["FNAME"]), s(r["NCODE"]), s(r["BIGO"])]
            for r in bunga]
    write_sheet(wb.create_sheet("분가"), store.SCHEMA["분가"], rows, [11, 11, 10, 12, 11, 30])
    report.append(("교적DB", "분가", len(rows)))

    sim = dbf_rows(_find_file(src, "SIMBANG.DBF"))
    rows = [[d(r["P_DATE"]), s(r["CODE"]), s(r["TITLE"]), s(r["WORSHIP"]), s(r["BIGO"])] for r in sim]
    write_sheet(wb.create_sheet("심방"), store.SCHEMA["심방"], rows, [11, 10, 30, 50, 40])
    report.append(("교적DB", "심방", len(rows)))

    hist = dbf_rows(_find_file(src, "HISTORY.DBF"))
    hist_gubun = {1: "구역변경", 2: "학력변경", 3: "신급변경", 4: "직분임명",
                  5: "기관임명", 6: "봉사부서임명", 7: "교육훈련기관임명"}
    rows = [[d(r["P_DATE"]), s(r["CODE"]), hist_gubun.get(r["GUBUN"], s(r["GUBUN"])), s(r["CONT"]), s(r["BIGO"])]
            for r in sorted(hist, key=lambda x: (d(x["P_DATE"]) or date(1900, 1, 1)))]
    write_sheet(wb.create_sheet("이력"), store.SCHEMA["이력"], rows, [11, 10, 14, 30, 40])
    report.append(("교적DB", "이력", len(rows)))

    pray = dbf_rows(_find_file(src, "PRAY.DBF"))
    rows = [[d(r["P_DATE"]), s(r["CODE"]), s(r["TITLE"]), s(r["WORSHIP"]), s(r["BIGO"])] for r in pray]
    write_sheet(wb.create_sheet("기도"), store.SCHEMA["기도"], rows, [11, 10, 30, 50, 40])
    report.append(("교적DB", "기도", len(rows)))

    work = dbf_rows(_find_file(src, "WORK_SC.DBF"))
    rows = [[d(r["P_DATE"]), s(r["CONT"]), s(r["BIGO0"]), s(r["BIGO"]), r.get("ORD") or 0] for r in work]
    write_sheet(wb.create_sheet("행사연혁"), store.SCHEMA["행사연혁"], rows, [11, 40, 30, 40, 8])
    report.append(("교적DB", "행사연혁", len(rows)))
    wb.save(os.path.join(out, "교적DB.xlsx"))

    # ---------- 3. 출결DB ----------
    chul = dbf_rows(_find_file(src, "CHUL.DBF"))
    name_by_code = {s(r["CODE"]): s(r["NAME"]) for r in saints}
    wb = Workbook()
    ws = wb.active
    ws.title = "출결"
    rows = []
    for r in sorted(chul, key=lambda x: (x["YEAR"] or 0, s(x["CODE"]))):
        code = s(r["CODE"])
        marks = ["1" if s(r[f"A{i}"]) else "" for i in range(1, 54)]
        rows.append([code, name_by_code.get(code, ""), r["YEAR"]] + marks + [sum(1 for m in marks if m)])
    write_sheet(ws, store.SCHEMA["출결"], rows, [9, 10, 7] + [4] * 53 + [7])
    wb.save(os.path.join(out, "출결DB.xlsx"))
    report.append(("출결DB", "출결", len(rows)))

    # ---------- 4. 재정DB ----------
    mn = _glob_ci(src, "MN*.DBF")
    mc = _glob_ci(src, "MC*.DBF")
    ynos = sorted({m.group(2) for f in mn + mc
                   for m in [re.search(r"(MN|MC)(\d{6})\.DBF$", os.path.basename(f), re.I)] if m})
    monyear = {s(r["YNO"]): r for r in dbf_rows(_find_file(src, "MON_YEAR.DBF"))}
    accounts = {y: dbf_rows(_find_file(src, f"MC{y}.DBF")) for y in ynos}
    trans = {y: dbf_rows(_find_file(src, f"MN{y}.DBF")) for y in ynos}

    def dominant_gwan(yno):
        c = Counter()
        for r in accounts.get(yno, []):
            if r["GUBUN"] == 1 and s(r["MONEY1"]):
                c[s(r["MONEY1"])] += 1
        for r in trans.get(yno, []):
            b = s(r["BIGO"]).split("/")
            if r["GUBUN"] == 1 and b and b[0]:
                c[b[0]] += 2
        if not c:
            for r in trans.get(yno, []):
                b = s(r["BIGO"]).split("/")
                if b and b[0]:
                    c[b[0]] += 1
        return c.most_common(1)[0][0] if c else ""

    wb = Workbook()
    ws = wb.active
    ws.title = "장부"
    book_rows = []
    for yno in ynos:
        year, seq = yno[:4], yno[4:]
        my = monyear.get(yno)
        if my:
            title, sdate, fdate = s(my["TITLE"]), d(my["S_DATE"]), d(my["F_DATE"])
            inlvl, outlvl, bigo = my["IN"] or 3, my["OUT"] or 3, ""
        else:
            gwan = dominant_gwan(yno)
            title = f"{year}년도 예산" if seq == "01" else (f"{year}년도 {gwan}" if gwan else f"{year}년도 장부{int(seq)}")
            dates = [d(r["P_DATE"]) for r in trans.get(yno, []) if d(r["P_DATE"])]
            sdate = min(min(dates) if dates else date(int(year), 1, 1), date(int(year), 1, 1))
            fdate = max(max(dates) if dates else date(int(year), 12, 31), date(int(year), 12, 31))
            inlvl, outlvl, bigo = 3, 3, "구버전에서 자동복원"
        book_rows.append([yno, year, title, sdate, fdate, inlvl, outlvl, bigo])
    write_sheet(ws, store.SCHEMA["장부"], book_rows, [10, 8, 26, 11, 11, 12, 12, 20])
    report.append(("재정DB", "장부", len(book_rows)))

    ws = wb.create_sheet("계정과목")
    acc_rows = []
    for yno in ynos:
        for r in sorted(accounts[yno], key=lambda x: (x["GUBUN"] or 0, s(x["MNO"]))):
            acc_rows.append([yno, "수입" if r["GUBUN"] == 1 else "지출", s(r["MNO"]),
                             s(r["MONEY1"]), s(r["MONEY2"]), s(r["MONEY3"]),
                             r["AMT"] if r["AMT"] is not None else "",
                             r["AMT2"] if r["AMT2"] is not None else ""])
    write_sheet(ws, store.SCHEMA["계정과목"], acc_rows, [10, 7, 10, 20, 12, 20, 14, 14])
    report.append(("재정DB", "계정과목", len(acc_rows)))
    wb.save(os.path.join(out, "재정DB.xlsx"))

    # ---------- 5. 거래내역 ----------
    g2 = {1: "개인", 2: "기타", 3: "일반"}
    total_in = total_out = total_n = 0
    for yno in ynos:
        wb = Workbook()
        ws = wb.active
        ws.title = "거래"
        rows = []
        seq = 0
        for r in sorted(trans[yno], key=lambda x: (d(x["P_DATE"]) or date(1900, 1, 1))):
            seq += 1
            b = (s(r["BIGO"]).split("/") + ["", "", ""])[:3]
            amt = (r["AMT1"] or 0) if r["GUBUN"] == 1 else (r["AMT2"] or 0)
            total_in += r["AMT1"] or 0
            total_out += r["AMT2"] or 0
            rows.append([seq, d(r["P_DATE"]), "수입" if r["GUBUN"] == 1 else "지출",
                         g2.get(r["GUBUN2"], "일반"), s(r["MNO"]), b[0], b[1], b[2],
                         s(r["CONT"]), s(r["CODE"]), amt, ""])
        total_n += len(rows)
        write_sheet(ws, store.SCHEMA["거래"], rows, [7, 11, 6, 6, 9, 16, 9, 16, 30, 9, 13, 14])
        for i in range(2, len(rows) + 2):
            ws.cell(row=i, column=11).number_format = "#,##0"
        wb.save(os.path.join(out, "거래내역", f"거래_{yno}.xlsx"))
    report.append(("거래내역", f"{len(ynos)}개 장부", total_n))

    # ---------- 6. 비품DB ----------
    bip = dbf_rows(_find_file(src, "BIPUM.DBF"))
    wb = Workbook()
    ws = wb.active
    ws.title = "비품"
    rows = [[s(r["CODE"]), s(r["PUMMOK"]), d(r["GUIP"]), r["AMT"], s(r["GIJUNG"]), s(r["SHOP"]), s(r["BIGO"])]
            for r in sorted(bip, key=lambda x: s(x["CODE"]))]
    write_sheet(ws, store.SCHEMA["비품"], rows, [10, 30, 11, 12, 14, 40, 30])
    wb.save(os.path.join(out, "비품DB.xlsx"))
    report.append(("비품DB", "비품", len(rows)))

    return report, total_n, total_in, total_out


def import_backup(archive_path):
    """백업 파일을 가져와 데이터 폴더를 교체한다. 요약 dict 반환."""
    tmp = tempfile.mkdtemp(prefix="sc2000_import_")
    try:
        tool = extract_archive(archive_path, tmp)
        src = _locate_data_dir(tmp)
        if not src:
            raise RuntimeError("SC2000 백업이 아닙니다 (MON_YEAR.DBF / MN*.DBF를 찾을 수 없음)")
        # 원본 DBF 기준 합계 (검증용)
        from dbfread import DBF
        src_n = src_in = src_out = 0
        for f in _glob_ci(src, "MN*.DBF"):
            for r in DBF(f, encoding=ENC, char_decode_errors="replace",
                         ignore_missing_memofile=True):
                src_n += 1
                src_in += r["AMT1"] or 0
                src_out += r["AMT2"] or 0
        # 기존 데이터 백업
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        prev = ""
        if os.path.exists(DATA_DIR) and os.listdir(DATA_DIR):
            prev = os.path.join(BACKUP_DIR, f"가져오기전백업_{ts}.zip")
            with zipfile.ZipFile(prev, "w", zipfile.ZIP_DEFLATED) as z:
                for root, _, files in os.walk(DATA_DIR):
                    for f in files:
                        if f.endswith(".xlsx") and not f.startswith("~$"):
                            full = os.path.join(root, f)
                            z.write(full, os.path.relpath(full, DATA_DIR))
        # 새 데이터 생성 (임시 폴더에 만든 뒤 교체)
        new_data = tempfile.mkdtemp(prefix="church_newdata_")
        report, n, tin, tout = migrate(src, new_data)
        if (n, tin, tout) != (src_n, src_in, src_out):
            raise RuntimeError(f"변환 검증 실패: 원본 {src_n}건({src_in:,}/{src_out:,}) ≠ 변환 {n}건({tin:,}/{tout:,})")
        # 교체
        STORE.flush_all()
        old = DATA_DIR + "_old"
        if os.path.exists(old):
            shutil.rmtree(old, ignore_errors=True)
        if os.path.exists(DATA_DIR):
            os.rename(DATA_DIR, old)
        shutil.move(new_data, DATA_DIR)
        shutil.rmtree(old, ignore_errors=True)
        STORE.reload()
        return {"도구": tool, "요약": [{"파일": f, "시트": sh, "건수": c} for f, sh, c in report],
                "거래건수": n, "수입합계": tin, "지출합계": tout, "이전백업": os.path.basename(prev)}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
# EOF-importer
