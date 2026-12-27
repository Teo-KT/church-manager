# -*- coding: utf-8 -*-
"""엑셀 DB 데이터 계층: 모든 데이터는 데이터/ 폴더의 엑셀 파일에 저장된다.

- 읽을 때 첫 줄(제목)의 열 이름으로 열을 찾는다. 열 순서가 바뀌거나 새 열이 추가돼도 안전하다.
- 번호·금액·날짜 형식을 정규화한다 (엑셀에서 직접 고쳐 앞자리 0이 빠져도 동작).
- 모든 행에 메모리 전용 고유번호(_id)를 붙여 화면에서 행을 안전하게 지정한다.
- 저장은 즉시, 임시 파일에 쓴 뒤 교체한다. 여러 파일은 한꺼번에 교체한다.
"""
import os, re, json, time, threading, zipfile, itertools
from datetime import date, datetime
from openpyxl import Workbook, load_workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
import util

try:  # 고속 엑셀 리더 (있으면 10~30배 빠름, 없으면 openpyxl로 동작)
    from python_calamine import CalamineWorkbook
    HAS_CALAMINE = True
except ImportError:
    HAS_CALAMINE = False

def _pick_base():
    """자료 폴더 위치: 환경변수 → 프로그램 폴더(쓰기 가능할 때) → 공용 문서\교회관리프로그램"""
    env = os.environ.get("CHURCH_BASE")
    if env:
        return env
    prog = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    try:
        probe = os.path.join(prog, ".쓰기확인")
        with open(probe, "w") as fp:
            fp.write("ok")
        os.remove(probe)
        return prog
    except OSError:
        pub = os.environ.get("PUBLIC") or os.path.expanduser("~")
        path = os.path.join(pub, "Documents", "교회관리프로그램")
        os.makedirs(path, exist_ok=True)
        return path


BASE = _pick_base()
DATA_DIR = os.path.join(BASE, "데이터")
TRANS_DIR = os.path.join(DATA_DIR, "거래내역")
PHOTO_DIR = os.path.join(DATA_DIR, "사진")
PENDING_DIR = os.path.join(DATA_DIR, ".저장대기")
REPORT_DIR = os.path.join(BASE, "보고서")
BACKUP_DIR = os.path.join(BASE, "백업")

HEADER_FILL = PatternFill("solid", fgColor="1F3A5F")
HEADER_FONT = Font(name="맑은 고딕", size=10, bold=True, color="FFFFFF")

LOCK = threading.RLock()

# ---------- 재적구분 ----------
GUBUNS = ["등록교인", "새신자", "전도대상", "타교회", "불출석", "비등록", "전출자", "사망자", "과거교인", "단체"]
# 출석·조직·통계에서 빼는 구분
INACTIVE = {"전출자", "사망자", "전출", "사망", "타교회", "과거교인", "단체"}


def is_active(m):
    return str(m.get("재적구분", "")).strip() not in INACTIVE


# ---------- 시트 스키마 (열 이름) ----------
SCHEMA = {
    "교회정보": ["항목", "값"],
    "기초코드": ["분류번호", "분류명", "코드", "내용", "구분", "구분내용", "비고"],
    "사용자": ["아이디", "비밀번호", "권한", "이름", "메뉴권한", "변경필요"],
    "영수증발급": ["일련번호", "연도", "교인번호", "성명", "금액", "발급일", "비고"],
    "기념일": ["이름", "양음", "월", "일", "공휴일", "비고"],
    "자동분류": ["원문", "구분", "관", "목", "교인번호", "횟수", "최근"],
    "교인": ["교인번호", "성명", "가족번호", "가족관계", "재적구분", "구역번호", "등록일", "인도자",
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
           "사용자1", "사용자2", "사용자3"],
    "가족": ["가족번호", "대표성도", "가족수", "사진경로", "가족사항"],
    "구역": ["구역번호", "교구", "구역", "구역명", "인원"],
    "분가": ["분가일", "기존교인번호", "성명", "기존대표성도", "새교인번호", "비고"],
    "심방": ["심방일", "교인번호", "제목", "예배내용", "비고"],
    "이력": ["일자", "교인번호", "구분", "내용", "비고"],
    "기도": ["일자", "교인번호", "제목", "내용", "비고"],
    "행사연혁": ["일자", "내용", "요약", "상세", "순서"],
    "출결": ["교인번호", "성명", "연도", "모임"] + [f"주{i}" for i in range(1, 54)] + ["출석계"],
    "장부": ["장부번호", "연도", "장부명", "구분", "시작일", "종료일", "전년이월",
           "수입표시레벨", "지출표시레벨", "비고"],
    "계정과목": ["장부번호", "구분", "계정코드", "관", "항", "목", "예산액", "참고액"],
    "거래": ["번호", "날짜", "구분", "유형", "계정코드", "관", "항", "목", "내역", "교인번호", "금액", "비고"],
    "비품": ["비품코드", "품목", "구입일", "금액", "기증자", "구입처", "비고"],
}

FILES = {
    "설정DB": ["교회정보", "기초코드", "사용자", "영수증발급", "기념일", "자동분류"],
    "교적DB": ["교인", "가족", "구역", "분가", "심방", "이력", "기도", "행사연혁"],
    "출결DB": ["출결"],
    "재정DB": ["장부", "계정과목"],
    "비품DB": ["비품"],
}
SHEET_FILE = {sheet: f for f, sheets in FILES.items() for sheet in sheets}

# 열 너비 (저장 시)
WIDTHS = {
    "거래": [7, 11, 6, 6, 9, 16, 9, 16, 30, 9, 13, 14],
    "출결": [9, 10, 7, 12] + [4] * 53 + [7],
    "교인": [9, 10, 8, 8, 9, 9, 11],
}
MONEY_COLS = {"거래": {"금액"}, "계정과목": {"예산액", "참고액"}, "비품": {"금액"},
              "장부": {"전년이월"}, "영수증발급": {"금액"}}

# ---------- 값 정규화 규칙 ----------
DATE_COLS = {
    "교인": {"등록일", "생일", "실제생일", "결혼기념일", "임직일", "신급일", "소속일", "기관직책임명일",
           "부서임명일1", "부서직책임명일1", "부서임명일2", "부서직책임명일2", "부서임명일3", "부서직책임명일3",
           "입학일1", "졸업일1", "입학일2", "졸업일2", "입학일3", "졸업일3", "전출일", "사망일"},
    "분가": {"분가일"}, "심방": {"심방일"}, "이력": {"일자"}, "기도": {"일자"}, "행사연혁": {"일자"},
    "장부": {"시작일", "종료일"}, "거래": {"날짜"}, "비품": {"구입일"}, "영수증발급": {"발급일"},
}
# (열, 자릿수): 숫자만 있으면 앞을 0으로 채움
CODE_COLS = {
    "교인": [("교인번호", 6), ("가족번호", 4), ("구역번호", 6)],
    "가족": [("가족번호", 4)], "구역": [("구역번호", 6)],
    "분가": [("기존교인번호", 6), ("새교인번호", 6)],
    "심방": [("교인번호", 6)], "이력": [("교인번호", 6)], "기도": [("교인번호", 6)],
    "출결": [("교인번호", 6)], "거래": [("교인번호", 6), ("계정코드", 6)], "자동분류": [("교인번호", 6)],
    "계정과목": [("계정코드", 6)], "영수증발급": [("교인번호", 6)],
}
TEXT_COLS = {"교인": {"휴대폰", "자택전화", "직장전화", "우편번호", "직장우편번호"}}

_DATE_RE = re.compile(r"^(\d{4})[-./년\s]+(\d{1,2})[-./월\s]+(\d{1,2})일?$")


def norm_date(v):
    """날짜 값 → 'YYYY-MM-DD'. 해석 못 하면 원문 문자열."""
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if v is None:
        return ""
    s = str(v).strip()
    if not s:
        return ""
    if len(s) >= 10 and s[4] == "-" and s[7] == "-" and s[:4].isdigit():
        return s[:10]
    m = _DATE_RE.match(s)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            return date(y, mo, d).isoformat()
        except ValueError:
            return s
    if re.fullmatch(r"\d{8}", s):
        try:
            return date(int(s[:4]), int(s[4:6]), int(s[6:])).isoformat()
        except ValueError:
            return s
    return s


def norm_code(v, width):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = str(v).strip()
    if s.isdigit() and len(s) < width:
        s = s.zfill(width)
    return s


def to_int(v, default=0):
    """'1,500,000' / 1500000.0 / '' → int. 해석 불가면 default."""
    if v is None or v == "":
        return default
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        return int(round(v))
    s = str(v).strip().replace(",", "").replace("원", "").replace(" ", "")
    if not s:
        return default
    try:
        return int(round(float(s)))
    except ValueError:
        return default


def _cell_value(v):
    if isinstance(v, datetime):
        return v.date().isoformat() if (v.hour, v.minute, v.second) == (0, 0, 0) else v.isoformat(" ")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if v is None:
        return ""
    if isinstance(v, str):
        if "\r" in v:          # 엑셀 파일을 거치면 줄바꿈 앞에 \r이 붙는다. 그대로 두면 저장할 때마다 빈 줄이 는다.
            v = util.one_newline(v)
        return v.strip() if v.strip() != v and "\n" not in v else v
    return v


_ids = itertools.count(1)


def new_id():
    return next(_ids)


def blank(sheet):
    return {h: "" for h in SCHEMA[sheet]}


class Store:
    def __init__(self):
        self.data = {}          # sheet -> list[dict]
        self.trans_cache = {}   # yno -> list[dict]
        self.load_warnings = []
        self.save_errors = {}
        self.sync = os.environ.get("CHURCH_SYNC_SAVE") == "1"
        self.debounce = 0.4
        self._dirty = {}
        self._busy = False
        self._cv = threading.Condition()
        for d in (TRANS_DIR, REPORT_DIR, BACKUP_DIR):
            os.makedirs(d, exist_ok=True)
        threading.Thread(target=self._worker, daemon=True, name="엑셀저장").start()
        self.reload()

    # ================= 읽기 =================
    def reload(self):
        self.flush()
        with LOCK:
            self.data.clear()
            self.trans_cache.clear()
            self.load_warnings = []
            for fname, sheets in FILES.items():
                path = os.path.join(DATA_DIR, fname + ".xlsx")
                if not os.path.exists(path):
                    for sh in sheets:
                        self.data[sh] = []
                    continue
                try:
                    raw = self._read_raw(path, sheets)
                except Exception as e:
                    self.load_warnings.append(f"{fname}.xlsx 를 읽지 못했습니다: {e}")
                    raw = {sh: [] for sh in sheets}
                for sh in sheets:
                    self.data[sh] = [self._normalize(sh, r) for r in self._map_rows(sh, raw.get(sh, []))]
            self._apply_pending()
            self._post_load()

    def _post_load(self):
        # 구버전 호환: 장부 구분, 출결 모임 기본값
        for b in self.data.get("장부", []):
            if not b.get("구분"):
                b["구분"] = "일반예산"
        first_meet = self.default_meeting()
        for r in self.data.get("출결", []):
            if not r.get("모임"):
                r["모임"] = first_meet

    def _read_raw(self, path, sheets):
        """시트별 행 목록(list[list]) 반환. 첫 행은 제목."""
        if HAS_CALAMINE:
            try:
                wb = CalamineWorkbook.from_path(path)
                names = set(wb.sheet_names)
                return {sh: (wb.get_sheet_by_name(sh).to_python(skip_empty_area=False) if sh in names else [])
                        for sh in sheets}
            except Exception:
                pass
        wb = load_workbook(path, read_only=True, data_only=True)
        try:
            return {sh: ([list(r) for r in wb[sh].iter_rows(values_only=True)] if sh in wb.sheetnames else [])
                    for sh in sheets}
        finally:
            wb.close()

    def _map_rows(self, sheet, rows):
        """제목 행의 열 이름으로 매핑. 제목이 하나도 안 맞으면 열 순서대로."""
        headers = SCHEMA[sheet]
        if not rows:
            return []
        head = [str(c).strip() if c is not None else "" for c in rows[0]]
        idx = {h: head.index(h) for h in headers if h in head}
        if not idx:
            idx = {h: i for i, h in enumerate(headers)}
        out = []
        for row in rows[1:]:
            if not row or all(c is None or str(c).strip() == "" for c in row):
                continue
            rec = {}
            for h in headers:
                i = idx.get(h)
                rec[h] = _cell_value(row[i]) if i is not None and i < len(row) else ""
            out.append(rec)
        return out

    def _normalize(self, sheet, r):
        for col in DATE_COLS.get(sheet, ()):
            if r.get(col) not in ("", None):
                r[col] = norm_date(r[col])
        for col, w in CODE_COLS.get(sheet, ()):
            r[col] = norm_code(r.get(col), w)
        for col in TEXT_COLS.get(sheet, ()):
            v = r.get(col)
            if isinstance(v, int):
                s = str(v)
                r[col] = ("0" + s) if s.startswith("1") and len(s) in (9, 10) else s
        if sheet == "거래":
            raw = r.get("금액")
            r["금액"] = to_int(raw, None)
            if r["금액"] is None:
                self.load_warnings.append(f"거래 금액을 읽지 못해 0으로 처리했습니다: '{raw}'")
                r["금액"] = 0
            r["번호"] = to_int(r.get("번호"), 0)
        if sheet == "출결":
            r["연도"] = to_int(r.get("연도"), 0)
            for i in range(1, 54):
                v = r.get(f"주{i}")
                r[f"주{i}"] = "1" if str(v).strip() not in ("", "0", "None") else ""
            r["출석계"] = sum(1 for i in range(1, 54) if r[f"주{i}"])
        if sheet == "장부":
            r["장부번호"] = str(r["장부번호"])
            r["연도"] = str(r["연도"])
        if sheet == "기초코드":
            r["분류번호"] = to_int(r.get("분류번호"), 0)
        r["_id"] = new_id()
        return r

    def transactions(self, yno):
        """장부별 거래 (캐시)"""
        yno = str(yno)
        with LOCK:
            if yno in self.trans_cache:
                return self.trans_cache[yno]
            path = os.path.join(TRANS_DIR, f"거래_{yno}.xlsx")
            pend = self._pending_path(f"거래_{yno}")
            rows = []
            if os.path.exists(pend):
                try:
                    with open(pend, encoding="utf-8") as fp:
                        rows = [self._normalize("거래", r) for r in json.load(fp).get("거래", [])]
                    self.trans_cache[yno] = rows
                    return rows
                except Exception:
                    rows = []
            if os.path.exists(path):
                try:
                    raw = self._read_raw(path, ["거래"])
                    rows = [self._normalize("거래", r) for r in self._map_rows("거래", raw.get("거래", []))]
                except Exception as e:
                    self.load_warnings.append(f"거래_{yno}.xlsx 를 읽지 못했습니다: {e}")
                    raise RuntimeError(f"거래_{yno}.xlsx 파일을 읽지 못했습니다. 엑셀에서 파일을 열어 확인해 주세요. ({e})")
            # 번호 중복/누락 보정
            seen = set()
            nxt = max([t["번호"] for t in rows], default=0) + 1
            for t in rows:
                if not t["번호"] or t["번호"] in seen:
                    t["번호"] = nxt
                    nxt += 1
                seen.add(t["번호"])
            self.trans_cache[yno] = rows
            return rows

    def all_transactions(self):
        """모든 장부의 (장부번호, 거래) 목록"""
        out = []
        for b in self.books_sorted():
            yno = str(b["장부번호"])
            for t in self.transactions(yno):
                out.append((yno, t))
        return out

    # ================= 쓰기 =================
    def _build_wb(self, sheet_rows):
        """sheet_rows: [(시트명, rows)] → write-only Workbook"""
        wb = Workbook(write_only=True)
        for sheet, rows in sheet_rows:
            ws = wb.create_sheet(sheet)
            headers = SCHEMA[sheet]
            widths = WIDTHS.get(sheet) or [12] * len(headers)
            for i, w in enumerate(widths[:len(headers)], 1):
                ws.column_dimensions[get_column_letter(i)].width = w
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}1"
            head = []
            for h in headers:
                c = WriteOnlyCell(ws, value=h)
                c.fill = HEADER_FILL
                c.font = HEADER_FONT
                c.alignment = Alignment(horizontal="center", vertical="center")
                head.append(c)
            ws.append(head)
            money = MONEY_COLS.get(sheet, set())
            dates = DATE_COLS.get(sheet, set())
            for rec in rows:
                line = []
                for h in headers:
                    v = rec.get(h, "")
                    if h in dates and isinstance(v, str) and len(v) == 10:
                        try:
                            v = datetime.strptime(v, "%Y-%m-%d").date()
                        except ValueError:
                            pass
                    if h in money and isinstance(v, (int, float)) and not isinstance(v, bool):
                        c = WriteOnlyCell(ws, value=v)
                        c.number_format = "#,##0"
                        line.append(c)
                    elif isinstance(v, date):
                        c = WriteOnlyCell(ws, value=v)
                        c.number_format = "yyyy-mm-dd"
                        line.append(c)
                    else:
                        line.append(v)
                ws.append(line)
        return wb

    def _commit(self, items):
        """items: [(경로, Workbook)] — 모두 임시 파일로 쓴 뒤 한꺼번에 교체."""
        tmps = []
        try:
            for path, wb in items:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                tmp = path + ".tmp"
                wb.save(tmp)
                tmps.append((tmp, path))
            # 교체 전에 잠긴 파일이 있는지 먼저 확인
            for tmp, path in tmps:
                if os.path.exists(path):
                    try:
                        with open(path, "r+b"):
                            pass
                    except PermissionError:
                        raise PermissionError(
                            f"'{os.path.basename(path)}' 파일이 엑셀 등에서 열려 있어 저장할 수 없습니다. "
                            f"파일을 닫은 뒤 다시 시도하세요.")
            for tmp, path in tmps:
                os.replace(tmp, path)
            tmps = []
        finally:
            for tmp, _ in tmps:
                try:
                    os.remove(tmp)
                except OSError:
                    pass

    # ---------- 저장: 즉시 JSON(대기본) → 백그라운드에서 엑셀 ----------
    def _pending_path(self, key):
        return os.path.join(PENDING_DIR, key + ".json")

    def _key_rows(self, key):
        """저장 키 → [(시트, rows)] (스냅샷 복사)"""
        if key.startswith("거래_"):
            return [("거래", [dict(r) for r in list(self.trans_cache.get(key[3:], []))])]
        return [(sh, [dict(r) for r in list(self.data.get(sh, []))]) for sh in FILES[key]]

    def _key_path(self, key):
        if key.startswith("거래_"):
            return os.path.join(TRANS_DIR, key + ".xlsx")
        return os.path.join(DATA_DIR, key + ".xlsx")

    def _write_pending(self, key, sheet_rows):
        os.makedirs(PENDING_DIR, exist_ok=True)
        path = self._pending_path(key)
        tmp = path + ".tmp"
        payload = {sh: [{k: v for k, v in r.items() if k != "_id"} for r in rows] for sh, rows in sheet_rows}
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, path)

    def _queue(self, keys):
        with self._cv:
            for k in keys:
                self._dirty[k] = self._dirty.get(k, 0) + 1
            self._cv.notify_all()

    def _worker(self):
        while True:
            with self._cv:
                while not self._dirty:
                    self._busy = False
                    self._cv.notify_all()
                    self._cv.wait()
                self._busy = True
            time.sleep(self.debounce)
            with self._cv:
                batch = dict(self._dirty)
                self._dirty.clear()
            for key, ver in batch.items():
                try:
                    rows = self._key_rows(key)
                    self._commit([(self._key_path(key), self._build_wb(rows))])
                    with self._cv:
                        if key not in self._dirty:  # 그 사이 또 바뀌지 않았으면 대기본 삭제
                            try:
                                os.remove(self._pending_path(key))
                            except OSError:
                                pass
                        self.save_errors.pop(key, None)
                except Exception as e:
                    msg = str(e) if isinstance(e, PermissionError) else f"{os.path.basename(self._key_path(key))} 저장 실패: {e}"
                    with self._cv:
                        self.save_errors[key] = msg
                        self._dirty.setdefault(key, ver)
                    time.sleep(3)

    def flush(self, timeout=60):
        """대기 중인 엑셀 저장이 끝날 때까지 기다린다. 남은 오류 목록 반환."""
        end = time.time() + timeout
        with self._cv:
            while (self._dirty or self._busy) and time.time() < end:
                if self.save_errors and not self._busy and all(k in self.save_errors for k in self._dirty):
                    break
                self._cv.wait(0.2)
            return list(self.save_errors.values())

    def save_status(self):
        with self._cv:
            return {"대기": len(self._dirty) + (1 if self._busy else 0), "오류": list(self.save_errors.values())}

    def save_files(self, fnames, sync=False):
        with LOCK:
            if sync or self.sync:
                self.flush()
                items = [(self._key_path(f), self._build_wb(self._key_rows(f))) for f in fnames]
                self._commit(items)
                for f in fnames:
                    try:
                        os.remove(self._pending_path(f))
                    except OSError:
                        pass
                return
            for f in fnames:
                self._write_pending(f, self._key_rows(f))
            self._queue(fnames)

    def save_file(self, fname, sync=False):
        self.save_files([fname], sync)

    def save_sheet(self, sheet):
        self.save_file(SHEET_FILE[sheet])

    def save_transactions(self, yno, sync=False):
        self.save_many_transactions([yno], sync)

    def save_many_transactions(self, ynos, sync=False):
        keys = [f"거래_{y}" for y in ynos]
        with LOCK:
            if sync or self.sync:
                self.flush()
                self._commit([(self._key_path(k), self._build_wb(self._key_rows(k))) for k in keys])
                return
            for k in keys:
                self._write_pending(k, self._key_rows(k))
            self._queue(keys)

    # 구버전 호환
    def mark_dirty_trans(self, yno, delay=None):
        self.save_transactions(yno)

    def flush_all(self):
        return self.flush()

    def _apply_pending(self):
        """비정상 종료로 남은 대기본(JSON)을 메모리에 올리고 다시 저장 예약"""
        if not os.path.isdir(PENDING_DIR):
            return
        keys = []
        for f in sorted(os.listdir(PENDING_DIR)):
            if not f.endswith(".json"):
                continue
            key = f[:-5]
            try:
                with open(os.path.join(PENDING_DIR, f), encoding="utf-8") as fp:
                    payload = json.load(fp)
            except Exception:
                continue
            if key.startswith("거래_"):
                self.trans_cache[key[3:]] = [self._normalize("거래", r) for r in payload.get("거래", [])]
            elif key in FILES:
                for sh in FILES[key]:
                    if sh in payload:
                        self.data[sh] = [self._normalize(sh, r) for r in payload[sh]]
            else:
                continue
            keys.append(key)
        if keys:
            self.load_warnings.append(f"지난번에 끝까지 저장되지 못한 자료 {len(keys)}개를 복구했습니다.")
            self._queue(keys)
    # ================= 헬퍼 =================
    def setting(self, key, default=""):
        for r in self.data.get("교회정보", []):
            if r["항목"] == key:
                return r["값"] if r["값"] not in (None, "") else default
        return default

    def set_setting(self, key, value):
        for r in self.data["교회정보"]:
            if r["항목"] == key:
                r["값"] = value
                return
        self.data["교회정보"].append({"항목": key, "값": value, "_id": new_id()})

    def member(self, code):
        code = str(code or "")
        if not code:
            return None
        for m in self.data.get("교인", []):
            if m["교인번호"] == code:
                return m
        return None

    def member_name(self, code):
        m = self.member(code)
        return m["성명"] if m else ""

    def default_meeting(self):
        for c in self.data.get("기초코드", []):
            if str(c.get("분류명")) == "예배" and str(c.get("내용")).strip():
                return str(c["내용"]).strip()
        return "주일예배"

    def meetings(self):
        names = [str(c["내용"]).strip() for c in sorted(
            [c for c in self.data.get("기초코드", []) if str(c.get("분류명")) == "예배"],
            key=lambda c: to_int(c.get("코드"), 0)) if str(c["내용"]).strip()]
        return names or ["주일예배"]

    def books_sorted(self):
        return sorted(self.data.get("장부", []), key=lambda b: str(b["장부번호"]))

    def book(self, yno):
        for b in self.data.get("장부", []):
            if str(b["장부번호"]) == str(yno):
                return b
        return None

    def accounts_of(self, yno):
        return [a for a in self.data.get("계정과목", []) if str(a["장부번호"]) == str(yno)]

    def find_row(self, sheet, rid):
        rid = to_int(rid, -1)
        for r in self.data.get(sheet, []):
            if r.get("_id") == rid:
                return r
        return None

    def zip_data(self, path):
        self.flush()
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for root, _, files in os.walk(DATA_DIR):
                for f in files:
                    if f.startswith("~$") or f.endswith(".tmp") or ".저장대기" in root:
                        continue
                    full = os.path.join(root, f)
                    z.write(full, os.path.relpath(full, DATA_DIR))
        return path

    def backup(self, prefix="백업", keep=None):
        """데이터 폴더 전체를 zip으로 백업"""
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        os.makedirs(BACKUP_DIR, exist_ok=True)
        path = os.path.join(BACKUP_DIR, f"{prefix}_{ts}.zip")
        self.zip_data(path)
        if keep:
            olds = sorted(f for f in os.listdir(BACKUP_DIR) if f.startswith(prefix + "_") and f.endswith(".zip"))
            for f in olds[:-keep]:
                try:
                    os.remove(os.path.join(BACKUP_DIR, f))
                except OSError:
                    pass
        return os.path.basename(path)


STORE = Store()
