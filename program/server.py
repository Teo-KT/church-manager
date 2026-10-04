# -*- coding: utf-8 -*-
"""교회관리 프로그램 로컬 서버"""
import os, sys, re, webbrowser, threading, traceback
from datetime import date, datetime, timedelta
from flask import Flask, jsonify, request, send_from_directory, send_file, session

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from store import STORE, DATA_DIR, REPORT_DIR, SHEET_FILE
import reports
import importer
import setup_excel

app = Flask(__name__, static_folder="static", static_url_path="/static")
def _session_key():
    """설치할 때마다 다른 세션 키를 만들어 데이터 폴더에 보관 (공개 저장소에 키를 두지 않기 위함)"""
    import secrets
    path = os.path.join(DATA_DIR, ".session_key")
    try:
        if os.path.exists(path):
            k = open(path, encoding="utf-8").read().strip()
            if len(k) >= 32:
                return k
        os.makedirs(DATA_DIR, exist_ok=True)
        k = secrets.token_hex(32)
        with open(path, "w", encoding="utf-8") as f:
            f.write(k)
        return k
    except Exception:
        return secrets.token_hex(32)


app.secret_key = _session_key()
PORT = 8399

# ================= 로그인/권한 =================
ALL_VIEWS = ["dashboard", "entry", "ledger", "accounts", "books", "members", "family",
             "attendance", "pastoral", "org", "finstats", "memstats", "reports", "settings"]
FIN_SET = {"entry", "ledger", "accounts", "books", "finstats", "reports"}
MEMBER_SET = {"members", "family", "attendance", "pastoral", "org", "memstats"}

DEFAULT_USERS = [
    {"아이디": "pastor", "비밀번호": "pastor", "권한": "마스터", "이름": "목회자", "메뉴권한": ""},
    {"아이디": "income", "비밀번호": "income", "권한": "일반", "이름": "재정부",
     "메뉴권한": "entry,ledger,accounts,books,finstats,reports"},
]


def ensure_users():
    if not STORE.data.get("사용자"):
        STORE.data["사용자"] = [dict(u) for u in DEFAULT_USERS]
        try:
            STORE.save_file("설정DB")
        except Exception:
            pass


def user_views(u):
    """사용자 레코드 -> 허용 메뉴 목록"""
    role = str(u.get("권한", "")).strip()
    if role == "마스터":
        return list(ALL_VIEWS)
    raw = str(u.get("메뉴권한", "") or "").strip()
    views = [v.strip() for v in raw.replace(";", ",").split(",") if v.strip() in ALL_VIEWS]
    if not views and role == "재정":  # 구버전 호환
        views = sorted(FIN_SET)
    return views


# 재정 계열 보고서 (이외는 교적 계열)
FIN_REPORTS = {"cashbook", "ledger", "summary", "budget", "yoy", "personal", "receipt",
               "sunday_stats", "expense_detail", "sunday_donors", "equipment"}
OPEN_PATHS = ("/api/login", "/api/bootstrap", "/api/ping")


def _menus():
    return set(session.get("메뉴") or [])


@app.before_request
def auth_gate():
    p = request.path
    if not p.startswith("/api/") and not p.startswith("/download/"):
        return
    if p in OPEN_PATHS:
        return
    if not session.get("아이디"):
        return err("로그인이 필요합니다", 401)
    if session.get("권한") == "마스터":
        return
    menus = _menus()
    # 공통 허용 (모든 로그인 사용자)
    if p.startswith(("/api/flush", "/api/backup")):
        return
    # 마스터 전용
    if p.startswith(("/api/import", "/api/reload", "/api/settings", "/api/setup")) or "/api/rows/사용자" in p:
        return err("마스터만 사용할 수 있는 기능입니다", 403)
    # 보고서: 계열별 메뉴 보유 확인
    if p.startswith("/api/reports/") and request.method == "POST":
        rtype = p.rsplit("/", 1)[-1]
        need = FIN_SET if rtype in FIN_REPORTS else MEMBER_SET
        if menus & need:
            return
        return err("이 보고서를 출력할 권한이 없습니다", 403)
    # 조회는 대체로 허용 (자동완성·목록용). 화면 전용 조회만 메뉴권한 확인.
    if request.method == "GET" or p.startswith("/download/"):
        GET_NEED = [("/api/stats/dashboard", {"dashboard"}),
                    ("/api/stats/members", {"memstats", "members"}),
                    ("/api/stats/attendance", {"memstats", "attendance"}),
                    ("/api/attendance", {"attendance", "memstats"})]
        for pref, need in GET_NEED:
            if p.startswith(pref):
                if menus & need:
                    return
                return err("이 메뉴를 볼 권한이 없습니다", 403)
        return
    # 쓰기: 기능별 필요한 메뉴
    RULES = [
        (("/api/transactions", "/api/books", "/api/accounts"), {"entry", "ledger", "accounts", "books"}),
        (("/api/members", "/api/bunga"), {"members"}),
        (("/api/attendance",), {"attendance"}),
        (("/api/rows/심방", "/api/rows/이력", "/api/rows/기도"), {"pastoral", "members", "org"}),
        (("/api/rows/구역", "/api/rows/가족"), {"family", "members"}),
        (("/api/rows/비품", "/api/rows/기초코드", "/api/rows/행사연혁"), {"settings"}),
    ]
    for prefixes, need in RULES:
        if any(p.startswith(x) for x in prefixes):
            if menus & need:
                return
            return err("이 기능을 사용할 권한이 없습니다", 403)
    return err("이 기능을 사용할 권한이 없습니다", 403)


@app.route("/api/login", methods=["POST"])
def login():
    p = request.json or {}
    uid = str(p.get("아이디", "")).strip()
    pw = str(p.get("비밀번호", ""))
    ensure_users()
    for u in STORE.data["사용자"]:
        if str(u["아이디"]).strip() == uid and str(u["비밀번호"]) == pw:
            session["아이디"] = uid
            session["권한"] = "마스터" if str(u["권한"]).strip() == "마스터" else "일반"
            session["이름"] = u.get("이름", uid)
            session["메뉴"] = user_views(u)
            return jsonify({"ok": True, "권한": session["권한"], "이름": session["이름"],
                            "메뉴": session["메뉴"]})
    return err("아이디 또는 비밀번호가 올바르지 않습니다", 401)


@app.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"ok": True})

GENERIC_SHEETS = {"심방", "이력", "기도", "행사연혁", "비품", "기초코드", "분가", "구역", "가족", "사용자"}

# 출석·조직·통계에 포함되는 활동 교인 (전출자/사망자 제외)
INACTIVE = {"전출자", "사망자", "전출", "사망", "타교회"}


def is_active(m):
    return str(m.get("재적구분", "")).strip() not in INACTIVE


def err(msg, code=400):
    return jsonify({"ok": False, "error": str(msg)}), code


@app.errorhandler(Exception)
def handle_error(e):
    traceback.print_exc()
    return err(e, 500)


@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


# ================= 부트스트랩 =================
@app.route("/api/bootstrap")
def bootstrap():
    ensure_users()
    if not session.get("권한"):
        return jsonify({"ok": True, "로그인필요": True,
                        "교회명": STORE.setting("교회명", "교회관리 프로그램")})
    members = [{
        "교인번호": m["교인번호"], "성명": m["성명"], "가족번호": m["가족번호"],
        "가족관계": m["가족관계"], "재적구분": m["재적구분"], "구역번호": m["구역번호"],
        "성별": m["성별"], "생일": m["생일"], "직분": m["직분"], "신급": m["신급"],
        "소속기관": m["소속기관"], "휴대폰": m["휴대폰"], "등록일": m["등록일"],
    } for m in STORE.data["교인"]]
    return jsonify({
        "ok": True,
        "사용자": {"아이디": session.get("아이디"), "권한": session.get("권한"),
                "이름": session.get("이름"), "메뉴": session.get("메뉴") or []},
        "설정": {r["항목"]: r["값"] for r in STORE.data["교회정보"]},
        "기초코드": STORE.data["기초코드"],
        "구역": STORE.data["구역"],
        "장부": STORE.books_sorted(),
        "교인": members,
        "가족": STORE.data["가족"],
    })


# ================= 교인 =================
@app.route("/api/members")
def members_list():
    return jsonify({"ok": True, "rows": STORE.data["교인"]})


@app.route("/api/members/<code>")
def member_get(code):
    for m in STORE.data["교인"]:
        if m["교인번호"] == code:
            extra = {
                "심방": [r for r in STORE.data["심방"] if r["교인번호"] == code],
                "이력": [r for r in STORE.data["이력"] if r["교인번호"] == code],
                "기도": [r for r in STORE.data["기도"] if r["교인번호"] == code],
                "헌금건수": None,
            }
            return jsonify({"ok": True, "row": m, "관련": extra})
    return err("교인을 찾을 수 없습니다", 404)


def next_member_code(fcode):
    seqs = [int(m["교인번호"][4:6]) for m in STORE.data["교인"]
            if m["교인번호"][:4] == fcode and len(m["교인번호"]) >= 6 and m["교인번호"][4:6].isdigit()]
    return f"{fcode}{(max(seqs) + 1 if seqs else 1):02d}"


def next_family_code():
    codes = [int(f["가족번호"]) for f in STORE.data["가족"] if str(f["가족번호"]).isdigit()]
    return f"{(max(codes) + 1 if codes else 1):04d}"


@app.route("/api/members", methods=["POST"])
def member_add():
    rec = request.json
    fcode = str(rec.get("가족번호") or "").zfill(4)
    if not rec.get("성명"):
        return err("성명은 필수입니다")
    if not fcode or fcode == "0000":  # 새 가족
        fcode = next_family_code()
        STORE.data["가족"].append({"가족번호": fcode, "대표성도": rec["성명"], "가족수": 1,
                                 "사진경로": "", "가족사항": ""})
    else:
        fam = next((f for f in STORE.data["가족"] if str(f["가족번호"]) == fcode), None)
        if not fam:
            STORE.data["가족"].append({"가족번호": fcode, "대표성도": rec["성명"], "가족수": 1,
                                     "사진경로": "", "가족사항": ""})
    code = rec.get("교인번호") or next_member_code(fcode)
    if any(m["교인번호"] == code for m in STORE.data["교인"]):
        return err(f"교인번호 {code}가 이미 존재합니다")
    row = {h: rec.get(h, "") for h in STORE.data["교인"][0].keys()} if STORE.data["교인"] else \
          {h: rec.get(h, "") for h in __import__("store").SCHEMA["교인"]}
    row["교인번호"] = code
    row["가족번호"] = fcode
    STORE.data["교인"].append(row)
    _sync_family_count(fcode)
    STORE.save_file("교적DB")
    return jsonify({"ok": True, "교인번호": code})


@app.route("/api/members/<code>", methods=["PUT"])
def member_update(code):
    rec = request.json
    for m in STORE.data["교인"]:
        if m["교인번호"] == code:
            for k, v in rec.items():
                if k in m and k != "교인번호":
                    m[k] = v
            STORE.save_file("교적DB")
            return jsonify({"ok": True})
    return err("교인을 찾을 수 없습니다", 404)


@app.route("/api/members/<code>", methods=["DELETE"])
def member_delete(code):
    before = len(STORE.data["교인"])
    fcode = code[:4]
    STORE.data["교인"] = [m for m in STORE.data["교인"] if m["교인번호"] != code]
    if len(STORE.data["교인"]) == before:
        return err("교인을 찾을 수 없습니다", 404)
    _sync_family_count(fcode)
    STORE.save_file("교적DB")
    return jsonify({"ok": True})


def _sync_family_count(fcode):
    n = sum(1 for m in STORE.data["교인"] if m["가족번호"] == fcode)
    for f in STORE.data["가족"]:
        if str(f["가족번호"]) == fcode:
            f["가족수"] = n
            if n and not f["대표성도"]:
                f["대표성도"] = next((m["성명"] for m in STORE.data["교인"]
                                   if m["가족번호"] == fcode and m["가족관계"] == "본인"), "")


@app.route("/api/bunga", methods=["POST"])
def bunga():
    """분가: 교인을 새 가족번호로 이동"""
    p = request.json
    code = p.get("교인번호")
    member = next((m for m in STORE.data["교인"] if m["교인번호"] == code), None)
    if not member:
        return err("교인을 찾을 수 없습니다", 404)
    old_f = member["가족번호"]
    old_head = next((f["대표성도"] for f in STORE.data["가족"] if str(f["가족번호"]) == old_f), "")
    nf = next_family_code()
    STORE.data["가족"].append({"가족번호": nf, "대표성도": member["성명"], "가족수": 0,
                             "사진경로": "", "가족사항": ""})
    ncode = next_member_code(nf)
    member["교인번호"] = ncode
    member["가족번호"] = nf
    member["가족관계"] = "본인"
    # 함께 이동할 가족
    for mv in p.get("함께", []):
        m2 = next((m for m in STORE.data["교인"] if m["교인번호"] == mv), None)
        if m2:
            m2["교인번호"] = next_member_code(nf)
            m2["가족번호"] = nf
    _sync_family_count(old_f)
    _sync_family_count(nf)
    STORE.data["분가"].append({"분가일": p.get("분가일") or date.today().isoformat(),
                             "기존교인번호": code, "성명": member["성명"],
                             "기존대표성도": old_head, "새교인번호": ncode,
                             "비고": p.get("비고", "")})
    STORE.save_file("교적DB")
    return jsonify({"ok": True, "새교인번호": ncode})


# ================= 범용 시트 CRUD =================
@app.route("/api/rows/<sheet>")
def rows_list(sheet):
    if sheet not in GENERIC_SHEETS:
        return err("허용되지 않은 시트")
    if sheet == "사용자" and session.get("권한") != "마스터":
        return err("마스터만 사용자 관리가 가능합니다", 403)
    rows = [dict(r, _idx=i) for i, r in enumerate(STORE.data[sheet])]
    return jsonify({"ok": True, "rows": rows})


@app.route("/api/rows/<sheet>", methods=["POST"])
def rows_add(sheet):
    if sheet not in GENERIC_SHEETS:
        return err("허용되지 않은 시트")
    from store import SCHEMA
    rec = {h: request.json.get(h, "") for h in SCHEMA[sheet]}
    STORE.data[sheet].append(rec)
    STORE.save_sheet(sheet)
    return jsonify({"ok": True, "_idx": len(STORE.data[sheet]) - 1})


@app.route("/api/rows/<sheet>/<int:idx>", methods=["PUT"])
def rows_update(sheet, idx):
    if sheet not in GENERIC_SHEETS:
        return err("허용되지 않은 시트")
    if idx < 0 or idx >= len(STORE.data[sheet]):
        return err("행을 찾을 수 없습니다", 404)
    for k, v in request.json.items():
        if k in STORE.data[sheet][idx]:
            STORE.data[sheet][idx][k] = v
    STORE.save_sheet(sheet)
    return jsonify({"ok": True})


@app.route("/api/rows/<sheet>/<int:idx>", methods=["DELETE"])
def rows_delete(sheet, idx):
    if sheet not in GENERIC_SHEETS:
        return err("허용되지 않은 시트")
    if idx < 0 or idx >= len(STORE.data[sheet]):
        return err("행을 찾을 수 없습니다", 404)
    STORE.data[sheet].pop(idx)
    STORE.save_sheet(sheet)
    return jsonify({"ok": True})


# ================= 출결 =================
@app.route("/api/attendance")
def att_get():
    year = int(request.args.get("year", date.today().year))
    rows = [r for r in STORE.data["출결"] if int(r["연도"] or 0) == year]
    return jsonify({"ok": True, "rows": rows, "year": year})


@app.route("/api/attendance/mark", methods=["POST"])
def att_mark():
    p = request.json
    code, year, week, val = p["교인번호"], int(p["연도"]), int(p["주"]), p.get("값", "")
    row = next((r for r in STORE.data["출결"]
                if r["교인번호"] == code and int(r["연도"] or 0) == year), None)
    if not row:
        row = {h: "" for h in __import__("store").SCHEMA["출결"]}
        row["교인번호"] = code
        row["성명"] = STORE.member_name(code)
        row["연도"] = year
        STORE.data["출결"].append(row)
    row[f"주{week}"] = "1" if val else ""
    row["출석계"] = sum(1 for i in range(1, 54) if str(row.get(f"주{i}", "")).strip())
    STORE.save_file("출결DB")
    return jsonify({"ok": True, "출석계": row["출석계"]})


@app.route("/api/attendance/week", methods=["POST"])
def att_week():
    """한 주 전체 일괄 저장: {연도, 주, 출석: [교인번호...]}"""
    p = request.json
    year, week = int(p["연도"]), int(p["주"])
    present = set(p.get("출석", []))
    codes = present | {r["교인번호"] for r in STORE.data["출결"] if int(r["연도"] or 0) == year}
    from store import SCHEMA
    for code in codes:
        row = next((r for r in STORE.data["출결"]
                    if r["교인번호"] == code and int(r["연도"] or 0) == year), None)
        if not row:
            if code not in present:
                continue
            row = {h: "" for h in SCHEMA["출결"]}
            row["교인번호"] = code
            row["성명"] = STORE.member_name(code)
            row["연도"] = year
            STORE.data["출결"].append(row)
        row[f"주{week}"] = "1" if code in present else ""
        row["출석계"] = sum(1 for i in range(1, 54) if str(row.get(f"주{i}", "")).strip())
    STORE.save_file("출결DB")
    return jsonify({"ok": True})


# ================= 재정: 장부 =================
@app.route("/api/books", methods=["POST"])
def book_add():
    p = request.json
    year = str(p.get("연도") or date.today().year)
    seqs = [int(str(b["장부번호"])[4:6]) for b in STORE.data["장부"]
            if str(b["장부번호"])[:4] == year]
    yno = f"{year}{(max(seqs) + 1 if seqs else 1):02d}"
    book = {"장부번호": yno, "연도": year, "장부명": p.get("장부명") or f"{year}년도 예산",
            "시작일": p.get("시작일") or f"{year}-01-01", "종료일": p.get("종료일") or f"{year}-12-31",
            "수입표시레벨": 3, "지출표시레벨": 3, "비고": ""}
    STORE.data["장부"].append(book)
    # 계정과목 복사
    src = p.get("계정복사장부")
    if src:
        for a in STORE.accounts_of(src):
            na = dict(a)
            na["장부번호"] = yno
            if not p.get("예산유지"):
                na["예산액"] = ""
            na["참고액"] = ""
            STORE.data["계정과목"].append(na)
    # 전년이월 거래 자동 생성
    carry = p.get("이월금액")
    if carry:
        accs = STORE.accounts_of(yno)
        acc = next((a for a in accs if a["구분"] == "수입" and "이월" in str(a["목"]) + str(a["관"])), None)
        if not acc:
            acc = {"장부번호": yno, "구분": "수입", "계정코드": "990101",
                   "관": "기타수입", "항": "99", "목": "전년이월", "예산액": "", "참고액": ""}
            STORE.data["계정과목"].append(acc)
        trans = STORE.transactions(yno)
        trans.append({"번호": 1, "날짜": book["시작일"], "구분": "수입", "유형": "일반",
                      "계정코드": acc["계정코드"], "관": acc["관"], "항": acc["항"], "목": acc["목"],
                      "내역": "전년이월", "교인번호": "", "금액": int(carry), "비고": ""})
        STORE.save_transactions(yno)
    STORE.save_file("재정DB")
    return jsonify({"ok": True, "장부번호": yno})


@app.route("/api/books/<yno>", methods=["PUT"])
def book_update(yno):
    b = STORE.book(yno)
    if not b:
        return err("장부를 찾을 수 없습니다", 404)
    for k in ["장부명", "시작일", "종료일", "수입표시레벨", "지출표시레벨", "비고", "연도"]:
        if k in request.json:
            b[k] = request.json[k]
    STORE.save_file("재정DB")
    return jsonify({"ok": True})


@app.route("/api/books/<yno>", methods=["DELETE"])
def book_delete(yno):
    if STORE.transactions(yno):
        return err("거래내역이 있는 장부는 삭제할 수 없습니다. 거래를 먼저 정리하세요.")
    STORE.data["장부"] = [b for b in STORE.data["장부"] if str(b["장부번호"]) != yno]
    STORE.data["계정과목"] = [a for a in STORE.data["계정과목"] if str(a["장부번호"]) != yno]
    path = os.path.join(DATA_DIR, "거래내역", f"거래_{yno}.xlsx")
    if os.path.exists(path):
        os.remove(path)
    STORE.trans_cache.pop(yno, None)
    STORE.save_file("재정DB")
    return jsonify({"ok": True})


@app.route("/api/books/<yno>/summary")
def book_summary(yno):
    trans = STORE.transactions(yno)
    tin = sum(t["금액"] for t in trans if t["구분"] == "수입")
    tout = sum(t["금액"] for t in trans if t["구분"] == "지출")
    return jsonify({"ok": True, "수입": tin, "지출": tout, "잔액": tin - tout, "건수": len(trans)})


# ================= 재정: 계정과목 =================
@app.route("/api/accounts")
def accounts_list():
    yno = request.args.get("book")
    return jsonify({"ok": True, "rows": STORE.accounts_of(yno)})


@app.route("/api/accounts", methods=["POST"])
def account_add():
    p = request.json
    yno = str(p["장부번호"])
    code = str(p.get("계정코드") or "").strip()
    if not code:
        # 자동 채번: 같은 관이면 항 유지하며 목+1, 새 관이면 관+1
        exist = [a for a in STORE.accounts_of(yno) if a["구분"] == p["구분"]]
        same_gwan = [a for a in exist if a["관"] == p["관"]]
        if same_gwan:
            nums = [int(str(a["계정코드"])) for a in same_gwan if str(a["계정코드"]).isdigit()]
            code = f"{(max(nums) + 100 if nums else 10101):06d}"
        else:
            gwans = {str(a["계정코드"])[:2] for a in exist if str(a["계정코드"])[:2].isdigit()}
            nxt = max([int(g) for g in gwans], default=0) + 1
            code = f"{nxt:02d}0101"
    if any(a for a in STORE.accounts_of(yno) if a["구분"] == p["구분"] and str(a["계정코드"]) == code):
        return err(f"계정코드 {code}가 이미 존재합니다")
    rec = {"장부번호": yno, "구분": p["구분"], "계정코드": code, "관": p.get("관", ""),
           "항": p.get("항", ""), "목": p.get("목", ""), "예산액": p.get("예산액", ""),
           "참고액": p.get("참고액", "")}
    STORE.data["계정과목"].append(rec)
    STORE.save_file("재정DB")
    return jsonify({"ok": True, "계정코드": code})


@app.route("/api/accounts/update", methods=["POST"])
def account_update():
    p = request.json
    yno, gubun, code = str(p["장부번호"]), p["구분"], str(p["계정코드"])
    acc = next((a for a in STORE.data["계정과목"]
                if str(a["장부번호"]) == yno and a["구분"] == gubun and str(a["계정코드"]) == code), None)
    if not acc:
        return err("계정을 찾을 수 없습니다", 404)
    if p.get("삭제"):
        used = any(t for t in STORE.transactions(yno)
                   if t["구분"] == gubun and str(t["계정코드"]) == code)
        if used:
            return err("이 계정으로 입력된 거래가 있어 삭제할 수 없습니다.")
        STORE.data["계정과목"].remove(acc)
    else:
        old = (acc["관"], acc["항"], acc["목"])
        for k in ["관", "항", "목", "예산액", "참고액"]:
            if k in p:
                acc[k] = p[k]
        # 이름이 바뀌면 거래의 관/항/목도 동기화
        if old != (acc["관"], acc["항"], acc["목"]):
            trans = STORE.transactions(yno)
            changed = False
            for t in trans:
                if t["구분"] == gubun and str(t["계정코드"]) == code:
                    t["관"], t["항"], t["목"] = acc["관"], acc["항"], acc["목"]
                    changed = True
            if changed:
                STORE.save_transactions(yno)
    STORE.save_file("재정DB")
    return jsonify({"ok": True})


# ================= 재정: 거래 =================
@app.route("/api/transactions")
def trans_list():
    yno = request.args.get("book")
    if not yno:
        return err("장부를 지정하세요")
    rows = STORE.transactions(yno)
    f = request.args
    out = []
    for t in rows:
        if f.get("from") and str(t["날짜"]) < f["from"]:
            continue
        if f.get("to") and str(t["날짜"]) > f["to"]:
            continue
        if f.get("gubun") and t["구분"] != f["gubun"]:
            continue
        if f.get("account") and str(t["계정코드"]) != f["account"]:
            continue
        if f.get("q"):
            q = f["q"].lower()
            hay = f"{t['내역']}{t['관']}{t['항']}{t['목']}{t['교인번호']}".lower()
            if q not in hay:
                continue
        out.append(t)
    out.sort(key=lambda t: (str(t["날짜"]), t["번호"]))
    return jsonify({"ok": True, "rows": out})


@app.route("/api/transactions", methods=["POST"])
def trans_add():
    p = request.json
    yno = str(p["장부번호"])
    if not STORE.book(yno):
        return err("장부를 찾을 수 없습니다", 404)
    acc = next((a for a in STORE.accounts_of(yno)
                if a["구분"] == p["구분"] and str(a["계정코드"]) == str(p["계정코드"])), None)
    if not acc:
        return err("계정과목을 선택하세요")
    if not p.get("날짜"):
        return err("날짜를 입력하세요")
    amt = int(p.get("금액") or 0)
    if amt <= 0:
        return err("금액을 입력하세요")
    trans = STORE.transactions(yno)
    no = max([t["번호"] for t in trans], default=0) + 1
    rec = {"번호": no, "날짜": p["날짜"], "구분": p["구분"],
           "유형": p.get("유형") or ("개인" if p.get("교인번호") else "일반"),
           "계정코드": str(p["계정코드"]), "관": acc["관"], "항": acc["항"], "목": acc["목"],
           "내역": p.get("내역", ""), "교인번호": p.get("교인번호", ""), "금액": amt,
           "비고": p.get("비고", "")}
    trans.append(rec)
    STORE.mark_dirty_trans(yno)
    return jsonify({"ok": True, "번호": no})


@app.route("/api/transactions/<yno>/<int:no>", methods=["PUT"])
def trans_update(yno, no):
    p = request.json
    trans = STORE.transactions(yno)
    t = next((x for x in trans if x["번호"] == no), None)
    if not t:
        return err("거래를 찾을 수 없습니다", 404)
    if "계정코드" in p or "구분" in p:
        gubun = p.get("구분", t["구분"])
        code = str(p.get("계정코드", t["계정코드"]))
        acc = next((a for a in STORE.accounts_of(yno)
                    if a["구분"] == gubun and str(a["계정코드"]) == code), None)
        if not acc:
            return err("계정과목이 올바르지 않습니다")
        t["구분"], t["계정코드"] = gubun, code
        t["관"], t["항"], t["목"] = acc["관"], acc["항"], acc["목"]
    for k in ["날짜", "유형", "내역", "교인번호", "비고"]:
        if k in p:
            t[k] = p[k]
    if "금액" in p:
        t["금액"] = int(p["금액"] or 0)
    STORE.mark_dirty_trans(yno)
    return jsonify({"ok": True})


@app.route("/api/transactions/<yno>/<int:no>", methods=["DELETE"])
def trans_delete(yno, no):
    trans = STORE.transactions(yno)
    before = len(trans)
    STORE.trans_cache[yno] = [t for t in trans if t["번호"] != no]
    if len(STORE.trans_cache[yno]) == before:
        return err("거래를 찾을 수 없습니다", 404)
    STORE.mark_dirty_trans(yno)
    return jsonify({"ok": True})


# ================= 통계 =================
@app.route("/api/stats/dashboard")
def stats_dashboard():
    today = date.today()
    members = STORE.data["교인"]
    active = [m for m in members if is_active(m)]
    # 기본 장부: 올해 '예산' 장부
    books = STORE.books_sorted()
    cur = None
    for b in reversed(books):
        if str(b["연도"]) == str(today.year) and "예산" in str(b["장부명"]):
            cur = b
            break
    if not cur and books:
        cur = books[-1]
    fin = {"장부번호": "", "장부명": "", "수입": 0, "지출": 0, "잔액": 0, "월별": []}
    if cur:
        yno = str(cur["장부번호"])
        trans = STORE.transactions(yno)
        tin = sum(t["금액"] for t in trans if t["구분"] == "수입")
        tout = sum(t["금액"] for t in trans if t["구분"] == "지출")
        monthly = []
        for mth in range(1, 13):
            pre = f"{cur['연도']}-{mth:02d}"
            mi = sum(t["금액"] for t in trans if t["구분"] == "수입" and str(t["날짜"]).startswith(pre))
            mo = sum(t["금액"] for t in trans if t["구분"] == "지출" and str(t["날짜"]).startswith(pre))
            monthly.append({"월": mth, "수입": mi, "지출": mo})
        recent = sorted(trans, key=lambda t: (str(t["날짜"]), t["번호"]), reverse=True)[:8]
        fin = {"장부번호": yno, "장부명": cur["장부명"], "수입": tin, "지출": tout,
               "잔액": tin - tout, "월별": monthly, "최근거래": recent}
    # 이번 달 생일
    mm = f"-{today.month:02d}-"
    birthdays = [{"교인번호": m["교인번호"], "성명": m["성명"], "생일": m["생일"], "직분": m["직분"]}
                 for m in active if mm in str(m["생일"])]
    birthdays.sort(key=lambda b: str(b["생일"])[5:])
    # 최근 심방
    visits = sorted(STORE.data["심방"], key=lambda r: str(r["심방일"]), reverse=True)[:5]
    # 올해 출석 추이 (최근 12주)
    att = [r for r in STORE.data["출결"] if str(r["연도"]) == str(today.year)]
    weekly = []
    for w in range(1, 54):
        n = sum(1 for r in att if str(r.get(f"주{w}", "")).strip())
        weekly.append(n)
    last_w = max([i + 1 for i, n in enumerate(weekly) if n], default=0)
    return jsonify({"ok": True, "재적교인": len(active), "전체교인": len(members),
                    "가족수": len(STORE.data["가족"]), "재정": fin, "생일자": birthdays,
                    "최근심방": visits, "주별출석": weekly, "최근주차": last_w})


@app.route("/api/stats/members")
def stats_members():
    members = [m for m in STORE.data["교인"] if is_active(m)]
    today = date.today()

    def count_by(key):
        c = {}
        for m in members:
            k = str(m[key]).strip() or "(미입력)"
            c[k] = c.get(k, 0) + 1
        return sorted(c.items(), key=lambda x: -x[1])

    ages = {"~10": 0, "11~20": 0, "21~30": 0, "31~40": 0, "41~50": 0,
            "51~60": 0, "61~70": 0, "71~": 0, "(미입력)": 0}
    for m in members:
        b = str(m["생일"])
        if len(b) == 10:
            age = today.year - int(b[:4])
            if age <= 10: ages["~10"] += 1
            elif age <= 20: ages["11~20"] += 1
            elif age <= 30: ages["21~30"] += 1
            elif age <= 40: ages["31~40"] += 1
            elif age <= 50: ages["41~50"] += 1
            elif age <= 60: ages["51~60"] += 1
            elif age <= 70: ages["61~70"] += 1
            else: ages["71~"] += 1
        else:
            ages["(미입력)"] += 1
    # 연도별 등록 추이
    reg = {}
    for m in STORE.data["교인"]:
        y = str(m["등록일"])[:4]
        if y.isdigit():
            reg[y] = reg.get(y, 0) + 1
    jj = {}
    for m in STORE.data["교인"]:
        k = str(m["재적구분"]).strip() or "(미입력)"
        jj[k] = jj.get(k, 0) + 1
    return jsonify({"ok": True, "성별": count_by("성별"), "직분": count_by("직분"),
                    "신급": count_by("신급"), "구역": count_by("구역번호"),
                    "기관": count_by("소속기관"), "재적": sorted(jj.items(), key=lambda x: -x[1]),
                    "연령": list(ages.items()), "등록추이": sorted(reg.items())})


@app.route("/api/stats/finance")
def stats_finance():
    yno = request.args.get("book")
    if not yno:
        return err("장부를 지정하세요")
    book = STORE.book(yno)
    trans = STORE.transactions(yno)
    accounts = STORE.accounts_of(yno)
    # 월별
    monthly = {}
    for t in trans:
        ym = str(t["날짜"])[:7]
        monthly.setdefault(ym, {"수입": 0, "지출": 0})
        monthly[ym][t["구분"]] += t["금액"]
    # 관별
    def by_gwan(gubun):
        c = {}
        for t in trans:
            if t["구분"] == gubun:
                c[t["관"] or "(없음)"] = c.get(t["관"] or "(없음)", 0) + t["금액"]
        return sorted(c.items(), key=lambda x: -x[1])
    # 예산대비
    bud = []
    for a in accounts:
        actual = sum(t["금액"] for t in trans
                     if t["구분"] == a["구분"] and str(t["계정코드"]) == str(a["계정코드"]))
        budget = int(a["예산액"]) if str(a["예산액"]).strip().lstrip("-").isdigit() else 0
        if budget or actual:
            bud.append({"구분": a["구분"], "계정코드": a["계정코드"], "관": a["관"], "항": a["항"],
                        "목": a["목"], "예산": budget, "실적": actual})
    return jsonify({"ok": True, "장부": book,
                    "월별": [{"월": k, **v} for k, v in sorted(monthly.items())],
                    "수입관별": by_gwan("수입"), "지출관별": by_gwan("지출"), "예산대비": bud})


@app.route("/api/stats/attendance")
def stats_attendance():
    year = int(request.args.get("year", date.today().year))
    rows = [r for r in STORE.data["출결"] if int(r["연도"] or 0) == year]
    weekly = [sum(1 for r in rows if str(r.get(f"주{w}", "")).strip()) for w in range(1, 54)]
    ranking = sorted([{"교인번호": r["교인번호"], "성명": r["성명"] or STORE.member_name(r["교인번호"]),
                       "출석계": int(r["출석계"] or 0)} for r in rows],
                     key=lambda x: -x["출석계"])
    return jsonify({"ok": True, "주별": weekly, "순위": ranking, "연도": year})


# ================= 보고서 =================
@app.route("/api/reports/<rtype>", methods=["POST"])
def report_gen(rtype):
    fname = reports.generate(rtype, request.json or {})
    return jsonify({"ok": True, "file": fname})


@app.route("/download/<path:fname>")
def download(fname):
    return send_from_directory(REPORT_DIR, fname, as_attachment=True)


@app.route("/api/reports/list")
def report_list():
    files = []
    for f in sorted(os.listdir(REPORT_DIR), reverse=True):
        if f.endswith(".xlsx"):
            p = os.path.join(REPORT_DIR, f)
            files.append({"파일": f, "크기": os.path.getsize(p),
                          "시각": datetime.fromtimestamp(os.path.getmtime(p)).strftime("%Y-%m-%d %H:%M")})
    return jsonify({"ok": True, "rows": files[:100]})


# ================= 설정/백업 =================
@app.route("/api/settings", methods=["PUT"])
def settings_update():
    for k, v in request.json.items():
        STORE.set_setting(k, v)
    STORE.save_file("설정DB")
    return jsonify({"ok": True})


@app.route("/api/flush", methods=["POST", "GET"])
def flush():
    errs = STORE.flush_all()
    if errs:
        return jsonify({"ok": False, "error": " / ".join(errs)}), 500
    return jsonify({"ok": True})


@app.route("/api/setup/status")
def setup_status():
    return jsonify({"ok": True,
                    "교인": len(STORE.data.get("교인", [])),
                    "장부": len(STORE.data.get("장부", [])),
                    "계정과목": len(STORE.data.get("계정과목", [])),
                    "비어있음": not STORE.data.get("교인") and not STORE.data.get("계정과목")})


@app.route("/api/setup/template")
def setup_template():
    path = setup_excel.make_template()
    return send_file(path, as_attachment=True, download_name="초기설정_서식.xlsx")


@app.route("/api/setup/import", methods=["POST"])
def setup_import():
    f = request.files.get("file")
    if not f or not f.filename:
        return err("작성한 엑셀 서식 파일을 선택하세요")
    if not f.filename.lower().endswith((".xlsx", ".xlsm")):
        return err("엑셀 파일(.xlsx)만 올릴 수 있습니다")
    import tempfile
    tmp = os.path.join(tempfile.gettempdir(), "church_setup_upload.xlsx")
    f.save(tmp)
    overwrite = str(request.form.get("overwrite", "")).lower() in ("1", "true", "y", "on")
    keep = str(request.form.get("keep_samples", "")).lower() in ("1", "true", "y", "on")
    try:
        result = setup_excel.import_workbook(tmp, overwrite=overwrite, keep_samples=keep)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    ensure_users()
    return jsonify({"ok": True, **result})


@app.route("/api/import", methods=["POST"])
def import_backup_route():
    f = request.files.get("file")
    if not f or not f.filename:
        return err("백업 파일을 선택하세요")
    if not f.filename.lower().endswith((".rar", ".zip")):
        return err("rar 또는 zip 파일만 가져올 수 있습니다")
    import tempfile
    tmp = os.path.join(tempfile.gettempdir(), "sc2000_upload" + os.path.splitext(f.filename)[1].lower())
    f.save(tmp)
    try:
        result = importer.import_backup(tmp)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    ensure_users()
    return jsonify({"ok": True, **result})


@app.route("/api/backup", methods=["POST"])
def backup():
    return jsonify({"ok": True, "file": STORE.backup()})


@app.route("/api/reload", methods=["POST"])
def reload_data():
    STORE.reload()
    return jsonify({"ok": True})


def open_browser():
    webbrowser.open(f"http://127.0.0.1:{PORT}")


URL = f"http://127.0.0.1:{PORT}"


def _run_server_thread():
    t = threading.Thread(target=lambda: app.run(host="127.0.0.1", port=PORT, threaded=True,
                                                debug=False, use_reloader=False), daemon=True)
    t.start()
    import urllib.request
    for _ in range(60):
        try:
            urllib.request.urlopen(URL + "/api/bootstrap", timeout=1)
            return t
        except Exception:
            import time
            time.sleep(0.3)
    return t


def _windows_version():
    """(major, minor) e.g. Win7=(6,1). Non-Windows → (0,0)."""
    if sys.platform != "win32":
        return (0, 0)
    try:
        v = sys.getwindowsversion()
        return (int(v.major), int(v.minor))
    except Exception:
        return (0, 0)


def _is_legacy_windows():
    """Windows 7 / 8 / Server 2008~2012 계열 — WebView2 없는 환경이 많음"""
    maj, minor = _windows_version()
    return maj > 0 and (maj < 6 or (maj == 6 and minor <= 3))


def _find_app_browser():
    """엣지/크롬 실행파일 탐색 (앱 모드 창용). Win7은 IE도 후보."""
    import shutil as sh
    cands = []
    for env in ("ProgramFiles", "ProgramFiles(x86)", "LocalAppData"):
        base = os.environ.get(env)
        if base:
            cands += [
                os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"),
                os.path.join(base, "Google", "Chrome", "Application", "chrome.exe"),
                os.path.join(base, "Internet Explorer", "iexplore.exe"),
            ]
    windir = os.environ.get("WINDIR", r"C:\Windows")
    cands.append(os.path.join(windir, "System32", "iexplore.exe"))
    cands.append(os.path.join(windir, "iexplore.exe"))
    which = getattr(sh, "which", None)
    if which:
        for name in ("msedge", "chrome", "chromium", "chromium-browser", "iexplore"):
            p = which(name)
            if p:
                cands.append(p)
    for c in cands:
        if c and os.path.exists(c):
            return c
    return None


def _open_in_browser(url):
    """가능하면 Chromium 계열 앱모드, 아니면 IE/기본 브라우저."""
    browser = _find_app_browser()
    if browser:
        name = os.path.basename(browser).lower()
        try:
            import subprocess, tempfile
            if name in ("msedge.exe", "chrome.exe", "chromium.exe"):
                profile = os.path.join(tempfile.gettempdir(), "church_app_profile")
                return subprocess.Popen([
                    browser, "--app=%s" % url, "--user-data-dir=%s" % profile,
                    "--no-first-run", "--no-default-browser-check",
                    "--window-size=1320,860",
                ])
            # Internet Explorer / other
            return subprocess.Popen([browser, url])
        except Exception:
            pass
    webbrowser.open(url)
    return None


def _already_running():
    import urllib.request
    try:
        urllib.request.urlopen(URL + "/api/bootstrap", timeout=1)
        return True
    except Exception:
        return False


ICON_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "icon.ico")


def _apply_windows_icon(title="교회관리 프로그램"):
    """작업표시줄/창 아이콘을 프로그램 아이콘으로 교체 (윈도우 전용)"""
    if sys.platform != "win32" or not os.path.exists(ICON_PATH):
        return
    import ctypes, time

    def worker():
        try:
            user32 = ctypes.windll.user32
            hicon = user32.LoadImageW(None, ICON_PATH, 1, 0, 0, 0x00000010)  # IMAGE_ICON, LR_LOADFROMFILE
            if not hicon:
                return
            for _ in range(40):  # 최대 20초 동안 창 탐색
                hwnd = user32.FindWindowW(None, title)
                if hwnd:
                    user32.SendMessageW(hwnd, 0x0080, 0, hicon)  # WM_SETICON (small)
                    user32.SendMessageW(hwnd, 0x0080, 1, hicon)  # WM_SETICON (big)
                    return
                time.sleep(0.5)
        except Exception:
            pass

    threading.Thread(target=worker, daemon=True).start()


def run_browser():
    """브라우저만 사용 (Windows 7 등 WebView2 없는 환경용)."""
    if _already_running():
        print("이미 실행 중인 프로그램이 있어 창만 엽니다.")
        _open_in_browser(URL)
        return
    _run_server_thread()
    print("브라우저에서 엽니다: %s" % URL)
    proc = _open_in_browser(URL)
    try:
        if proc is not None:
            proc.wait()
        else:
            print("이 검은 창을 닫으면 프로그램이 종료됩니다.")
            threading.Event().wait()
    except KeyboardInterrupt:
        pass
    errs = STORE.flush_all()
    for e in errs:
        print("[저장 오류]", e)


def run_desktop():
    """별도 앱 창: pywebview → 엣지/크롬 앱모드 → IE/기본 브라우저.
    Windows 7 계열은 처음부터 브라우저 경로를 씁니다."""
    if _is_legacy_windows() or "--browser" in sys.argv:
        return run_browser()
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ChurchManager.App.1")
        except Exception:
            pass
    if _already_running():
        print("이미 실행 중인 프로그램이 있어 창만 엽니다.")
    else:
        _run_server_thread()
    try:
        import webview  # pywebview (optional; often missing on Win7)
        webview.create_window("교회관리 프로그램", URL, width=1320, height=860,
                              min_size=(1024, 700))
        _apply_windows_icon()
        try:
            webview.start(icon=ICON_PATH)
        except TypeError:
            webview.start()
    except Exception:
        print("네이티브 창을 쓸 수 없어 브라우저로 실행합니다.")
        proc = _open_in_browser(URL)
        try:
            if proc is not None:
                proc.wait()
            else:
                print("이 검은 창을 닫으면 프로그램이 종료됩니다.")
                threading.Event().wait()
        except KeyboardInterrupt:
            pass
    errs = STORE.flush_all()
    for e in errs:
        print("[저장 오류]", e)


def ensure_data_files():
    """첫 실행: 데이터 파일이 없으면 빈 틀을 만든다"""
    import store as _st
    created = []
    for fname in _st.FILES:
        path = os.path.join(DATA_DIR, fname + ".xlsx")
        if not os.path.exists(path):
            try:
                STORE.save_file(fname)
                created.append(fname)
            except Exception:
                pass
    if created:
        print("데이터 파일 생성:", ", ".join(created))
    ensure_users()


if __name__ == "__main__":
    import atexit
    atexit.register(STORE.flush_all)
    ensure_data_files()
    if "--browser" in sys.argv:
        print("교회관리 프로그램을 시작합니다... (브라우저 모드)")
        run_browser()
    elif "--desktop" in sys.argv:
        print("교회관리 프로그램을 시작합니다...")
        run_desktop()
    else:
        if "--no-browser" not in sys.argv:
            threading.Timer(0.8, open_browser).start()
        print("교회관리 프로그램이 시작되었습니다: %s" % URL)
        print("이 창을 닫으면 프로그램이 종료됩니다.")
        app.run(host="127.0.0.1", port=PORT, debug=False, threaded=True)
# EOF-server
