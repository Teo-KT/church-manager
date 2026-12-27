# -*- coding: utf-8 -*-
"""SC2000 백업(rar/zip) 가져오기: 압축 해제 → DBF 읽기 → 엑셀 DB 생성 → 다시 읽어 대조 → 교체"""
import os, re, glob, shutil, stat, zipfile, tempfile, subprocess
from collections import Counter, defaultdict
from datetime import date, datetime

import store
import util
from store import STORE, DATA_DIR, BACKUP_DIR, BASE, SCHEMA, new_id

ENC = "cp949"


# ================= 압축 해제 =================
def _find_tool():
    """RAR을 풀 수 있는 프로그램 탐색 (동봉된 UnRAR.exe 최우선)"""
    candidates = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "bin", "UnRAR.exe")]
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                 os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")):
        candidates += [os.path.join(base, "WinRAR", "UnRAR.exe"),
                       os.path.join(base, "WinRAR", "Rar.exe"),
                       os.path.join(base, "7-Zip", "7z.exe")]
    for name in ("unrar", "rar", "7z", "unar", "bsdtar"):
        p = shutil.which(name)
        if p:
            candidates.append(p)
    seen, out = set(), []
    for c in candidates:
        if c and os.path.exists(c) and os.path.normcase(c) not in seen:
            seen.add(os.path.normcase(c))
            out.append(c)
    return out


def extract_archive(path, dest):
    """zip/rar 압축을 dest에 푼다. 실패 시 RuntimeError."""
    low = path.lower()
    if low.endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            for n in z.namelist():
                target = os.path.normpath(os.path.join(dest, n))
                if not target.startswith(os.path.normpath(dest)):
                    raise RuntimeError("압축 파일 안에 올바르지 않은 경로가 있습니다.")
            z.extractall(dest)
        return "zip"
    if not low.endswith(".rar"):
        raise RuntimeError("zip 또는 rar 파일만 가져올 수 있습니다.")
    flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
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
                cmd = [tool, "x", "-y", "-inul", path, dest + os.sep]
            r = subprocess.run(cmd, capture_output=True, timeout=900, creationflags=flags)
            if r.returncode == 0:
                return os.path.basename(tool)
        except Exception:
            continue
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
        "RAR 해제에 실패했습니다. program\\bin\\UnRAR.exe 파일이 있는지 확인하고, "
        "백신이 차단했다면 허용해 주세요. (대안: 백업을 zip으로 다시 압축해서 가져오기)")


def _glob_ci(folder, pattern):
    seen = {}
    for f in glob.glob(os.path.join(folder, pattern)) + glob.glob(os.path.join(folder, pattern.lower())):
        seen[os.path.normcase(f)] = f
    return sorted(seen.values())


def locate_data_dir(root):
    """SAINT.DBF / MON_YEAR.DBF / MN*.DBF 가 있는 폴더 탐색"""
    best = None
    for cur, _, files in os.walk(root):
        up = {f.upper() for f in files}
        if "SAINT.DBF" in up and ("MON_YEAR.DBF" in up or any(re.match(r"MN\d{6}\.DBF", f) for f in up)):
            return cur
        if best is None and any(re.match(r"MN\d{6}\.DBF", f) for f in up):
            best = cur
    return best


_locate_data_dir = locate_data_dir


def drop_folder(folder):
    """임시 폴더 지우기 (SC2000 백업에는 읽기 전용 파일이 들어 있다)"""
    def again(fn, path, _):
        try:
            os.chmod(path, stat.S_IWRITE)
            fn(path)
        except OSError:
            pass
    shutil.rmtree(folder, onerror=again)


# ================= DBF 읽기 =================
def dbf_rows(path):
    if not path or not os.path.exists(path):
        return []
    from dbfread import DBF
    try:
        return list(DBF(path, encoding=ENC, char_decode_errors="replace"))
    except Exception:
        return list(DBF(path, encoding=ENC, char_decode_errors="replace", ignore_missing_memofile=True))


def _find_file(src, name):
    if not src or not os.path.isdir(src):
        return None
    for f in os.listdir(src):
        if f.upper() == name.upper():
            return os.path.join(src, f)
    return None


def s(v):
    if v is None:
        return ""
    if isinstance(v, str):
        return util.one_newline(v).strip()
    return v


def d(v):
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    return ""


def n(v):
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


# SC2000 설치본 SET.DBF에 남는 제작사 견본값(교회 자료 아님). 가져오기 때 해당 칸을 비움.
def _jd(*parts):
    return "".join(parts)


VENDOR_JUNK = {_jd("수원 권선구 ", "매산로2가 8-2"), _jd("02)704", "-2234"), _jd("704-", "2234"),
               _jd("원", "일연"), "실장", _jd("피엘", "소프트")}


def _clean_vendor(v):
    if v is None:
        return ""
    return "" if str(v).strip() in VENDOR_JUNK else v


def _prefer(kept, imported):
    k = _clean_vendor(kept)
    return k if k else _clean_vendor(imported)


PAGE_NAMES = {1: "기관", 2: "봉사부서", 3: "교육훈련기관", 4: "예배", 5: "직분",
              6: "신급", 7: "학력", 8: "직업", 9: "가족관계", 10: "본적"}
GUBUN_TXT = {1: "등록교인", 2: "새신자", 3: "전도대상", 4: "타교회",
             5: "불출석", 6: "비등록", 7: "전출자", 8: "사망자"}
HIST_GUBUN = {1: "구역변경", 2: "학력변경", 3: "신급변경", 4: "직분임명",
              5: "기관임명", 6: "봉사부서임명", 7: "교육훈련기관임명"}
BOOK_GUBUN = {1: "일반예산", 2: "목적헌금", 3: "건축헌금"}
DEFAULT_USERS = [
    {"아이디": "pastor", "비밀번호": "pastor", "권한": "마스터", "이름": "목회자", "메뉴권한": "", "변경필요": "1"},
    {"아이디": "income", "비밀번호": "income", "권한": "일반", "이름": "재정부",
     "메뉴권한": "dashboard,entry,ledger,accounts,books,finview,finstats,reports", "변경필요": "1"},
]


def _find_extra(name, roots):
    """SC2000 프로그램 폴더(기념일 등 고정 자료) 탐색"""
    for root in roots:
        if not root or not os.path.isdir(root):
            continue
        for cur, dirs, files in os.walk(root):
            for f in files:
                if f.upper() == name.upper():
                    return os.path.join(cur, f)
    return None


def income_kind(g2, code, cont):
    """수입의 유형. 원본에 표시가 없으면 교인번호와 이름으로 정한다"""
    return {1: "성도", 2: "무명", 3: "방문"}.get(g2) or ("성도" if code else ("무명" if not cont else "방문"))


def book_row(yno, my, trans):
    """장부 한 줄과 안내. my: MON_YEAR 줄(없으면 None), trans: [(날짜, 비고의 계정 경로)]"""
    year, seq = yno[:4], yno[4:]
    dates = [x for x, _ in trans if x]
    note = ""
    if my:
        title, sdate, fdate = s(my["TITLE"]), d(my["S_DATE"]), d(my["F_DATE"])
        gubun = BOOK_GUBUN.get(n(my["GUBUN"]), "일반예산")
        inlvl, outlvl, carry, bigo = n(my["IN"]) or 3, n(my["OUT"]) or 3, n(my["L_AMT"]), ""
    else:
        c = Counter(b.split("/")[0] for _, b in trans if b.split("/")[0])
        gwan = c.most_common(1)[0][0] if c else ""
        title = f"{year}년도 예산" if seq == "01" else (f"{year}년도 {gwan}" if gwan else f"{year}년도 장부{int(seq)}")
        gubun = "일반예산" if seq == "01" else "목적헌금"
        sdate, fdate, inlvl, outlvl, carry = "", "", 3, 3, 0
        bigo = "장부 정보가 원본에 없어 거래 내용으로 복원"
    y_start, y_end = f"{year}-01-01", f"{year}-12-31"
    if not sdate or not fdate or sdate[:4] != year and fdate[:4] != year:
        if sdate and fdate:
            note = f"장부 {yno} '{title}'의 기간({sdate}~{fdate})이 연도와 맞지 않아 {year}년으로 보정했습니다."
            bigo = (bigo + " / " if bigo else "") + f"원본 기간 {sdate}~{fdate}"
        sdate, fdate = y_start, y_end
    if dates:
        sdate, fdate = min(sdate, min(dates)), max(fdate, max(dates))
    return {"장부번호": yno, "연도": year, "장부명": title, "구분": gubun, "시작일": sdate, "종료일": fdate,
            "전년이월": carry or "", "수입표시레벨": inlvl, "지출표시레벨": outlvl, "비고": bigo}, note


def convert(src, keep=None, photo_dir=None, extra_roots=None, out=None):
    """SC2000 DBF 폴더(src)를 읽어 프로그램 자료로 바꾼다 (파일은 쓰지 않고, 사진만 out에 복사).

    keep: 유지할 기존 자료 {"교회정보": {...}, "사용자": [...], "영수증발급": [...], "기념일": [...]}
    반환: (시트별 자료, 장부별 거래, 안내, {yno: (건수, 수입, 지출)})
    """
    keep = keep or {}
    warnings = []
    data = {sh: [] for sh in SCHEMA if sh != "거래"}

    # ---------- 원본 읽기 ----------
    saints = dbf_rows(_find_file(src, "SAINT.DBF"))
    codes = dbf_rows(_find_file(src, "CODE.DBF"))
    set_rows = dbf_rows(_find_file(src, "SET.DBF"))
    st = set_rows[0] if set_rows else {}
    mn_files = _glob_ci(src, "MN*.DBF")
    mc_files = _glob_ci(src, "MC*.DBF")
    ynos = sorted({m.group(2) for f in mn_files + mc_files
                   for m in [re.search(r"(MN|MC)(\d{6})\.DBF$", os.path.basename(f), re.I)] if m})
    monyear = {s(r["YNO"]): r for r in dbf_rows(_find_file(src, "MON_YEAR.DBF"))}
    accounts = {y: dbf_rows(_find_file(src, f"MC{y}.DBF")) for y in ynos}
    trans = {y: dbf_rows(_find_file(src, f"MN{y}.DBF")) for y in ynos}
    live_codes = {s(r["CODE"]) for r in saints}

    # ---------- 1. 설정 ----------
    kinfo = keep.get("교회정보", {})
    pastor = church_from_pastor = ""
    for r in saints:
        if s(r.get("POSITION")) == "담임목사":
            pastor, church_from_pastor = s(r.get("NAME")), s(r.get("COM"))
            break
    if not pastor:
        pastor = next((s(r.get("NAME")) for r in saints if s(r.get("JIKBUN")) in ("목사", "담임목사")), "")
    tel = (s(st.get("DDD")) + ")" + s(st.get("TEL"))) if s(st.get("TEL")) else ""
    info = [
        ("교회명", kinfo.get("교회명") or _clean_vendor(s(st.get("USER"))) or church_from_pastor or "교회명을 입력하세요"),
        ("담임목사", kinfo.get("담임목사") or _clean_vendor(s(st.get("JIPRAE"))) or pastor),
        ("주소", _prefer(kinfo.get("주소", ""), s(st.get("ADDRESS")))),
        ("전화", _prefer(kinfo.get("전화", ""), tel)),
        ("고유번호", kinfo.get("고유번호", "")),
        ("집례자", _prefer(kinfo.get("집례자", ""), s(st.get("JIPRAE")))),
        ("직위", _prefer(kinfo.get("직위", ""), s(st.get("JIKWHI")))),
        ("교구명칭", kinfo.get("교구명칭") or s(st.get("DATA1")) or "교구"),
        ("구역명칭", kinfo.get("구역명칭") or s(st.get("DATA2")) or "구역"),
        ("세례명칭", kinfo.get("세례명칭") or s(st.get("DATA3")) or "세례"),
        ("기부금단체유형", kinfo.get("기부금단체유형") or "종교단체"),
        ("기부금코드", kinfo.get("기부금코드") or "41"),
    ]
    for k, v in kinfo.items():  # 그 밖에 사용자가 넣어둔 설정 유지
        if k not in dict(info):
            info.append((k, v))
    data["교회정보"] = [{"항목": k, "값": v} for k, v in info]

    wno_name = {}
    for r in sorted(codes, key=lambda x: (n(x["PAGE"]), n(x["CODE"]))):
        page = n(r["PAGE"])
        data["기초코드"].append({"분류번호": page, "분류명": PAGE_NAMES.get(page, ""), "코드": n(r["CODE"]),
                              "내용": s(r["CONT"]), "구분": n(r.get("GUBUN")),
                              "구분내용": s(r.get("GUBUNCONT")), "비고": s(r.get("BIGO"))})
        if page == 4 and s(r.get("WNO")):
            wno_name[s(r["WNO"])] = s(r["CONT"])
    data["사용자"] = keep.get("사용자") or [dict(u) for u in DEFAULT_USERS]
    data["영수증발급"] = keep.get("영수증발급", [])

    ginum = dbf_rows(_find_file(src, "GINUM.DBF") or _find_extra("GINUM.DBF", extra_roots or []))
    if ginum:
        data["기념일"] = [{"이름": s(r.get("NAME")), "양음": "음" if n(r.get("YANGUM")) == 2 else "양",
                         "월": n(r.get("MONTH")), "일": n(r.get("DAY")),
                         "공휴일": "1" if r.get("HOLIDAY") else "", "비고": ""}
                        for r in ginum if s(r.get("NAME"))]
    else:
        data["기념일"] = keep.get("기념일", [])

    # ---------- 2. 교적 ----------
    sex_map = {1: "남", 2: "여"}
    yang_map = {1: "양", 2: "음"}
    group_names = {s(a["MONEY3"]) for y in ynos for a in accounts[y]} | \
                  {s(c["CONT"]) for c in codes if n(c["PAGE"]) in (1, 2, 4)}
    group_names.discard("")
    photo_src = photo_dir if photo_dir and os.path.isdir(photo_dir) else None
    photo_out = os.path.join(out, "사진") if out else None
    photo_missing = 0
    groups_found = []
    for r in sorted(saints, key=lambda x: s(x["CODE"])):
        m = store.blank("교인")
        m.update({
            "교인번호": s(r["CODE"]), "성명": s(r["NAME"]), "가족번호": s(r["CODE"])[:4],
            "가족관계": s(r["RELATION"]), "재적구분": GUBUN_TXT.get(r["GUBUN"], s(r["GUBUN"])),
            "구역번호": s(r["ANO"]), "등록일": d(r["R_DATE"]), "인도자": s(r["LEADER"]),
            "성별": sex_map.get(r["SEX"], ""), "양음": yang_map.get(r["YANGUM"], ""),
            "생일": d(r["BIRTHDAY"]), "실제생일": d(r["REAL_BIR"]), "결혼기념일": d(r["MARRY"]),
            "본적": s(r["BONJUK"]), "휴대폰": s(r["HAND"]), "이메일": s(r["EMAIL"]),
            "주소": s(r["ADDRESS"]), "우편번호": s(r["POSTNO"]), "자택전화": s(r["TELEPHONE"]),
            "직장명": s(r["COM"]), "직장전화": s(r["TEL2"]), "직장주소": s(r["ADDRESS2"]),
            "직장우편번호": s(r["POSTNO2"]), "직책": s(r["POSITION"]), "직업": s(r["JOB"]),
            "전공": s(r["SKILL"]), "학력": s(r["SCHOOL"]), "출신학교": s(r["SCHNAME"]),
            "직분": s(r["JIKBUN"]), "임직일": d(r["JIKDATE"]), "임직자": s(r["JIKMAN"]),
            "신급": s(r["SINGUB"]), "신급일": d(r["SINDATE"]), "신급자": s(r["SINMAN"]),
            "소속기관": s(r["GIKWAN"]), "소속일": d(r["GK_DATE"]), "기관직책": s(r["GK_JIK"]),
            "기관직책임명일": d(r["GK_JDATE"]),
            "차량종류": s(r["CAR"]), "차량번호": s(r["CARNO"]), "차량색상": s(r["CARCOLOR"]),
            "전출일": d(r["OUTDATE"]), "사망일": d(r["DEADDATE"]), "메모": s(r.get("BIGO")),
            "사용자1": s(r["USER1"]), "사용자2": s(r["USER2"]), "사용자3": s(r["USER3"]),
        })
        for i in (1, 2, 3):
            m[f"봉사부서{i}"] = s(r[f"BUSU{i}"])
            m[f"부서직책{i}"] = s(r[f"BU_JIK{i}"])
            m[f"부서임명일{i}"] = d(r[f"BU_DATE{i}"])
            m[f"부서직책임명일{i}"] = d(r[f"BU_JDATE{i}"])
            m[f"교육과정{i}"] = s(r[f"ED{i}"])
            m[f"년차{i}"] = s(r[f"EDYEAR{i}"])
            m[f"입학일{i}"] = d(r[f"EDSDATE{i}"])
            m[f"졸업일{i}"] = d(r[f"EDFDATE{i}"])
        # 헌금 집계용 단체(예: 유초등부, 주일대예배)를 사람과 구분
        if m["성명"] in group_names and not m["생일"] and not m["휴대폰"] and not m["자택전화"]:
            m["재적구분"] = "단체"
            groups_found.append(m["성명"])
        # 사진
        pic = s(r["SAJIN"])
        if pic:
            base = os.path.basename(pic.replace("\\", "/"))
            cand = [os.path.join(photo_src, base)] if photo_src else []
            cand.append(pic)
            hit = next((c for c in cand if c and os.path.isfile(c)), None)
            if hit and photo_out:
                os.makedirs(photo_out, exist_ok=True)
                shutil.copy2(hit, os.path.join(photo_out, base))
                m["사진경로"] = "사진/" + base
            else:
                m["사진경로"] = pic
                photo_missing += 1
        data["교인"].append(m)

    # 삭제된 교인 중 헌금 기록에 이름이 남은 사람은 '과거교인'으로 복원 (헌금·영수증 연결 유지)
    names_by_code = defaultdict(Counter)
    for y in ynos:
        for r in trans[y]:
            c = s(r["CODE"])
            if c and c not in live_codes and s(r["CONT"]):
                names_by_code[c][s(r["CONT"])] += 1
    for c in sorted(names_by_code):
        m = store.blank("교인")
        m.update({"교인번호": c, "성명": names_by_code[c].most_common(1)[0][0], "가족번호": c[:4],
                  "재적구분": "과거교인", "메모": "SC2000 가져오기: 원본에서 삭제된 교인 (헌금 기록의 성명으로 복원)"})
        data["교인"].append(m)
    all_codes = {m["교인번호"] for m in data["교인"]}
    if names_by_code:
        warnings.append(f"원본에서 삭제된 교인 {len(names_by_code)}명을 헌금 기록의 이름으로 '과거교인'에 복원했습니다 "
                        f"(교인관리 목록의 '과거교인' 필터에서 확인).")
    if groups_found:
        warnings.append(f"헌금 집계용 단체로 보이는 {len(groups_found)}건을 '단체'로 분류했습니다: "
                        + ", ".join(groups_found[:10]) + (" …" if len(groups_found) > 10 else ""))
    if photo_missing:
        warnings.append(f"사진 {photo_missing}장의 파일을 찾지 못했습니다(원본 경로가 이 PC에 없음). "
                        f"사진 폴더를 지정해 다시 가져오거나 교인 화면에서 사진을 등록하세요.")

    fams = dbf_rows(_find_file(src, "FAMILY.DBF"))
    data["가족"] = [{"가족번호": s(r["FCODE"]), "대표성도": s(r["FNAME"]), "가족수": n(r["MEMBER"]),
                   "사진경로": s(r["SAJIN"]), "가족사항": s(r.get("GAJOK"))}
                  for r in sorted(fams, key=lambda x: s(x["FCODE"]))]

    areas = dbf_rows(_find_file(src, "AREA.DBF"))
    data["구역"] = [{"구역번호": s(r["ANO"]), "교구": s(r["AREA1"]), "구역": s(r["AREA2"]),
                   "구역명": s(r["AREA3"]), "인원": n(r["TOT"])}
                  for r in sorted(areas, key=lambda x: s(x["ANO"]))]
    area_set = {a["구역번호"] for a in data["구역"]}
    no_area = [m for m in data["교인"] if store.is_active(m) and m["구역번호"] not in area_set]
    if no_area:
        warnings.append(f"구역이 지정되지 않은 활동 교인이 {len(no_area)}명 있습니다 (교인관리에서 구역 지정 권장).")

    data["분가"] = [{"분가일": d(r["P_DATE"]), "기존교인번호": s(r["CODE"]), "성명": s(r["NAME"]),
                   "기존대표성도": s(r["FNAME"]), "새교인번호": s(r["NCODE"]), "비고": s(r["BIGO"])}
                  for r in dbf_rows(_find_file(src, "BUNGA.DBF"))]
    data["심방"] = [{"심방일": d(r["P_DATE"]), "교인번호": s(r["CODE"]), "제목": s(r["TITLE"]),
                   "예배내용": s(r["WORSHIP"]), "비고": s(r["BIGO"])}
                  for r in sorted(dbf_rows(_find_file(src, "SIMBANG.DBF")), key=lambda x: d(x["P_DATE"]))]
    data["이력"] = [{"일자": d(r["P_DATE"]), "교인번호": s(r["CODE"]),
                   "구분": HIST_GUBUN.get(r["GUBUN"], s(r["GUBUN"])), "내용": s(r["CONT"]), "비고": s(r["BIGO"])}
                  for r in sorted(dbf_rows(_find_file(src, "HISTORY.DBF")), key=lambda x: d(x["P_DATE"]))]
    data["기도"] = [{"일자": d(r["P_DATE"]), "교인번호": s(r["CODE"]), "제목": s(r["TITLE"]),
                   "내용": s(r["WORSHIP"]), "비고": s(r["BIGO"])}
                  for r in sorted(dbf_rows(_find_file(src, "PRAY.DBF")), key=lambda x: d(x["P_DATE"]))]
    data["행사연혁"] = [{"일자": d(r["P_DATE"]), "내용": s(r["CONT"]), "요약": s(r["BIGO0"]),
                     "상세": s(r["BIGO"]), "순서": n(r.get("ORD"))}
                    for r in dbf_rows(_find_file(src, "WORK_SC.DBF"))]
    for r in dbf_rows(_find_file(src, "WEEK.DBF")):
        if s(r.get("BIGO")):
            data["행사연혁"].append({"일자": d(r["P_DATE"]), "내용": "주간 메모", "요약": "",
                                 "상세": s(r["BIGO"]), "순서": 0})
    orphan = sum(1 for sh in ("심방", "이력", "기도") for r in data[sh]
                 if r["교인번호"] and r["교인번호"] not in all_codes)
    if orphan:
        warnings.append(f"심방·이력·기도 중 {orphan}건은 원본에서 삭제된 교인의 기록입니다 "
                        f"('삭제된 교인'으로 표시되며 내용은 보존됩니다).")

    # ---------- 3. 출결 (교인 × 연도 × 모임) ----------
    chul = dbf_rows(_find_file(src, "CHUL.DBF"))
    name_by_code = {m["교인번호"]: m["성명"] for m in data["교인"]}
    merged = {}
    unknown_wno = Counter()
    for r in chul:
        code, year = s(r["CODE"]), n(r["YEAR"])
        wno = s(r.get("WNO"))
        meet = wno_name.get(wno)
        if not meet:
            unknown_wno[wno] += 1
            meet = "기타모임"
        key = (code, year, meet)
        row = merged.get(key)
        if row is None:
            row = {"교인번호": code, "성명": name_by_code.get(code, ""), "연도": year, "모임": meet}
            for i in range(1, 54):
                row[f"주{i}"] = ""
            merged[key] = row
        for i in range(1, 54):
            if s(r.get(f"A{i}")):
                row[f"주{i}"] = "1"
    for row in merged.values():
        row["출석계"] = sum(1 for i in range(1, 54) if row[f"주{i}"])
    data["출결"] = sorted(merged.values(), key=lambda x: (x["연도"], x["모임"], x["교인번호"]))
    if unknown_wno:
        warnings.append(f"출결 {sum(unknown_wno.values())}건은 예배 코드를 찾지 못해 '기타모임'으로 넣었습니다.")

    # ---------- 4. 재정 ----------
    expected = {}
    trans_out = {}
    neg = 0
    dropped = []
    for yno in ynos:
        rows_t = trans.get(yno, [])
        book, note = book_row(yno, monyear.get(yno), [(d(r["P_DATE"]), s(r["BIGO"])) for r in rows_t])
        data["장부"].append(book)
        if note:
            warnings.append(note)
        for r in sorted(accounts.get(yno, []), key=lambda x: (n(x["GUBUN"]), s(x["MNO"]))):
            mok = s(r["MONEY3"])
            if s(r.get("MONEY4")):
                mok = f"{mok} {s(r['MONEY4'])}".strip()
            data["계정과목"].append({"장부번호": yno, "구분": "수입" if n(r["GUBUN"]) == 1 else "지출",
                                  "계정코드": s(r["MNO"]), "관": s(r["MONEY1"]), "항": s(r["MONEY2"]),
                                  "목": mok, "예산액": r["AMT"] if r["AMT"] is not None else "",
                                  "참고액": r["AMT2"] if r["AMT2"] is not None else ""})
        out_rows = []
        e_in = e_out = 0
        for r in sorted(rows_t, key=lambda x: d(x["P_DATE"])):
            is_in = n(r["GUBUN"]) == 1
            a1, a2 = n(r["AMT1"]), n(r["AMT2"])
            amt = a1 if is_in else a2
            if (is_in and a2) or (not is_in and a1):
                dropped.append(yno)
            e_in += a1 if is_in else 0
            e_out += a2 if not is_in else 0
            if amt < 0:
                neg += 1
            code = s(r["CODE"])
            cont = s(r["CONT"])
            if is_in:
                kind = income_kind(n(r["GUBUN2"]), code, cont)
            else:
                kind = ""
            b = (s(r["BIGO"]).split("/") + ["", "", ""])[:3]
            out_rows.append({"번호": len(out_rows) + 1, "날짜": d(r["P_DATE"]),
                             "구분": "수입" if is_in else "지출", "유형": kind, "계정코드": s(r["MNO"]),
                             "관": b[0], "항": b[1], "목": b[2], "내역": cont, "교인번호": code,
                             "금액": amt, "비고": ""})
        trans_out[yno] = out_rows
        expected[yno] = (len(out_rows), e_in, e_out)
    if dropped:
        raise RuntimeError(f"수입/지출 구분과 금액 칸이 맞지 않는 거래가 {len(dropped)}건 있어 가져오기를 중단했습니다 "
                           f"(장부 {', '.join(sorted(set(dropped))[:5])}).")
    if neg:
        warnings.append(f"금액이 음수인 정정 거래 {neg}건이 있습니다 (원본 그대로 가져왔습니다).")

    # 거래 계정명 보정: 원본 전표의 경로명이 비어 있으면 계정과목에서 채움
    acc_by = {(a["장부번호"], a["구분"], a["계정코드"]): a for a in data["계정과목"]}
    for yno, rows in trans_out.items():
        for t in rows:
            a = acc_by.get((yno, t["구분"], t["계정코드"]))
            if a and not (t["관"] or t["목"]):
                t["관"], t["항"], t["목"] = a["관"], a["항"], a["목"]

    # ---------- 5. 비품 ----------
    data["비품"] = [{"비품코드": s(r["CODE"]), "품목": s(r["PUMMOK"]), "구입일": d(r["GUIP"]),
                   "금액": r["AMT"] if r["AMT"] is not None else "", "기증자": s(r["GIJUNG"]),
                   "구입처": s(r["SHOP"]), "비고": s(r["BIGO"])}
                  for r in sorted(dbf_rows(_find_file(src, "BIPUM.DBF")), key=lambda x: s(x["CODE"]))]

    return data, trans_out, warnings, expected


def migrate(src, out, keep=None, photo_dir=None, extra_roots=None):
    """SC2000 DBF 폴더(src) → 엑셀 데이터 폴더(out). keep 은 convert 참고.

    반환: dict(report=[(파일, 시트, 건수)], warnings=[...], expected={yno: (건수, 수입, 지출)})
    """
    os.makedirs(out, exist_ok=True)
    os.makedirs(os.path.join(out, "거래내역"), exist_ok=True)
    data, trans_out, warnings, expected = convert(src, keep, photo_dir, extra_roots, out)
    items, report = [], []
    for fname, sheets in store.FILES.items():
        items.append((os.path.join(out, fname + ".xlsx"),
                      STORE._build_wb([(sh, data.get(sh, [])) for sh in sheets])))
    for yno, rows in trans_out.items():
        items.append((os.path.join(out, "거래내역", f"거래_{yno}.xlsx"), STORE._build_wb([("거래", rows)])))
    STORE._commit(items)

    for fname, sheets in store.FILES.items():
        for sh in sheets:
            if sh not in ("교회정보", "사용자", "영수증발급"):
                report.append((fname, sh, len(data.get(sh, []))))
    report.append(("거래내역", f"{len(trans_out)}개 장부", sum(len(v) for v in trans_out.values())))
    return {"report": report, "warnings": warnings, "expected": expected,
            "members": len(data["교인"])}


def verify(out, expected):
    """생성된 엑셀을 다시 읽어 장부별 건수·수입·지출을 원본과 대조. 불일치 목록 반환."""
    bad = []
    for yno, (cnt, tin, tout) in expected.items():
        path = os.path.join(out, "거래내역", f"거래_{yno}.xlsx")
        raw = STORE._read_raw(path, ["거래"])
        rows = [STORE._normalize("거래", r) for r in STORE._map_rows("거래", raw.get("거래", []))]
        rin = sum(t["금액"] for t in rows if t["구분"] == "수입")
        rout = sum(t["금액"] for t in rows if t["구분"] == "지출")
        if (len(rows), rin, rout) != (cnt, tin, tout):
            bad.append(f"{yno}: 원본 {cnt}건 {tin:,}/{tout:,} ≠ 변환 {len(rows)}건 {rin:,}/{rout:,}")
    return bad


def import_backup(archive_path, photo_dir=None, name=""):
    """백업 파일을 가져와 데이터 폴더를 교체한다. 요약 dict 반환."""
    STORE.flush()
    tmp = tempfile.mkdtemp(prefix="sc2000_import_")
    new_data = None
    try:
        tool = extract_archive(archive_path, tmp)
        src = locate_data_dir(tmp)
        if not src:
            raise RuntimeError("SC2000 백업이 아닙니다 (SAINT.DBF / MN*.DBF 를 찾을 수 없음)")
        keep = {
            "교회정보": {r["항목"]: r["값"] for r in STORE.data.get("교회정보", []) if r.get("값") not in ("", None)},
            "사용자": [{k: v for k, v in u.items() if k != "_id"} for u in STORE.data.get("사용자", [])],
            "영수증발급": [{k: v for k, v in u.items() if k != "_id"} for u in STORE.data.get("영수증발급", [])],
            "기념일": [{k: v for k, v in u.items() if k != "_id"} for u in STORE.data.get("기념일", [])],
        }
        new_data = tempfile.mkdtemp(prefix="church_newdata_", dir=os.path.dirname(DATA_DIR))
        res = migrate(src, new_data, keep=keep, photo_dir=photo_dir,
                      extra_roots=[os.path.join(BASE, "SC2000"), tmp,
                                   os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "SC2000")])
        bad = verify(new_data, res["expected"])
        if bad:
            raise RuntimeError("변환 검증 실패 — 원본과 합계가 다릅니다: " + " / ".join(bad[:5]))
        # 기존 사진 폴더 유지
        old_photos = os.path.join(DATA_DIR, "사진")
        if os.path.isdir(old_photos):
            for f in os.listdir(old_photos):
                dst = os.path.join(new_data, "사진", f)
                if not os.path.exists(dst):
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    shutil.copy2(os.path.join(old_photos, f), dst)
        # 기존 데이터 백업
        prev = ""
        if os.path.exists(DATA_DIR) and any(f.endswith(".xlsx") for f in os.listdir(DATA_DIR)):
            prev = STORE.backup("가져오기전백업")
        # 교체
        old = DATA_DIR + "_old"
        if os.path.exists(old):
            shutil.rmtree(old, ignore_errors=True)
        if os.path.exists(DATA_DIR):
            try:
                os.rename(DATA_DIR, old)
            except PermissionError:
                raise RuntimeError("데이터 폴더의 파일이 다른 프로그램(엑셀 등)에서 열려 있어 교체할 수 없습니다. "
                                   "파일을 닫고 다시 시도하세요.")
        shutil.move(new_data, DATA_DIR)
        new_data = None
        shutil.rmtree(old, ignore_errors=True)
        STORE.reload()
        import sc2000       # 서로 불러 쓰므로 여기서 부른다
        try:
            sc2000.save_base(src, name or os.path.basename(archive_path))
        except OSError as e:
            res["warnings"].append(f"SC2000용 백업을 만들 때 쓸 바탕 자료를 보관하지 못했습니다 ({e}).")
        tot_in = sum(v[1] for v in res["expected"].values())
        tot_out = sum(v[2] for v in res["expected"].values())
        tot_n = sum(v[0] for v in res["expected"].values())
        return {"도구": tool, "요약": [{"파일": f, "시트": sh, "건수": c} for f, sh, c in res["report"]],
                "거래건수": tot_n, "수입합계": tot_in, "지출합계": tot_out, "장부수": len(res["expected"]),
                "교인수": res["members"], "경고": res["warnings"], "이전백업": prev}
    finally:
        drop_folder(tmp)
        if new_data:
            shutil.rmtree(new_data, ignore_errors=True)
# EOF-importer
