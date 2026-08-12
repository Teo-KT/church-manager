# -*- coding: utf-8 -*-
"""엑셀 DB 데이터 계층: 모든 데이터는 데이터/ 폴더의 엑셀 파일에 저장된다."""
import os, threading, shutil, zipfile
from datetime import date, datetime
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

try:  # 고속 엑셀 리더 (있으면 10~30배 빠름, 없으면 openpyxl로 동작)
    from python_calamine import CalamineWorkbook
    HAS_CALAMINE = True
except ImportError:
    HAS_CALAMINE = False

BASE = os.environ.get("CHURCH_BASE") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE, "데이터")
TRANS_DIR = os.path.join(DATA_DIR, "거래내역")
REPORT_DIR = os.path.join(BASE, "보고서")
BACKUP_DIR = os.path.join(BASE, "백업")

HEADER_FILL = PatternFill("solid", fgColor="1F3A5F")
HEADER_FONT = Font(name="맑은 고딕", size=10, bold=True, color="FFFFFF")

LOCK = threading.RLock()

# ---------- 시트 스키마 (컬럼 순서 고정) ----------
SCHEMA = {
    "교회정보": ["항목", "값"],
    "기초코드": ["분류번호", "분류명", "코드", "내용", "구분내용", "비고"],
    "사용자": ["아이디", "비밀번호", "권한", "이름", "메뉴권한"],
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
    "출결": ["교인번호", "성명", "연도"] + [f"주{i}" for i in range(1, 54)] + ["출석계"],
    "장부": ["장부번호", "연도", "장부명", "시작일", "종료일", "수입표시레벨", "지출표시레벨", "비고"],
    "계정과목": ["장부번호", "구분", "계정코드", "관", "항", "목", "예산액", "참고액"],
    "거래": ["번호", "날짜", "구분", "유형", "계정코드", "관", "항", "목", "내역", "교인번호", "금액", "비고"],
    "비품": ["비품코드", "품목", "구입일", "금액", "기증자", "구입처", "비고"],
}

FILES = {
    "설정DB": ["교회정보", "기초코드", "사용자"],
    "교적DB": ["교인", "가족", "구역", "분가", "심방", "이력", "기도", "행사연혁"],
    "출결DB": ["출결"],
    "재정DB": ["장부", "계정과목"],
    "비품DB": ["비품"],
}
SHEET_FILE = {sheet: f for f, sheets in FILES.items() for sheet in sheets}


def _fmt(v):
    """엑셀 값 -> 파이썬/JSON 값"""
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if v is None:
        return ""
    return v


def _parse_date(v):
    if isinstance(v, (date, datetime)):
        return v if isinstance(v, date) and not isinstance(v, datetime) else v.date()
    if isinstance(v, str) and v.strip():
        try:
            return datetime.strptime(v.strip()[:10], "%Y-%m-%d").date()
        except ValueError:
            return None
    return None


class Store:
    def __init__(self):
        self.data = {}          # sheet -> list[dict]
        self.trans_cache = {}   # yno -> list[dict]
        self._timers = {}       # yno -> Timer (지연 저장)
        self.save_errors = []   # 지연 저장 중 발생한 오류
        os.makedirs(TRANS_DIR, exist_ok=True)
        os.makedirs(REPORT_DIR, exist_ok=True)
        os.makedirs(BACKUP_DIR, exist_ok=True)
        self.reload()

    # ---------- 읽기 ----------
    def reload(self):
        with LOCK:
            self.data.clear()
            self.trans_cache.clear()
            for fname, sheets in FILES.items():
                path = os.path.join(DATA_DIR, fname + ".xlsx")
                if not os.path.exists(path):
                    for sh in sheets:
                        self.data[sh] = []
                    continue
                loaded = self._read_file_fast(path, sheets)
                if loaded is None:
                    wb = load_workbook(path, read_only=True, data_only=True)
                    for sh in sheets:
                        self.data[sh] = self._read_sheet(wb, sh)
                    wb.close()
                else:
                    for sh in sheets:
                        self.data[sh] = loaded.get(sh, [])

    @staticmethod
    def _cal_val(v):
        """calamine 값 -> 프로그램 표준값 (openpyxl 경로와 동일 규칙)"""
        if isinstance(v, datetime):
            return v.date().isoformat()
        if isinstance(v, date):
            return v.isoformat()
        if isinstance(v, float) and v.is_integer():
            return int(v)
        if v is None:
            return ""
        return v

    def _read_file_fast(self, path, sheets):
        """calamine으로 파일 전체 읽기. 실패 시 None(→openpyxl 폴백)."""
        if not HAS_CALAMINE:
            return None
        try:
            wb = CalamineWorkbook.from_path(path)
            names = set(wb.sheet_names)
            out = {}
            for sh in sheets:
                if sh not in names:
                    out[sh] = []
                    continue
                headers = SCHEMA[sh]
                rows = []
                raw = wb.get_sheet_by_name(sh).to_python(skip_empty_area=True)
                for i, row in enumerate(raw):
                    if i == 0:
                        continue
                    if not row or all(c is None or str(c).strip() == "" for c in row):
                        continue
                    rec = {}
                    for j, h in enumerate(headers):
                        rec[h] = self._cal_val(row[j]) if j < len(row) else ""
                    rows.append(rec)
                out[sh] = rows
            return out
        except Exception:
            return None

    def _read_sheet(self, wb, sheet):
        if sheet not in wb.sheetnames:
            return []
        ws = wb[sheet]
        headers = SCHEMA[sheet]
        rows = []
        first = True
        for row in ws.iter_rows(values_only=True):
            if first:
                first = False
                continue
            if row is None or all(c is None or str(c).strip() == "" for c in row):
                continue
            rec = {}
            for i, h in enumerate(headers):
                rec[h] = _fmt(row[i]) if i < len(row) else ""
            rows.append(rec)
        return rows

    def transactions(self, yno):
        """장부별 거래 (캐시)"""
        with LOCK:
            if yno in self.trans_cache:
                return self.trans_cache[yno]
            path = os.path.join(TRANS_DIR, f"거래_{yno}.xlsx")
            rows = []
            if os.path.exists(path):
                fast = self._read_file_fast(path, ["거래"])
                if fast is not None:
                    rows = fast.get("거래", [])
                else:
                    wb = load_workbook(path, read_only=True, data_only=True)
                    rows = self._read_sheet(wb, "거래")
                    wb.close()
            for r in rows:
                try:
                    r["금액"] = int(r["금액"] or 0)
                except (TypeError, ValueError):
                    r["금액"] = int(float(r["금액"]))
                try:
                    r["번호"] = int(r["번호"] or 0)
                except (TypeError, ValueError):
                    r["번호"] = 0
            self.trans_cache[yno] = rows
            return rows

    # ---------- 쓰기 ----------
    def _style_header(self, ws, ncols):
        for c in range(1, ncols + 1):
            cell = ws.cell(row=1, column=c)
            cell.fill = HEADER_FILL
            cell.font = HEADER_FONT
            cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = f"A1:{get_column_letter(ncols)}1"

    def save_file(self, fname):
        """FILES에 정의된 엑셀 파일 저장"""
        with LOCK:
            path = os.path.join(DATA_DIR, fname + ".xlsx")
            wb = Workbook()
            wb.remove(wb.active)
            for sheet in FILES[fname]:
                ws = wb.create_sheet(sheet)
                headers = SCHEMA[sheet]
                ws.append(headers)
                for rec in self.data.get(sheet, []):
                    ws.append([self._out(rec.get(h, "")) for h in headers])
                self._style_header(ws, len(headers))
                for i in range(1, len(headers) + 1):
                    ws.column_dimensions[get_column_letter(i)].width = 12
            self._safe_save(wb, path)

    def save_transactions(self, yno):
        with LOCK:
            rows = self.trans_cache.get(yno, [])
            path = os.path.join(TRANS_DIR, f"거래_{yno}.xlsx")
            wb = Workbook()
            ws = wb.active
            ws.title = "거래"
            headers = SCHEMA["거래"]
            ws.append(headers)
            for rec in sorted(rows, key=lambda r: (str(r.get("날짜") or ""), r.get("번호") or 0)):
                ws.append([self._out(rec.get(h, "")) for h in headers])
            self._style_header(ws, len(headers))
            for i, w in enumerate([7, 11, 6, 6, 9, 16, 9, 16, 30, 9, 13, 14], 1):
                ws.column_dimensions[get_column_letter(i)].width = w
            for i in range(2, len(rows) + 2):
                ws.cell(row=i, column=11).number_format = "#,##0"
            self._safe_save(wb, path)

    def _out(self, v):
        """저장할 때 날짜 문자열은 date로 변환해 엑셀 날짜셀로"""
        if isinstance(v, str) and len(v) == 10 and v[4:5] == "-" and v[7:8] == "-":
            dt = _parse_date(v)
            if dt:
                return dt
        return v

    def _safe_save(self, wb, path):
        tmp = path + ".tmp"
        wb.save(tmp)
        try:
            os.replace(tmp, path)
        except PermissionError:
            os.remove(tmp)
            raise PermissionError(
                f"'{os.path.basename(path)}' 파일이 엑셀에서 열려 있습니다. 닫은 후 다시 시도하세요.")

    def save_sheet(self, sheet):
        self.save_file(SHEET_FILE[sheet])

    # ---------- 지연 저장 (빠른 연속입력용) ----------
    def mark_dirty_trans(self, yno, delay=1.5):
        """거래 변경 후 일정 시간 뒤 저장 (연속 입력 시 매번 파일을 다시 쓰지 않도록)"""
        with LOCK:
            t = self._timers.pop(yno, None)
            if t:
                t.cancel()
            timer = threading.Timer(delay, self._flush_one, args=[yno])
            timer.daemon = True
            self._timers[yno] = timer
            timer.start()

    def _flush_one(self, yno):
        with LOCK:
            self._timers.pop(yno, None)
            try:
                self.save_transactions(yno)
            except Exception as e:
                msg = f"거래_{yno}.xlsx 저장 실패: {e}"
                if msg not in self.save_errors:
                    self.save_errors.append(msg)

    def flush_all(self):
        """대기 중인 저장을 모두 즉시 수행. 오류 목록 반환."""
        with LOCK:
            ynos = list(self._timers.keys())
            for yno in ynos:
                t = self._timers.pop(yno, None)
                if t:
                    t.cancel()
        for yno in ynos:
            self._flush_one(yno)
        with LOCK:
            errs = list(self.save_errors)
            self.save_errors.clear()
        return errs

    # ---------- 헬퍼 ----------
    def setting(self, key, default=""):
        for r in self.data.get("교회정보", []):
            if r["항목"] == key:
                return r["값"]
        return default

    def set_setting(self, key, value):
        for r in self.data["교회정보"]:
            if r["항목"] == key:
                r["값"] = value
                return
        self.data["교회정보"].append({"항목": key, "값": value})

    def member_name(self, code):
        for m in self.data.get("교인", []):
            if m["교인번호"] == code:
                return m["성명"]
        return ""

    def books_sorted(self):
        return sorted(self.data.get("장부", []), key=lambda b: str(b["장부번호"]))

    def book(self, yno):
        for b in self.data.get("장부", []):
            if str(b["장부번호"]) == str(yno):
                return b
        return None

    def accounts_of(self, yno):
        return [a for a in self.data.get("계정과목", []) if str(a["장부번호"]) == str(yno)]

    def backup(self):
        """데이터 폴더 전체를 zip으로 백업"""
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(BACKUP_DIR, f"백업_{ts}.zip")
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for root, _, files in os.walk(DATA_DIR):
                for f in files:
                    if f.endswith(".xlsx") and not f.startswith("~$"):
                        full = os.path.join(root, f)
                        z.write(full, os.path.relpath(full, DATA_DIR))
        return os.path.basename(path)


STORE = Store()
