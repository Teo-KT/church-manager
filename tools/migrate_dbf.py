# -*- coding: utf-8 -*-
"""
SC2000 DBF -> 엑셀 DB 마이그레이션 스크립트
사용법: python migrate_dbf.py <DBF폴더> <데이터출력폴더>
"""
import sys, os, re, glob
from collections import Counter
from datetime import date
from dbfread import DBF
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

ENC = "cp949"

HEADER_FILL = PatternFill("solid", fgColor="1F3A5F")
HEADER_FONT = Font(name="맑은 고딕", size=10, bold=True, color="FFFFFF")


def dbf(path):
    if not os.path.exists(path):
        return []
    return list(DBF(path, encoding=ENC, char_decode_errors="replace"))


def s(v):
    if v is None:
        return ""
    if isinstance(v, str):
        return v.strip()
    return v


def d(v):
    return v if isinstance(v, date) else None


def sex_txt(v):
    return {1: "남", 2: "여"}.get(v, "")


def yangum_txt(v):
    return {1: "양", 2: "음"}.get(v, "")


def _jd(*parts):
    return "".join(parts)


# SC2000 설치본 SET.DBF 제작사 견본값(교회 자료 아님)
VENDOR_JUNK = {
    _jd("수원 권선구 ", "매산로2가 8-2"),
    _jd("02)704", "-2234"),
    _jd("704-", "2234"),
    _jd("원", "일연"),
    "실장",
    _jd("피엘", "소프트"),
}


def _clean_vendor(v):
    if v is None:
        return ""
    return "" if str(v).strip() in VENDOR_JUNK else v


def write_sheet(ws, headers, rows, widths=None, freeze="A2"):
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
    ws.freeze_panes = freeze
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}1"


def main(src, out):
    os.makedirs(out, exist_ok=True)
    os.makedirs(os.path.join(out, "거래내역"), exist_ok=True)
    report = []

    # ---------- 1. 설정DB ----------
    set_rows = dbf(os.path.join(src, "SET.DBF"))
    st = set_rows[0] if set_rows else {}
    saints = dbf(os.path.join(src, "SAINT.DBF"))
    church = ""
    pastor = ""
    for r in saints:
        if s(r.get("POSITION")) == "담임목사":
            church = s(r.get("COM"))
            pastor = s(r.get("NAME"))
            break
    wb = Workbook()
    ws = wb.active
    ws.title = "교회정보"
    info = [
        ("교회명", church or "교회명을 입력하세요"),
        ("담임목사", pastor),
        ("주소", _clean_vendor(s(st.get("ADDRESS")))),
        ("전화", _clean_vendor((s(st.get("DDD")) + ")" + s(st.get("TEL"))) if s(st.get("TEL")) else "")),
        ("고유번호", ""),
        ("집례자", _clean_vendor(s(st.get("JIPRAE")))),
        ("직위", _clean_vendor(s(st.get("JIKWHI")))),
        ("교구명칭", s(st.get("DATA1")) or "교구"),
        ("구역명칭", s(st.get("DATA2")) or "구역"),
        ("세례명칭", s(st.get("DATA3")) or "세례"),
        ("비밀번호", ""),
        ("기부금단체유형", "종교단체"),
        ("기부금코드", "41"),
    ]
    write_sheet(ws, ["항목", "값"], info, [16, 50])
    PAGE_NAMES = {1: "기관", 2: "봉사부서", 3: "교육훈련기관", 4: "예배", 5: "직분",
                  6: "신급", 7: "학력", 8: "직업", 9: "가족관계", 10: "본적"}
    codes = dbf(os.path.join(src, "CODE.DBF"))
    rows = []
    for r in sorted(codes, key=lambda x: ((x["PAGE"] or 0), (x["CODE"] or 0))):
        rows.append([r["PAGE"], PAGE_NAMES.get(r["PAGE"], ""), r["CODE"], s(r["CONT"]),
                     s(r.get("GUBUNCONT")), s(r.get("BIGO"))])
    ws = wb.create_sheet("기초코드")
    write_sheet(ws, ["분류번호", "분류명", "코드", "내용", "구분내용", "비고"], rows,
                [10, 14, 8, 24, 14, 20])
    wb.save(os.path.join(out, "설정DB.xlsx"))
    report.append(("설정DB", "기초코드", len(rows)))

    # ---------- 2. 교적DB ----------
    wb = Workbook()
    headers = ["교인번호", "성명", "가족번호", "가족관계", "재적구분", "구역번호", "등록일", "인도자",
               "성별", "양음", "생일", "실제생일", "결혼기념일", "본적", "휴대폰", "이메일",
               "주소", "우편번호", "자택전화", "직장명", "직장전화", "직장주소", "직장우편번호",
               "직책", "직업", "전공", "학력", "출신학교",
               "직분", "임직일", "임직자", "신급", "신급일", "신급자",
               "소속기관", "소속일", "기관직책", "기관직책임명일",
               "봉사부서1", "부서직책1", "부서임명일1", "부서직책임명일1",
               "봉사부서2", "부서직책2", "부서임명일2", "부서직책임명일2",
               "봉사부서3", "부서직책3", "부서임명일3", "부서직책임명일3",
               "교육과정1", "년차1", "입학일1", "졸업일1",
               "교육과정2", "년차2", "입학일2", "졸업일2",
               "교육과정3", "년차3", "입학일3", "졸업일3",
               "차량종류", "차량번호", "차량색상", "전출일", "사망일", "사진경로", "메모",
               "사용자1", "사용자2", "사용자3"]
    gubun_txt = {1: "등록교인", 2: "새신자", 3: "전도대상", 4: "타교회",
                 5: "불출석", 6: "비등록", 7: "전출자", 8: "사망자"}
    rows = []
    for r in sorted(saints, key=lambda x: s(x["CODE"])):
        rows.append([
            s(r["CODE"]), s(r["NAME"]), s(r["CODE"])[:4], s(r["RELATION"]),
            gubun_txt.get(r["GUBUN"], s(r["GUBUN"])), s(r["ANO"]), d(r["R_DATE"]), s(r["LEADER"]),
            sex_txt(r["SEX"]), yangum_txt(r["YANGUM"]), d(r["BIRTHDAY"]), d(r["REAL_BIR"]),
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

    fams = dbf(os.path.join(src, "FAMILY.DBF"))
    rows = [[s(r["FCODE"]), s(r["FNAME"]), r["MEMBER"], s(r["SAJIN"]), s(r.get("GAJOK"))]
            for r in sorted(fams, key=lambda x: s(x["FCODE"]))]
    write_sheet(wb.create_sheet("가족"), ["가족번호", "대표성도", "가족수", "사진경로", "가족사항"],
                rows, [10, 12, 8, 40, 40])
    report.append(("교적DB", "가족", len(rows)))

    areas = dbf(os.path.join(src, "AREA.DBF"))
    rows = [[s(r["ANO"]), s(r["AREA1"]), s(r["AREA2"]), s(r["AREA3"]), r["TOT"]]
            for r in sorted(areas, key=lambda x: s(x["ANO"]))]
    write_sheet(wb.create_sheet("구역"), ["구역번호", "교구", "구역", "구역명", "인원"],
                rows, [10, 14, 14, 14, 8])
    report.append(("교적DB", "구역", len(rows)))

    bunga = dbf(os.path.join(src, "BUNGA.DBF"))
    rows = [[d(r["P_DATE"]), s(r["CODE"]), s(r["NAME"]), s(r["FNAME"]), s(r["NCODE"]), s(r["BIGO"])]
            for r in bunga]
    write_sheet(wb.create_sheet("분가"), ["분가일", "기존교인번호", "성명", "기존대표성도", "새교인번호", "비고"],
                rows, [11, 11, 10, 12, 11, 30])
    report.append(("교적DB", "분가", len(rows)))

    sim = dbf(os.path.join(src, "SIMBANG.DBF"))
    rows = [[d(r["P_DATE"]), s(r["CODE"]), s(r["TITLE"]), s(r["WORSHIP"]), s(r["BIGO"])] for r in sim]
    write_sheet(wb.create_sheet("심방"), ["심방일", "교인번호", "제목", "예배내용", "비고"],
                rows, [11, 10, 30, 50, 40])
    report.append(("교적DB", "심방", len(rows)))

    hist = dbf(os.path.join(src, "HISTORY.DBF"))
    hist_gubun = {1: "구역변경", 2: "학력변경", 3: "신급변경", 4: "직분임명",
                  5: "기관임명", 6: "봉사부서임명", 7: "교육훈련기관임명"}
    rows = [[d(r["P_DATE"]), s(r["CODE"]), hist_gubun.get(r["GUBUN"], s(r["GUBUN"])), s(r["CONT"]), s(r["BIGO"])]
            for r in sorted(hist, key=lambda x: (d(x["P_DATE"]) or date(1900, 1, 1)))]
    write_sheet(wb.create_sheet("이력"), ["일자", "교인번호", "구분", "내용", "비고"],
                rows, [11, 10, 14, 30, 40])
    report.append(("교적DB", "이력", len(rows)))
    print("HISTORY GUBUN 분포:", dict(Counter(r["GUBUN"] for r in hist)))

    pray = dbf(os.path.join(src, "PRAY.DBF"))
    rows = [[d(r["P_DATE"]), s(r["CODE"]), s(r["TITLE"]), s(r["WORSHIP"]), s(r["BIGO"])] for r in pray]
    write_sheet(wb.create_sheet("기도"), ["일자", "교인번호", "제목", "내용", "비고"],
                rows, [11, 10, 30, 50, 40])
    report.append(("교적DB", "기도", len(rows)))

    work = dbf(os.path.join(src, "WORK_SC.DBF"))
    rows = [[d(r["P_DATE"]), s(r["CONT"]), s(r["BIGO0"]), s(r["BIGO"]), r.get("ORD") or 0] for r in work]
    write_sheet(wb.create_sheet("행사연혁"), ["일자", "내용", "요약", "상세", "순서"],
                rows, [11, 40, 30, 40, 8])
    report.append(("교적DB", "행사연혁", len(rows)))
    wb.save(os.path.join(out, "교적DB.xlsx"))

    # ---------- 3. 출결DB ----------
    chul = dbf(os.path.join(src, "CHUL.DBF"))
    name_by_code = {s(r["CODE"]): s(r["NAME"]) for r in saints}
    wb = Workbook()
    ws = wb.active
    ws.title = "출결"
    headers = ["교인번호", "성명", "연도"] + [f"주{i}" for i in range(1, 54)] + ["출석계"]
    rows = []
    for r in sorted(chul, key=lambda x: (x["YEAR"] or 0, s(x["CODE"]))):
        code = s(r["CODE"])
        marks = ["1" if s(r[f"A{i}"]) else "" for i in range(1, 54)]
        tot = sum(1 for m in marks if m)
        rows.append([code, name_by_code.get(code, ""), r["YEAR"]] + marks + [tot])
    write_sheet(ws, headers, rows, [9, 10, 7] + [4] * 53 + [7])
    wb.save(os.path.join(out, "출결DB.xlsx"))
    report.append(("출결DB", "출결", len(rows)))

    # ---------- 4. 재정DB ----------
    mnfiles = sorted(glob.glob(os.path.join(src, "MN*.DBF")))
    mcfiles = sorted(glob.glob(os.path.join(src, "MC*.DBF")))
    ynos = sorted({m.group(2) for f in mnfiles + mcfiles
                   for m in [re.search(r"(MN|MC)(\d{6})\.DBF$", os.path.basename(f), re.I)] if m})
    monyear = {s(r["YNO"]): r for r in dbf(os.path.join(src, "MON_YEAR.DBF"))}

    accounts = {yno: dbf(os.path.join(src, f"MC{yno}.DBF")) for yno in ynos}
    trans = {yno: dbf(os.path.join(src, f"MN{yno}.DBF")) for yno in ynos}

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
            title = s(my["TITLE"])
            sdate, fdate = d(my["S_DATE"]), d(my["F_DATE"])
            inlvl, outlvl = my["IN"] or 3, my["OUT"] or 3
            bigo = ""
        else:
            gwan = dominant_gwan(yno)
            if seq == "01":
                title = f"{year}년도 예산"
            elif gwan:
                title = f"{year}년도 {gwan}"
            else:
                title = f"{year}년도 장부{int(seq)}"
            dates = [d(r["P_DATE"]) for r in trans.get(yno, []) if d(r["P_DATE"])]
            sdate = min(min(dates) if dates else date(int(year), 1, 1), date(int(year), 1, 1))
            fdate = max(max(dates) if dates else date(int(year), 12, 31), date(int(year), 12, 31))
            inlvl, outlvl = 3, 3
            bigo = "구버전에서 자동복원"
        book_rows.append([yno, year, title, sdate, fdate, inlvl, outlvl, bigo])
    write_sheet(ws, ["장부번호", "연도", "장부명", "시작일", "종료일", "수입표시레벨", "지출표시레벨", "비고"],
                book_rows, [10, 8, 26, 11, 11, 12, 12, 20])
    report.append(("재정DB", "장부", len(book_rows)))

    ws = wb.create_sheet("계정과목")
    acc_rows = []
    for yno in ynos:
        for r in sorted(accounts[yno], key=lambda x: (x["GUBUN"] or 0, s(x["MNO"]))):
            acc_rows.append([yno, "수입" if r["GUBUN"] == 1 else "지출", s(r["MNO"]),
                             s(r["MONEY1"]), s(r["MONEY2"]), s(r["MONEY3"]),
                             r["AMT"] if r["AMT"] is not None else "",
                             r["AMT2"] if r["AMT2"] is not None else ""])
    write_sheet(ws, ["장부번호", "구분", "계정코드", "관", "항", "목", "예산액", "참고액"],
                acc_rows, [10, 7, 10, 20, 12, 20, 14, 14])
    report.append(("재정DB", "계정과목", len(acc_rows)))
    wb.save(os.path.join(out, "재정DB.xlsx"))

    # ---------- 5. 거래내역 ----------
    g2 = {1: "개인", 2: "기타", 3: "일반"}
    verify = []
    for yno in ynos:
        wb = Workbook()
        ws = wb.active
        ws.title = "거래"
        rows = []
        seq = 0
        src_in = src_out = 0
        for r in sorted(trans[yno], key=lambda x: (d(x["P_DATE"]) or date(1900, 1, 1))):
            seq += 1
            b = (s(r["BIGO"]).split("/") + ["", "", ""])[:3]
            gubun = "수입" if r["GUBUN"] == 1 else "지출"
            amt = (r["AMT1"] or 0) if r["GUBUN"] == 1 else (r["AMT2"] or 0)
            src_in += r["AMT1"] or 0
            src_out += r["AMT2"] or 0
            rows.append([seq, d(r["P_DATE"]), gubun, g2.get(r["GUBUN2"], "일반"), s(r["MNO"]),
                         b[0], b[1], b[2], s(r["CONT"]), s(r["CODE"]), amt, ""])
        write_sheet(ws, ["번호", "날짜", "구분", "유형", "계정코드", "관", "항", "목", "내역",
                         "교인번호", "금액", "비고"],
                    rows, [7, 11, 6, 6, 9, 16, 9, 16, 30, 9, 13, 14])
        for i in range(2, len(rows) + 2):
            ws.cell(row=i, column=11).number_format = "#,##0"
        wb.save(os.path.join(out, "거래내역", f"거래_{yno}.xlsx"))
        verify.append((yno, len(rows), src_in, src_out))
    report.append(("거래내역", f"{len(ynos)}개 장부", sum(v[1] for v in verify)))

    # ---------- 6. 비품DB ----------
    bip = dbf(os.path.join(src, "BIPUM.DBF"))
    wb = Workbook()
    ws = wb.active
    ws.title = "비품"
    rows = [[s(r["CODE"]), s(r["PUMMOK"]), d(r["GUIP"]), r["AMT"], s(r["GIJUNG"]), s(r["SHOP"]), s(r["BIGO"])]
            for r in sorted(bip, key=lambda x: s(x["CODE"]))]
    write_sheet(ws, ["비품코드", "품목", "구입일", "금액", "기증자", "구입처", "비고"],
                rows, [10, 30, 11, 12, 14, 40, 30])
    wb.save(os.path.join(out, "비품DB.xlsx"))
    report.append(("비품DB", "비품", len(rows)))

    print("\n=== 마이그레이션 결과 ===")
    for f, sheet, n in report:
        print(f"  {f:<8} {sheet:<10} {n:>7,}건")
    total_in = sum(v[2] for v in verify)
    total_out = sum(v[3] for v in verify)
    print(f"\n  거래 총 수입 {total_in:,}원 / 총 지출 {total_out:,}원")
    return verify


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
