# -*- coding: utf-8 -*-
"""교회관리 프로그램 로컬 서버"""
import os, sys, re, json, time, shutil, zipfile, tempfile, threading, traceback, webbrowser
from datetime import date, datetime, timedelta
from flask import Flask, jsonify, request, send_from_directory, send_file, session
from werkzeug.security import generate_password_hash, check_password_hash

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import store
from store import (STORE, DATA_DIR, REPORT_DIR, BACKUP_DIR, PHOTO_DIR, BASE, SCHEMA, SHEET_FILE,
                   is_active, to_int, new_id, norm_date)
import util
import finance
import bulk
import reports
import receipt
import printview
import importer
import sc2000
import setup_excel

APP_VERSION = "2.3.0"
app = Flask(__name__, static_folder="static", static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = 300 * 1024 * 1024
app.config["SESSION_COOKIE_SAMESITE"] = "Strict"


def _session_key():
    """설치마다 다른 세션 키를 데이터 폴더에 보관"""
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
PORT = int(os.environ.get("CHURCH_PORT", "8399"))
URL = f"http://127.0.0.1:{PORT}"


class UserError(Exception):
    """사용자에게 그대로 보여줄 오류"""


def err(msg, code=400):
    return jsonify({"ok": False, "error": str(msg)}), code


def ok(**kw):
    return jsonify({"ok": True, **kw})


def body():
    return request.get_json(silent=True) or {}


def html_page(text, code=200):
    resp = app.response_class(text, status=code, mimetype="text/html")
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.errorhandler(Exception)
def handle_error(e):
    from werkzeug.exceptions import HTTPException
    if isinstance(e, HTTPException):
        return err(e.description or str(e), e.code or 500)
    if isinstance(e, (UserError, PermissionError, bulk.BulkError)):
        return err(e, 400)
    traceback.print_exc()
    msg = str(e)
    if isinstance(e, (ValueError, RuntimeError)) and util.has_hangul(msg):
        return err(msg, 400)
    return err("처리 중 문제가 생겼습니다. 입력값을 확인하고 다시 시도해 주세요. "
               f"계속되면 실행로그.txt 를 확인하세요. ({type(e).__name__})", 500)


# ================= 메뉴·권한 =================
VIEW_LABELS = {
    "dashboard": "대시보드", "entry": "수입·지출 입력", "ledger": "금전출납부", "accounts": "계정과목·예산",
    "books": "장부관리", "finview": "재정 현황(계표·예산·전년대비)", "finstats": "재정통계",
    "members": "교인관리", "family": "가족·구역", "attendance": "출결관리", "pastoral": "심방·이력·기도",
    "org": "조직관리", "memstats": "교인·출석통계", "calendar": "일정·생일",
    "reports": "보고서 센터", "settings": "설정·기초코드·비품",
}
ALL_VIEWS = list(VIEW_LABELS)
FIN = {"entry", "ledger", "accounts", "books", "finview", "finstats"}
MEM = {"members", "family", "attendance", "pastoral", "org", "memstats", "calendar"}
PASTORAL = {"pastoral", "members"}

DEFAULT_USERS = [
    {"아이디": "pastor", "비밀번호": "pastor", "권한": "마스터", "이름": "목회자", "메뉴권한": "", "변경필요": "1"},
    {"아이디": "income", "비밀번호": "income", "권한": "일반", "이름": "재정부",
     "메뉴권한": "dashboard,entry,ledger,accounts,books,finview,finstats,reports", "변경필요": "1"},
]


def _is_hash(pw):
    return isinstance(pw, str) and (pw.startswith("pbkdf2:") or pw.startswith("scrypt:"))


def hash_pw(pw):
    return generate_password_hash(str(pw), method="pbkdf2:sha256", salt_length=16)


def ensure_users():
    """사용자 시트 준비: 없으면 기본 계정, 평문 비밀번호는 암호화"""
    users = STORE.data.setdefault("사용자", [])
    changed = False
    if not users:
        for u in DEFAULT_USERS:
            r = dict(u, _id=new_id())
            users.append(r)
        changed = True
    for u in users:
        pw = u.get("비밀번호", "")
        if not _is_hash(pw):
            if str(pw) == str(u.get("아이디")):
                u["변경필요"] = "1"
            u["비밀번호"] = hash_pw(pw)
            changed = True
        if str(u.get("권한", "")).strip() == "재정" and not u.get("메뉴권한"):  # 구버전 호환
            u["권한"] = "일반"
            u["메뉴권한"] = ",".join(sorted(FIN | {"reports", "dashboard"}))
            changed = True
    if changed:
        try:
            STORE.save_file("설정DB")
        except Exception:
            traceback.print_exc()


def user_views(u):
    if str(u.get("권한", "")).strip() == "마스터":
        return list(ALL_VIEWS)
    raw = str(u.get("메뉴권한", "") or "")
    views = [v.strip() for v in raw.replace(";", ",").split(",") if v.strip() in ALL_VIEWS]
    if "finstats" in views and "finview" not in views and ({"accounts", "books"} & set(views)):
        views.append("finview")
    return views


def menus():
    return set(session.get("메뉴") or [])


def is_master():
    return session.get("권한") == "마스터"


def can(need):
    """need: set(메뉴) | 'any' | 'master'"""
    if not session.get("아이디"):
        return False
    if is_master() or need == "any":
        return True
    if need == "master":
        return False
    return bool(menus() & need)


OPEN = {"/api/login", "/api/bootstrap", "/api/ping"}

# (메서드 집합, 경로 앞부분, 필요 권한) — 위에서부터 처음 맞는 규칙 적용. 맞는 규칙이 없으면 마스터만.
RULES = [
    ({"GET", "POST"}, "/api/logout", "any"),
    ({"POST"}, "/api/password", "any"),
    ({"POST", "GET"}, "/api/flush", "any"),
    ({"GET"}, "/api/status", "any"),
    ({"POST"}, "/api/backup", "any"),
    ({"GET"}, "/api/stats/dashboard", {"dashboard"}),
    ({"GET"}, "/api/stats/members", {"memstats", "members"}),
    ({"GET"}, "/api/stats/attendance", {"memstats", "attendance"}),
    ({"GET"}, "/api/stats/finance", FIN),
    ({"POST"}, "/api/fin/import", {"entry", "ledger"}),
    ({"GET"}, "/api/fin/", FIN),
    ({"GET"}, "/api/members/lookup", FIN | MEM),
    ({"GET"}, "/api/members", MEM | {"org"}),
    ({"POST"}, "/api/members/export", {"members"}),
    ({"POST", "PUT", "DELETE"}, "/api/members", {"members", "org"}),
    ({"POST"}, "/api/bunga", {"members"}),
    ({"GET"}, "/photo/", MEM),
    ({"GET", "POST"}, "/api/attendance", {"attendance", "memstats"}),
    ({"GET"}, "/api/meetings", "any"),
    ({"GET"}, "/api/calendar", {"calendar", "dashboard", "members"}),
    ({"GET"}, "/api/birthdays", {"calendar", "dashboard", "members"}),
    ({"GET", "POST", "PUT", "DELETE"}, "/api/transactions", {"entry", "ledger"}),
    ({"GET"}, "/api/accounts", FIN),
    ({"POST", "PUT", "DELETE"}, "/api/accounts", {"accounts"}),
    ({"GET"}, "/api/books", FIN),
    ({"POST", "PUT", "DELETE"}, "/api/books", {"books"}),
    ({"GET"}, "/api/reports/list", {"reports"} | FIN | MEM),
    ({"POST"}, "/api/reports/", "check"),
    ({"POST"}, "/api/receipt/", "check"),
    ({"GET"}, "/download/", "check"),
    ({"GET"}, "/print/", "check"),
    ({"GET"}, "/api/rows/심방", PASTORAL),
    ({"GET"}, "/api/rows/기도", PASTORAL),
    ({"GET"}, "/api/rows/이력", PASTORAL | {"org"}),
    ({"GET"}, "/api/rows/구역", MEM | FIN),
    ({"GET"}, "/api/rows/가족", MEM),
    ({"GET"}, "/api/rows/분가", {"members", "family"}),
    ({"GET"}, "/api/rows/비품", {"settings"}),
    ({"GET"}, "/api/rows/행사연혁", {"settings", "calendar"}),
    ({"GET"}, "/api/rows/기초코드", "any"),
    ({"GET"}, "/api/rows/기념일", {"settings", "calendar"}),
    ({"GET", "DELETE"}, "/api/rows/자동분류", {"entry", "ledger"}),
    ({"POST", "PUT", "DELETE"}, "/api/rows/심방", PASTORAL),
    ({"POST", "PUT", "DELETE"}, "/api/rows/기도", PASTORAL),
    ({"POST", "PUT", "DELETE"}, "/api/rows/이력", PASTORAL | {"org"}),
    ({"POST", "PUT", "DELETE"}, "/api/rows/구역", {"family"}),
    ({"POST", "PUT", "DELETE"}, "/api/rows/행사연혁", {"settings", "calendar"}),
    ({"POST", "PUT", "DELETE"}, "/api/rows/기념일", {"settings", "calendar"}),
    ({"POST", "PUT", "DELETE"}, "/api/rows/비품", {"settings"}),
    ({"POST", "PUT", "DELETE"}, "/api/rows/기초코드", {"settings"}),
    ({"GET"}, "/api/settings/public", "any"),
]


def rule_for(method, path):
    for methods, prefix, need in RULES:
        if method in methods and path.startswith(prefix):
            return need
    return "master"


@app.before_request
def auth_gate():
    p = request.path
    if not (p.startswith("/api/") or p.startswith("/download/") or p.startswith("/photo/") or p.startswith("/print/")):
        return
    if p in OPEN:
        return
    if not session.get("아이디"):
        if p.startswith("/print/"):
            return html_page(printview.error_page("프로그램에 먼저 로그인해 주세요.", "로그인이 필요합니다"), 401)
        return err("로그인이 필요합니다", 401)
    if session.get("변경필요") and p not in ("/api/password", "/api/logout", "/api/flush"):
        if request.method != "GET":
            return err("먼저 비밀번호를 바꿔 주세요", 403)
    need = rule_for(request.method, p)
    if need == "check":  # 보고서·다운로드는 해당 함수에서 판단
        return
    if not can(need):
        return err("이 기능을 사용할 권한이 없습니다", 403)


# ================= 로그인 =================
@app.route("/api/ping")
def ping():
    return ok(version=APP_VERSION)


@app.route("/api/login", methods=["POST"])
def login():
    p = body()
    uid = str(p.get("아이디", "")).strip()
    pw = str(p.get("비밀번호", ""))
    ensure_users()
    for u in STORE.data["사용자"]:
        if str(u["아이디"]).strip() == uid and check_password_hash(str(u["비밀번호"]), pw):
            session.clear()
            session["아이디"] = uid
            session["권한"] = "마스터" if str(u["권한"]).strip() == "마스터" else "일반"
            session["이름"] = u.get("이름") or uid
            session["메뉴"] = user_views(u)
            session["변경필요"] = bool(str(u.get("변경필요", "")).strip())
            return ok(권한=session["권한"], 이름=session["이름"], 메뉴=session["메뉴"],
                      변경필요=session["변경필요"])
    return err("아이디 또는 비밀번호가 올바르지 않습니다", 401)


@app.route("/api/logout", methods=["POST", "GET"])
def logout():
    session.clear()
    return ok()


@app.route("/api/password", methods=["POST"])
def change_password():
    p = body()
    u = next((x for x in STORE.data["사용자"] if str(x["아이디"]) == session.get("아이디")), None)
    if not u:
        return err("계정을 찾을 수 없습니다", 404)
    if not check_password_hash(str(u["비밀번호"]), str(p.get("현재", ""))):
        return err("현재 비밀번호가 올바르지 않습니다")
    new = str(p.get("새비밀번호", ""))
    if len(new) < 4:
        return err("새 비밀번호는 4자 이상으로 정하세요")
    if new == str(u["아이디"]) or new == str(p.get("현재", "")):
        return err("아이디나 이전 비밀번호와 다른 비밀번호를 쓰세요")
    u["비밀번호"] = hash_pw(new)
    u["변경필요"] = ""
    STORE.save_file("설정DB")
    session["변경필요"] = False
    return ok()


# ================= 부트스트랩 =================
LIGHT_MEMBER = ["교인번호", "성명", "가족번호", "가족관계", "재적구분", "구역번호", "직분"]
FULL_MEMBER = LIGHT_MEMBER + ["성별", "생일", "양음", "신급", "소속기관", "휴대폰", "등록일", "주소",
                              "봉사부서1", "봉사부서2", "봉사부서3", "교육과정1", "교육과정2", "교육과정3", "결혼기념일"]


@app.route("/api/bootstrap")
def bootstrap():
    ensure_users()
    if not session.get("권한"):
        return ok(로그인필요=True, 교회명=STORE.setting("교회명", "교회관리 프로그램"))
    mem_ok = can(MEM)
    fields = FULL_MEMBER if mem_ok else LIGHT_MEMBER
    members = [{k: m.get(k, "") for k in fields} for m in STORE.data["교인"]]
    return ok(
        version=APP_VERSION,
        사용자={"아이디": session.get("아이디"), "권한": session.get("권한"), "이름": session.get("이름"),
               "메뉴": session.get("메뉴") or [], "변경필요": session.get("변경필요", False)},
        메뉴이름=VIEW_LABELS,
        설정={r["항목"]: r["값"] for r in STORE.data["교회정보"]},
        기초코드=STORE.data["기초코드"],
        구역=STORE.data["구역"],
        장부=STORE.books_sorted() if can(FIN) else [],
        교인=members,
        가족=STORE.data["가족"] if mem_ok else [],
        모임=STORE.meetings(),
        경고=STORE.load_warnings[:20] if is_master() else [],
        오늘=date.today().isoformat(),
    )


# ================= 교인 =================
TRACKED = [  # (교인 열, 이력 구분)
    ("구역번호", "구역변경"), ("학력", "학력변경"), ("신급", "신급변경"), ("직분", "직분임명"),
    ("소속기관", "기관임명"), ("봉사부서1", "봉사부서임명"), ("봉사부서2", "봉사부서임명"),
    ("봉사부서3", "봉사부서임명"), ("교육과정1", "교육훈련기관임명"), ("교육과정2", "교육훈련기관임명"),
    ("교육과정3", "교육훈련기관임명"),
]


def area_label(ano):
    a = next((x for x in STORE.data["구역"] if str(x["구역번호"]) == str(ano)), None)
    return f"{a['교구']}/{a['구역']}" if a else str(ano or "")


@app.route("/api/members")
def members_list():
    return ok(rows=STORE.data["교인"])


@app.route("/api/members/lookup")
def members_lookup():
    """헌금 입력용 교인 찾기 (최소 정보)"""
    q = str(request.args.get("q", "")).strip()
    rows = [m for m in STORE.data["교인"] if q and (q in m["성명"] or q in m["교인번호"])]
    return ok(rows=[{k: m.get(k, "") for k in LIGHT_MEMBER} for m in rows[:30]])


@app.route("/api/members/<code>")
def member_get(code):
    m = STORE.member(code)
    if not m:
        return err("교인을 찾을 수 없습니다", 404)
    pastoral_ok = can(PASTORAL)
    fam = [{k: x.get(k, "") for k in ("교인번호", "성명", "가족관계", "생일", "신급", "직분", "재적구분", "휴대폰")}
           for x in STORE.data["교인"] if x["가족번호"] == m["가족번호"]]
    att = {}
    for r in STORE.data["출결"]:
        if r["교인번호"] == code:
            att.setdefault(r["연도"], {})[r["모임"]] = r["출석계"]
    rel = {
        "가족": sorted(fam, key=lambda x: x["교인번호"]),
        "심방": sorted([r for r in STORE.data["심방"] if r["교인번호"] == code],
                     key=lambda r: str(r["심방일"]), reverse=True) if pastoral_ok else None,
        "이력": sorted([r for r in STORE.data["이력"] if r["교인번호"] == code],
                     key=lambda r: str(r["일자"]), reverse=True),
        "기도": sorted([r for r in STORE.data["기도"] if r["교인번호"] == code],
                     key=lambda r: str(r["일자"]), reverse=True) if pastoral_ok else None,
        "출결": [{"연도": y, "모임": mt, "출석": c} for y in sorted(att, reverse=True)
               for mt, c in sorted(att[y].items())],
        "헌금": member_offering_years(code) if can(FIN) else None,
    }
    return ok(row=m, 관련=rel)


def member_offering_years(code):
    years = {}
    for yno, t in STORE.all_transactions():
        if t["교인번호"] == code and t["구분"] == "수입":
            y = str(t["날짜"])[:4]
            v = years.setdefault(y, {"연도": y, "건수": 0, "합계": 0})
            v["건수"] += 1
            v["합계"] += t["금액"]
    return sorted(years.values(), key=lambda v: v["연도"], reverse=True)


@app.route("/api/members/<code>/offerings")
def member_offerings(code):
    if not can(FIN):
        return err("헌금 내역을 볼 권한이 없습니다", 403)
    year = str(request.args.get("year", ""))
    rows = []
    for yno, t in STORE.all_transactions():
        if t["교인번호"] == code and t["구분"] == "수입" and str(t["날짜"]).startswith(year):
            b = STORE.book(yno)
            rows.append({"날짜": t["날짜"], "장부": b["장부명"] if b else yno, "관": t["관"], "목": t["목"],
                         "내역": t["내역"], "금액": t["금액"]})
    rows.sort(key=lambda r: str(r["날짜"]))
    return ok(rows=rows, 합계=sum(r["금액"] for r in rows))


def next_member_code(fcode, taken=None):
    taken = taken or set()
    seqs = [int(m["교인번호"][4:6]) for m in STORE.data["교인"]
            if m["교인번호"][:4] == fcode and len(m["교인번호"]) == 6 and m["교인번호"][4:6].isdigit()]
    seqs += [int(c[4:6]) for c in taken if c[:4] == fcode]
    return f"{fcode}{(max(seqs) + 1 if seqs else 1):02d}"


def next_family_code():
    used = {int(f["가족번호"]) for f in STORE.data["가족"] if str(f["가족번호"]).isdigit()}
    used |= {int(m["가족번호"]) for m in STORE.data["교인"] if str(m["가족번호"]).isdigit()}
    n = (max(used) + 1) if used else 1
    if n > 9999:
        n = next(i for i in range(1, 10000) if i not in used)
    return f"{n:04d}"


def sync_family(fcode):
    members = [m for m in STORE.data["교인"] if m["가족번호"] == fcode]
    fam = next((f for f in STORE.data["가족"] if str(f["가족번호"]) == fcode), None)
    if not members:
        if fam and not fam.get("가족사항"):
            STORE.data["가족"].remove(fam)
        elif fam:
            fam["가족수"] = 0
        return
    if not fam:
        fam = {"가족번호": fcode, "대표성도": "", "가족수": 0, "사진경로": "", "가족사항": "", "_id": new_id()}
        STORE.data["가족"].append(fam)
    fam["가족수"] = sum(1 for m in members if m["재적구분"] != "과거교인")
    head = next((m for m in members if m["가족관계"] == "본인"), None) or sorted(members, key=lambda m: m["교인번호"])[0]
    if not fam["대표성도"] or not any(m["성명"] == fam["대표성도"] for m in members):
        fam["대표성도"] = head["성명"]


def rename_codes(mapping):
    """교인번호 일괄 변경 — 거래·출결·심방·이력·기도·영수증까지 모두 바꾼다."""
    mapping = {o: n for o, n in mapping.items() if o and n and o != n}
    if not mapping:
        return
    for m in STORE.data["교인"]:
        if m["교인번호"] in mapping:
            m["교인번호"] = mapping[m["교인번호"]]
    for sh in ("출결", "심방", "이력", "기도", "영수증발급"):
        for r in STORE.data.get(sh, []):
            if r.get("교인번호") in mapping:
                r["교인번호"] = mapping[r["교인번호"]]
            if sh == "영수증발급" and receipt.merged_codes(r):   # 비고에 적힌 합산 가족의 번호
                r["비고"] = "합산: " + ", ".join(mapping.get(c, c) for c in receipt.merged_codes(r))
    changed = []
    for b in STORE.books_sorted():
        yno = str(b["장부번호"])
        hit = False
        for t in STORE.transactions(yno):
            if t["교인번호"] in mapping:
                t["교인번호"] = mapping[t["교인번호"]]
                hit = True
        if hit:
            changed.append(yno)
    if changed:
        STORE.save_many_transactions(changed)
    STORE.save_files(["교적DB", "출결DB", "설정DB"])


@app.route("/api/members", methods=["POST"])
def member_add():
    rec = body()
    name = str(rec.get("성명") or "").strip()
    if not name:
        raise UserError("성명은 꼭 입력하세요")
    fcode = re.sub(r"\D", "", str(rec.get("가족번호") or ""))
    if fcode and len(fcode) > 4:
        raise UserError("가족번호는 4자리 숫자입니다")
    fcode = fcode.zfill(4) if fcode and fcode != "0000" else next_family_code()
    code = next_member_code(fcode)
    if STORE.member(code):
        raise UserError(f"교인번호 {code}가 이미 있습니다")
    row = store.blank("교인")
    for k in SCHEMA["교인"]:
        if k in rec and k not in ("교인번호", "가족번호"):
            row[k] = norm_date(rec[k]) if k in store.DATE_COLS["교인"] else rec[k]
    row.update({"교인번호": code, "가족번호": fcode, "성명": name, "_id": new_id()})
    if not row["재적구분"]:
        row["재적구분"] = "등록교인"
    if not any(m["가족번호"] == fcode for m in STORE.data["교인"]) and not row["가족관계"]:
        row["가족관계"] = "본인"
    STORE.data["교인"].append(row)
    sync_family(fcode)
    STORE.save_file("교적DB")
    return ok(교인번호=code)


@app.route("/api/members/<code>", methods=["PUT"])
def member_update(code):
    rec = body()
    m = STORE.member(code)
    if not m:
        return err("교인을 찾을 수 없습니다", 404)
    hist_date = norm_date(rec.get("_이력일자")) or date.today().isoformat()
    hist_note = str(rec.get("_이력비고") or "")
    old = dict(m)
    for k, v in rec.items():
        if k in m and k not in ("교인번호", "가족번호", "_id"):
            m[k] = norm_date(v) if k in store.DATE_COLS["교인"] else (v.strip() if isinstance(v, str) else v)
    if not str(m["성명"]).strip():
        m["성명"] = old["성명"]
        raise UserError("성명은 비울 수 없습니다")
    # 변경 이력 자동 기록
    added = 0
    for col, kind in TRACKED:
        if str(old.get(col, "")).strip() != str(m.get(col, "")).strip() and str(m.get(col, "")).strip():
            label = area_label(m[col]) if col == "구역번호" else str(m[col])
            STORE.data["이력"].append({"일자": hist_date, "교인번호": code, "구분": kind, "내용": label,
                                    "비고": hist_note, "_id": new_id()})
            added += 1
    # 가족 전체에 주소·전화 반영
    spread = 0
    if rec.get("_가족반영"):
        for x in STORE.data["교인"]:
            if x["가족번호"] == m["가족번호"] and x is not m:
                for k in ("주소", "우편번호", "자택전화"):
                    x[k] = m[k]
                spread += 1
    sync_family(m["가족번호"])
    STORE.save_file("교적DB")
    return ok(이력추가=added, 가족반영=spread)


@app.route("/api/members/<code>", methods=["DELETE"])
def member_delete(code):
    m = STORE.member(code)
    if not m:
        return err("교인을 찾을 수 없습니다", 404)
    STORE.data["교인"].remove(m)
    sync_family(m["가족번호"])
    STORE.save_file("교적DB")
    return ok()


@app.route("/api/members/<code>/recode", methods=["POST"])
def member_recode(code):
    new = str(body().get("새번호", "")).strip()
    if not re.fullmatch(r"\d{6}", new):
        raise UserError("새 교인번호는 6자리 숫자입니다 (가족번호 4자리 + 순번 2자리)")
    m = STORE.member(code)
    if not m:
        return err("교인을 찾을 수 없습니다", 404)
    if STORE.member(new):
        raise UserError(f"{new} 번호를 쓰는 교인이 이미 있습니다")
    old_f = m["가족번호"]
    rename_codes({code: new})
    m["가족번호"] = new[:4]
    sync_family(old_f)
    sync_family(new[:4])
    STORE.save_file("교적DB")
    return ok(교인번호=new)


@app.route("/api/members/<code>/photo", methods=["POST"])
def member_photo(code):
    m = STORE.member(code)
    if not m:
        return err("교인을 찾을 수 없습니다", 404)
    f = request.files.get("file")
    if not f or not f.filename:
        raise UserError("사진 파일을 선택하세요")
    ext = os.path.splitext(f.filename)[1].lower()
    if ext not in (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"):
        raise UserError("사진은 jpg, png, gif, bmp 파일만 됩니다")
    os.makedirs(PHOTO_DIR, exist_ok=True)
    fname = f"{code}{ext}"
    f.save(os.path.join(PHOTO_DIR, fname))
    m["사진경로"] = "사진/" + fname
    STORE.save_file("교적DB")
    return ok(사진경로=m["사진경로"])


@app.route("/photo/<path:p>")
def photo(p):
    return send_from_directory(PHOTO_DIR, os.path.basename(p))


@app.route("/api/bunga", methods=["POST"])
def bunga():
    """분가: 교인(과 함께 갈 가족)을 새 가족번호로 옮기고, 관련 기록의 교인번호도 모두 바꾼다."""
    p = body()
    code = p.get("교인번호")
    member = STORE.member(code)
    if not member:
        return err("교인을 찾을 수 없습니다", 404)
    old_f = member["가족번호"]
    old_head = next((f["대표성도"] for f in STORE.data["가족"] if str(f["가족번호"]) == old_f), "")
    nf = next_family_code()
    taken = set()
    mapping = {}
    ncode = next_member_code(nf, taken)
    taken.add(ncode)
    mapping[code] = ncode
    movers = [member]
    for mv in p.get("함께", []):
        m2 = STORE.member(mv)
        if m2 and m2 is not member:
            c2 = next_member_code(nf, taken)
            taken.add(c2)
            mapping[mv] = c2
            movers.append(m2)
    rename_codes(mapping)
    for m in movers:
        m["가족번호"] = nf
    member["가족관계"] = "본인"
    STORE.data["가족"].append({"가족번호": nf, "대표성도": member["성명"], "가족수": 0,
                             "사진경로": "", "가족사항": "", "_id": new_id()})
    sync_family(old_f)
    sync_family(nf)
    STORE.data["분가"].append({"분가일": norm_date(p.get("분가일")) or date.today().isoformat(),
                             "기존교인번호": code, "성명": member["성명"], "기존대표성도": old_head,
                             "새교인번호": ncode, "비고": p.get("비고", ""), "_id": new_id()})
    STORE.save_file("교적DB")
    return ok(새교인번호=ncode, 변경=mapping)


@app.route("/api/members/export", methods=["POST"])
def members_export():
    p = body()
    fields = [f for f in (p.get("fields") or []) if f in SCHEMA["교인"]] or ["교인번호", "성명"]
    codes = set(p.get("codes") or [])
    rows = [m for m in STORE.data["교인"] if not codes or m["교인번호"] in codes]
    fname = reports.export_table("교인자료", fields, rows)
    return ok(file=fname)


# ================= 범용 시트 =================
GENERIC = {"심방", "이력", "기도", "행사연혁", "비품", "기초코드", "분가", "구역", "가족", "기념일", "자동분류"}


def _check_sheet(sheet):
    if sheet not in GENERIC:
        raise UserError("허용되지 않은 자료입니다")


def _clean_rec(sheet, src, base=None):
    rec = base if base is not None else store.blank(sheet)
    for h in SCHEMA[sheet]:
        if h in src:
            v = src[h]
            if h in store.DATE_COLS.get(sheet, ()):
                v = norm_date(v)
            elif isinstance(v, str):
                v = v.strip()
            rec[h] = v
    for col, w in store.CODE_COLS.get(sheet, ()):
        rec[col] = store.norm_code(rec.get(col), w)
    return rec


@app.route("/api/rows/<sheet>")
def rows_list(sheet):
    _check_sheet(sheet)
    return ok(rows=STORE.data[sheet])


@app.route("/api/rows/<sheet>", methods=["POST"])
def rows_add(sheet):
    _check_sheet(sheet)
    rec = _clean_rec(sheet, body())
    if sheet == "구역":
        if not re.fullmatch(r"\d{6}", str(rec["구역번호"])):
            raise UserError("구역번호는 6자리 숫자입니다 (예: 010301)")
        if any(str(a["구역번호"]) == rec["구역번호"] for a in STORE.data["구역"]):
            raise UserError("같은 구역번호가 이미 있습니다")
    rec["_id"] = new_id()
    STORE.data[sheet].append(rec)
    STORE.save_sheet(sheet)
    return ok(_id=rec["_id"])


@app.route("/api/rows/<sheet>/<int:rid>", methods=["PUT"])
def rows_update(sheet, rid):
    _check_sheet(sheet)
    r = STORE.find_row(sheet, rid)
    if not r:
        return err("이미 지워졌거나 바뀐 자료입니다. 화면을 새로 고쳐 주세요.", 404)
    src = {k: v for k, v in body().items() if not (sheet == "구역" and k == "구역번호")}
    _clean_rec(sheet, src, r)
    STORE.save_sheet(sheet)
    return ok()


@app.route("/api/rows/<sheet>/<int:rid>", methods=["DELETE"])
def rows_delete(sheet, rid):
    _check_sheet(sheet)
    r = STORE.find_row(sheet, rid)
    if not r:
        return err("이미 지워진 자료입니다. 화면을 새로 고쳐 주세요.", 404)
    if sheet == "구역":
        n = sum(1 for m in STORE.data["교인"] if str(m["구역번호"]) == str(r["구역번호"]) and is_active(m))
        if n:
            raise UserError(f"이 구역에 교인 {n}명이 있습니다. 먼저 교인의 구역을 옮기세요.")
    STORE.data[sheet].remove(r)
    STORE.save_sheet(sheet)
    return ok()


# ================= 사용자 =================
def _users_public():
    return [{"_id": u["_id"], "아이디": u["아이디"], "이름": u.get("이름", ""), "권한": u.get("권한", ""),
             "메뉴권한": u.get("메뉴권한", ""), "변경필요": u.get("변경필요", "")} for u in STORE.data["사용자"]]


@app.route("/api/users")
def users_list():
    return ok(rows=_users_public(), 메뉴이름=VIEW_LABELS)


@app.route("/api/users", methods=["POST"])
def users_add():
    p = body()
    uid = str(p.get("아이디", "")).strip()
    if not re.fullmatch(r"[A-Za-z0-9_.가-힣-]{2,20}", uid):
        raise UserError("아이디는 2~20자의 영문·숫자·한글로 정하세요")
    if any(str(u["아이디"]).lower() == uid.lower() for u in STORE.data["사용자"]):
        raise UserError("같은 아이디가 이미 있습니다")
    pw = str(p.get("비밀번호", ""))
    if len(pw) < 4:
        raise UserError("비밀번호는 4자 이상으로 정하세요")
    role = "마스터" if p.get("권한") == "마스터" else "일반"
    menus_ = ",".join(v for v in str(p.get("메뉴권한", "")).split(",") if v in ALL_VIEWS)
    if role == "일반" and not menus_:
        raise UserError("일반 계정은 사용할 메뉴를 1개 이상 고르세요")
    STORE.data["사용자"].append({"아이디": uid, "비밀번호": hash_pw(pw), "권한": role,
                              "이름": str(p.get("이름", "")).strip(), "메뉴권한": "" if role == "마스터" else menus_,
                              "변경필요": "1", "_id": new_id()})
    STORE.save_file("설정DB")
    return ok()


@app.route("/api/users/<int:rid>", methods=["PUT"])
def users_update(rid):
    u = STORE.find_row("사용자", rid)
    if not u:
        return err("계정을 찾을 수 없습니다", 404)
    p = body()
    role = "마스터" if p.get("권한", u["권한"]) == "마스터" else "일반"
    masters = [x for x in STORE.data["사용자"] if str(x["권한"]).strip() == "마스터"]
    if u in masters and role != "마스터" and len(masters) == 1:
        raise UserError("마스터 계정이 하나는 있어야 합니다")
    menus_ = ",".join(v for v in str(p.get("메뉴권한", u.get("메뉴권한", ""))).split(",") if v in ALL_VIEWS)
    if role == "일반" and not menus_:
        raise UserError("일반 계정은 사용할 메뉴를 1개 이상 고르세요")
    u["권한"] = role
    u["메뉴권한"] = "" if role == "마스터" else menus_
    if "이름" in p:
        u["이름"] = str(p["이름"]).strip()
    if p.get("새비밀번호"):
        if len(str(p["새비밀번호"])) < 4:
            raise UserError("비밀번호는 4자 이상으로 정하세요")
        u["비밀번호"] = hash_pw(p["새비밀번호"])
        u["변경필요"] = "1"
    STORE.save_file("설정DB")
    return ok()


@app.route("/api/users/<int:rid>", methods=["DELETE"])
def users_delete(rid):
    u = STORE.find_row("사용자", rid)
    if not u:
        return err("계정을 찾을 수 없습니다", 404)
    if str(u["아이디"]) == session.get("아이디"):
        raise UserError("지금 로그인한 계정은 지울 수 없습니다")
    masters = [x for x in STORE.data["사용자"] if str(x["권한"]).strip() == "마스터"]
    if u in masters and len(masters) == 1:
        raise UserError("마스터 계정이 하나는 있어야 합니다")
    STORE.data["사용자"].remove(u)
    STORE.save_file("설정DB")
    return ok()


# ================= 출결 =================
@app.route("/api/meetings")
def meetings():
    return ok(rows=STORE.meetings())


def _att_row(code, year, meet, create):
    row = next((r for r in STORE.data["출결"]
                if r["교인번호"] == code and r["연도"] == year and r["모임"] == meet), None)
    if not row and create:
        row = store.blank("출결")
        row.update({"교인번호": code, "성명": STORE.member_name(code), "연도": year, "모임": meet,
                    "출석계": 0, "_id": new_id()})
        STORE.data["출결"].append(row)
    return row


@app.route("/api/attendance")
def att_get():
    year = to_int(request.args.get("year"), date.today().year)
    meet = request.args.get("meeting") or STORE.default_meeting()
    rows = [r for r in STORE.data["출결"] if r["연도"] == year and r["모임"] == meet]
    return ok(rows=rows, year=year, meeting=meet,
              주일=[util.week_sunday(year, w).isoformat() for w in range(1, 54)])


@app.route("/api/attendance/mark", methods=["POST"])
def att_mark():
    p = body()
    code, year, week = str(p["교인번호"]), to_int(p["연도"]), to_int(p["주"])
    meet = p.get("모임") or STORE.default_meeting()
    if not 1 <= week <= 53:
        raise UserError("주차는 1~53 사이여야 합니다")
    row = _att_row(code, year, meet, True)
    row[f"주{week}"] = "1" if p.get("값") else ""
    row["출석계"] = sum(1 for i in range(1, 54) if row[f"주{i}"])
    STORE.save_file("출결DB")
    return ok(출석계=row["출석계"])


@app.route("/api/attendance/week", methods=["POST"])
def att_week():
    p = body()
    year, week = to_int(p["연도"]), to_int(p["주"])
    meet = p.get("모임") or STORE.default_meeting()
    if not 1 <= week <= 53:
        raise UserError("주차는 1~53 사이여야 합니다")
    present = set(p.get("출석", []))
    scope = set(p.get("대상", [])) | present  # 화면에 보인 교인만 갱신
    for code in scope:
        row = _att_row(code, year, meet, code in present)
        if not row:
            continue
        row[f"주{week}"] = "1" if code in present else ""
        row["출석계"] = sum(1 for i in range(1, 54) if row[f"주{i}"])
    STORE.save_file("출결DB")
    return ok(출석=len(present))


# ================= 재정: 장부 =================
@app.route("/api/books")
def books_list():
    out = []
    for b in STORE.books_sorted():
        yno = str(b["장부번호"])
        tr = STORE.transactions(yno)
        tin = sum(t["금액"] for t in tr if t["구분"] == "수입")
        tout = sum(t["금액"] for t in tr if t["구분"] == "지출")
        out.append({**b, "수입": tin, "지출": tout, "잔액": tin - tout, "건수": len(tr)})
    return ok(rows=out)


@app.route("/api/books", methods=["POST"])
def book_add():
    p = body()
    year = re.sub(r"\D", "", str(p.get("연도") or date.today().year))
    if len(year) != 4:
        raise UserError("연도는 4자리로 입력하세요 (예: 2027)")
    seqs = [int(str(b["장부번호"])[4:6]) for b in STORE.data["장부"] if str(b["장부번호"])[:4] == year]
    if seqs and max(seqs) >= 99:
        raise UserError("이 연도에는 장부를 더 만들 수 없습니다")
    yno = f"{year}{(max(seqs) + 1 if seqs else 1):02d}"
    sdate = norm_date(p.get("시작일")) or f"{year}-01-01"
    fdate = norm_date(p.get("종료일")) or f"{year}-12-31"
    if not (util.is_iso(sdate) and util.is_iso(fdate)) or sdate > fdate:
        raise UserError("시작일과 종료일을 확인하세요")
    carry = to_int(p.get("이월금액"), 0)
    book = {"장부번호": yno, "연도": year, "장부명": (p.get("장부명") or f"{year}년도 예산").strip(),
            "구분": p.get("구분") or "일반예산", "시작일": sdate, "종료일": fdate, "전년이월": carry or "",
            "수입표시레벨": 3, "지출표시레벨": 3, "비고": "", "_id": new_id()}
    STORE.data["장부"].append(book)
    src = p.get("계정복사장부")
    if src:
        for a in STORE.accounts_of(src):
            na = {k: v for k, v in a.items() if k != "_id"}
            na.update({"장부번호": yno, "_id": new_id(), "참고액": ""})
            if not p.get("예산유지"):
                na["예산액"] = ""
            STORE.data["계정과목"].append(na)
    STORE.trans_cache[yno] = []
    if carry:
        accs = STORE.accounts_of(yno)
        acc = next((a for a in accs if a["구분"] == "수입" and "이월" in f"{a['목']}{a['관']}"), None)
        if not acc:
            acc = {"장부번호": yno, "구분": "수입", "계정코드": "990101", "관": "자본수입", "항": "99",
                   "목": "전년이월", "예산액": "", "참고액": "", "_id": new_id()}
            STORE.data["계정과목"].append(acc)
        STORE.trans_cache[yno].append({"번호": 1, "날짜": sdate, "구분": "수입", "유형": "",
                                       "계정코드": acc["계정코드"], "관": acc["관"], "항": acc["항"],
                                       "목": acc["목"], "내역": "전년이월", "교인번호": "", "금액": carry,
                                       "비고": "", "_id": new_id()})
    STORE.save_transactions(yno)
    STORE.save_file("재정DB")
    return ok(장부번호=yno)


@app.route("/api/books/<yno>", methods=["PUT"])
def book_update(yno):
    b = STORE.book(yno)
    if not b:
        return err("장부를 찾을 수 없습니다", 404)
    p = body()
    for k in ["장부명", "시작일", "종료일", "구분", "비고", "연도", "수입표시레벨", "지출표시레벨"]:
        if k in p:
            b[k] = norm_date(p[k]) if k in ("시작일", "종료일") else p[k]
    if not (util.is_iso(b["시작일"]) and util.is_iso(b["종료일"])) or b["시작일"] > b["종료일"]:
        raise UserError("시작일과 종료일을 확인하세요")
    STORE.save_file("재정DB")
    return ok()


@app.route("/api/books/<yno>", methods=["DELETE"])
def book_delete(yno):
    if not STORE.book(yno):
        return err("장부를 찾을 수 없습니다", 404)
    if STORE.transactions(yno):
        raise UserError("거래가 있는 장부는 지울 수 없습니다. 거래를 먼저 정리하세요.")
    STORE.data["장부"] = [b for b in STORE.data["장부"] if str(b["장부번호"]) != yno]
    STORE.data["계정과목"] = [a for a in STORE.data["계정과목"] if str(a["장부번호"]) != yno]
    STORE.save_file("재정DB")
    path = os.path.join(store.TRANS_DIR, f"거래_{yno}.xlsx")
    if os.path.exists(path):
        os.remove(path)
    STORE.trans_cache.pop(yno, None)
    return ok()


@app.route("/api/books/<yno>/summary")
def book_summary(yno):
    trans = STORE.transactions(yno)
    tin = sum(t["금액"] for t in trans if t["구분"] == "수입")
    tout = sum(t["금액"] for t in trans if t["구분"] == "지출")
    return ok(수입=tin, 지출=tout, 잔액=tin - tout, 건수=len(trans))


# ================= 재정: 계정과목 =================
@app.route("/api/accounts")
def accounts_list():
    return ok(rows=STORE.accounts_of(request.args.get("book")))


@app.route("/api/accounts", methods=["POST"])
def account_add():
    p = body()
    yno = str(p.get("장부번호", ""))
    if not STORE.book(yno):
        return err("장부를 찾을 수 없습니다", 404)
    gubun = p.get("구분")
    if gubun not in ("수입", "지출"):
        raise UserError("구분을 확인하세요")
    if not str(p.get("관", "")).strip() or not str(p.get("목", "")).strip():
        raise UserError("관과 목(이름)을 입력하세요")
    code = re.sub(r"\D", "", str(p.get("계정코드") or ""))
    exist = [a for a in STORE.accounts_of(yno) if a["구분"] == gubun]
    if not code:
        same = [a for a in exist if a["관"] == p["관"]]
        if same:
            nums = [int(a["계정코드"]) for a in same if str(a["계정코드"]).isdigit()]
            code = f"{(max(nums) + 100 if nums else 10101):06d}"
        else:
            gw = [int(str(a["계정코드"])[:2]) for a in exist if str(a["계정코드"])[:2].isdigit()]
            code = f"{(max(gw, default=0) + 1):02d}0101"
    code = code.zfill(6)
    if any(str(a["계정코드"]) == code for a in exist):
        raise UserError(f"계정코드 {code}가 이미 있습니다")
    rec = {"장부번호": yno, "구분": gubun, "계정코드": code, "관": str(p["관"]).strip(),
           "항": str(p.get("항", "")).strip(), "목": str(p["목"]).strip(),
           "예산액": to_int(p.get("예산액"), "") if str(p.get("예산액", "")).strip() else "",
           "참고액": "", "_id": new_id()}
    STORE.data["계정과목"].append(rec)
    STORE.save_file("재정DB")
    return ok(계정코드=code)


@app.route("/api/accounts/update", methods=["POST"])
def account_update():
    p = body()
    yno, gubun, code = str(p["장부번호"]), p["구분"], str(p["계정코드"])
    acc = next((a for a in STORE.accounts_of(yno) if a["구분"] == gubun and str(a["계정코드"]) == code), None)
    if not acc:
        return err("계정을 찾을 수 없습니다", 404)
    if p.get("삭제"):
        if any(t for t in STORE.transactions(yno) if t["구분"] == gubun and str(t["계정코드"]) == code):
            raise UserError("이 계정으로 입력된 거래가 있어 지울 수 없습니다.")
        STORE.data["계정과목"].remove(acc)
    else:
        old = (acc["관"], acc["항"], acc["목"])
        for k in ["관", "항", "목"]:
            if k in p:
                acc[k] = str(p[k]).strip()
        if "예산액" in p:
            acc["예산액"] = to_int(p["예산액"], "") if str(p["예산액"]).strip() != "" else ""
        if old != (acc["관"], acc["항"], acc["목"]):
            hit = False
            for t in STORE.transactions(yno):
                if t["구분"] == gubun and str(t["계정코드"]) == code:
                    t["관"], t["항"], t["목"] = acc["관"], acc["항"], acc["목"]
                    hit = True
            if hit:
                STORE.save_transactions(yno)
    STORE.save_file("재정DB")
    return ok()


# ================= 재정: 거래 =================
def _kind(gubun, code, name, given=None):
    if gubun != "수입":
        return ""
    if code:
        return "성도"
    if given in ("무명", "방문"):
        return given
    return "무명" if not str(name or "").strip() else "방문"


def _make_trans(yno, p, no):
    acc = next((a for a in STORE.accounts_of(yno)
                if a["구분"] == p.get("구분") and str(a["계정코드"]) == str(p.get("계정코드"))), None)
    if not acc:
        raise UserError("계정과목을 선택하세요")
    d0 = norm_date(p.get("날짜"))
    if not util.is_iso(d0):
        raise UserError("날짜를 올바르게 입력하세요")
    amt = to_int(p.get("금액"), 0)
    if amt == 0:
        raise UserError("금액을 입력하세요")
    code = store.norm_code(p.get("교인번호"), 6)
    if code and not STORE.member(code):
        raise UserError(f"교인번호 {code}를 찾을 수 없습니다")
    return {"번호": no, "날짜": d0, "구분": p["구분"], "유형": _kind(p["구분"], code, p.get("내역"), p.get("유형")),
            "계정코드": str(acc["계정코드"]), "관": acc["관"], "항": acc["항"], "목": acc["목"],
            "내역": str(p.get("내역", "")).strip(), "교인번호": code, "금액": amt,
            "비고": str(p.get("비고", "")).strip(), "_id": new_id()}


@app.route("/api/transactions")
def trans_list():
    yno = request.args.get("book")
    if not yno or not STORE.book(yno):
        raise UserError("장부를 선택하세요")
    f = request.args
    out = []
    for t in STORE.transactions(yno):
        if f.get("from") and str(t["날짜"]) < f["from"]:
            continue
        if f.get("to") and str(t["날짜"]) > f["to"]:
            continue
        if f.get("gubun") and t["구분"] != f["gubun"]:
            continue
        if f.get("account") and str(t["계정코드"]) != f["account"]:
            continue
        out.append(t)
    out.sort(key=lambda t: (str(t["날짜"]), t["번호"]))
    return ok(rows=out)


@app.route("/api/transactions", methods=["POST"])
def trans_add():
    p = body()
    yno = str(p.get("장부번호", ""))
    if not STORE.book(yno):
        return err("장부를 찾을 수 없습니다", 404)
    trans = STORE.transactions(yno)
    rec = _make_trans(yno, p, max([t["번호"] for t in trans], default=0) + 1)
    trans.append(rec)
    try:
        STORE.save_transactions(yno)
    except Exception:
        trans.remove(rec)
        raise
    return ok(번호=rec["번호"], row=rec)


@app.route("/api/transactions/batch", methods=["POST"])
def trans_batch():
    """같은 날짜·계정으로 여러 건을 한 번에 등록 (하나라도 틀리면 전부 취소)"""
    p = body()
    yno = str(p.get("장부번호", ""))
    if not STORE.book(yno):
        return err("장부를 찾을 수 없습니다", 404)
    items = p.get("items") or []
    if not items:
        raise UserError("등록할 내역이 없습니다")
    trans = STORE.transactions(yno)
    no = max([t["번호"] for t in trans], default=0)
    recs = []
    for i, it in enumerate(items, 1):
        no += 1
        try:
            recs.append(_make_trans(yno, {**p, **it}, no))
        except UserError as e:
            raise UserError(f"{i}번째 줄: {e}")
    trans.extend(recs)
    try:
        STORE.save_transactions(yno)
    except Exception:
        for r in recs:
            trans.remove(r)
        raise
    return ok(rows=recs, 건수=len(recs), 합계=sum(r["금액"] for r in recs))


@app.route("/api/transactions/bulk", methods=["POST"])
def trans_bulk():
    """엑셀 올리기에서 확인한 줄 등록 — 줄마다 날짜·구분·계정이 다를 수 있음 (하나라도 틀리면 전부 취소)"""
    p = body()
    yno = str(p.get("장부번호", ""))
    if not STORE.book(yno):
        return err("장부를 찾을 수 없습니다", 404)
    items = p.get("items") or []
    if not items:
        raise UserError("등록할 줄을 고르세요")
    trans = STORE.transactions(yno)
    no = max([t["번호"] for t in trans], default=0)
    recs = []
    for it in items:
        no += 1
        try:
            recs.append(_make_trans(yno, it, no))
        except UserError as e:
            raise UserError(f"{it.get('행', '?')}행: {e}")
    trans.extend(recs)
    try:
        STORE.save_transactions(yno)
    except Exception:
        for r in recs:
            trans.remove(r)
        raise
    learned = 0
    if p.get("기억", True):
        learned = bulk.learn_rules(yno, items)
        if learned:
            STORE.save_file("설정DB")
    return ok(rows=recs, 건수=len(recs), 합계=sum(r["금액"] for r in recs), 기억=learned)


@app.route("/api/fin/import/template")
def fin_import_template():
    path = bulk.fin_template(request.args.get("book"))
    return send_file(path, as_attachment=True, download_name="재정올리기_서식.xlsx")


@app.route("/api/fin/import/preview", methods=["POST"])
def fin_import_preview():
    tmp = _save_upload(request.files.get("file"), (".xlsx", ".xlsm", ".xls", ".csv", ".htm", ".html"), "church_finup_")
    try:
        res = bulk.fin_preview(tmp, request.form.get("book"), request.form.get("gubun") or "수입",
                               request.form.get("account") or "")
    finally:
        os.remove(tmp)
    return ok(**res)


@app.route("/api/members/import/template")
def mem_import_template():
    return send_file(bulk.mem_template(), as_attachment=True, download_name="교인올리기_서식.xlsx")


@app.route("/api/members/import/preview", methods=["POST"])
def mem_import_preview():
    if not can({"members"}):
        return err("교인관리 권한이 필요합니다", 403)
    tmp = _save_upload(request.files.get("file"), (".xlsx", ".xlsm", ".csv"), "church_memup_")
    try:
        res = bulk.mem_preview(tmp)
    finally:
        os.remove(tmp)
    return ok(**res)


@app.route("/api/members/import/commit", methods=["POST"])
def mem_import_commit():
    if not can({"members"}):
        return err("교인관리 권한이 필요합니다", 403)
    items = body().get("items") or []
    if not items:
        raise UserError("반영할 줄을 고르세요")
    today_s = date.today().isoformat()
    fam_map, added, updated, hist = {}, [], 0, 0
    touched = set()
    for it in items:
        data = {k: v for k, v in (it.get("자료") or {}).items() if k in SCHEMA["교인"]}
        if it.get("모드") == "update":
            m = STORE.member(it.get("교인번호"))
            if not m:
                raise UserError(f"{it.get('행', '?')}행: 고칠 교인을 찾지 못했습니다")
            old = dict(m)
            for k, v in data.items():
                if k not in ("교인번호", "가족번호", "_id") and str(v).strip():
                    m[k] = v
            for col, kind in TRACKED:
                if str(old.get(col, "")).strip() != str(m.get(col, "")).strip() and str(m.get(col, "")).strip():
                    STORE.data["이력"].append({"일자": today_s, "교인번호": m["교인번호"], "구분": kind,
                                            "내용": area_label(m[col]) if col == "구역번호" else str(m[col]),
                                            "비고": "엑셀 올리기", "_id": new_id()})
                    hist += 1
            updated += 1
            touched.add(m["가족번호"])
            continue
        name = str(data.get("성명", "")).strip()
        if not name:
            raise UserError(f"{it.get('행', '?')}행: 성명이 없습니다")
        key = str(data.get("가족번호", "")).strip()
        if re.fullmatch(r"\d{1,4}", key):
            fcode = key.zfill(4)
        elif key:
            fcode = fam_map.get(key) or next_family_code()
            fam_map[key] = fcode
        else:
            fcode = next_family_code()
        first = not any(x["가족번호"] == fcode for x in STORE.data["교인"])
        row = store.blank("교인")
        row.update({k: v for k, v in data.items() if k not in ("교인번호", "가족번호")})
        row.update({"교인번호": next_member_code(fcode), "가족번호": fcode, "성명": name, "_id": new_id()})
        row["재적구분"] = row["재적구분"] or "등록교인"
        row["가족관계"] = row["가족관계"] or ("본인" if first else "")
        row["등록일"] = row["등록일"] or today_s
        STORE.data["교인"].append(row)
        added.append(row["교인번호"])
        touched.add(fcode)
    for f in touched:
        sync_family(f)
    STORE.save_file("교적DB")
    return ok(추가=len(added), 수정=updated, 이력=hist, 새번호=added)

@app.route("/api/transactions/<yno>/<int:no>", methods=["PUT"])
def trans_update(yno, no):
    p = body()
    trans = STORE.transactions(yno)
    t = next((x for x in trans if x["번호"] == no), None)
    if not t:
        return err("거래를 찾을 수 없습니다", 404)
    merged = {**t, **{k: v for k, v in p.items() if k in SCHEMA["거래"]}}
    new = _make_trans(yno, merged, no)
    old = dict(t)
    t.update({k: v for k, v in new.items() if k != "_id"})
    try:
        STORE.save_transactions(yno)
    except Exception:
        t.update(old)
        raise
    return ok(row=t)


@app.route("/api/transactions/<yno>/<int:no>", methods=["DELETE"])
def trans_delete(yno, no):
    trans = STORE.transactions(yno)
    t = next((x for x in trans if x["번호"] == no), None)
    if not t:
        return err("거래를 찾을 수 없습니다", 404)
    trans.remove(t)
    try:
        STORE.save_transactions(yno)
    except Exception:
        trans.append(t)
        raise
    return ok(row=t)


# ================= 재정 현황 (화면용 집계) =================
@app.route("/api/fin/summary")
def fin_summary():
    a = request.args
    return ok(**finance.aggregate(a.get("book"), a.get("from") or None, a.get("to") or None, a.get("level", "목")))


@app.route("/api/fin/yoy")
def fin_yoy():
    a = request.args
    return ok(**finance.yoy(a.get("book"), a.get("prev"), a.get("from") or None, a.get("to") or None,
                            a.get("level", "목")))

# ================= 통계 =================
@app.route("/api/stats/dashboard")
def stats_dashboard():
    today = date.today()
    out = {"재정": None}
    if can(MEM):
        members = STORE.data["교인"]
        persons = [m for m in members if m["재적구분"] not in ("단체", "과거교인")]
        active = [m for m in persons if is_active(m)]
        regs = [m for m in persons if m["재적구분"] == "등록교인"]
        out.update({"등록교인": len(regs), "활동교인": len(active), "전체교인": len(persons),
                    "가족수": len({m["가족번호"] for m in active})})
        out["생일자"] = upcoming_birthdays(today, 3, 14)
        if can(PASTORAL):
            out["최근심방"] = sorted(STORE.data["심방"], key=lambda r: str(r["심방일"]), reverse=True)[:5]
        meet = STORE.default_meeting()
        att = [r for r in STORE.data["출결"] if r["연도"] == today.year and r["모임"] == meet]
        weekly = [sum(1 for r in att if r.get(f"주{w}")) for w in range(1, 54)]
        out.update({"주별출석": weekly, "출석모임": meet,
                    "최근주차": max([i + 1 for i, n in enumerate(weekly) if n], default=0)})
    if can(FIN):
        books = STORE.books_sorted()
        cur = next((b for b in reversed(books) if str(b["연도"]) == str(today.year) and b.get("구분") == "일반예산"),
                   None) or next((b for b in reversed(books) if str(b["연도"]) == str(today.year)), None) \
            or (books[-1] if books else None)
        if cur:
            yno = str(cur["장부번호"])
            trans = STORE.transactions(yno)
            tin = sum(t["금액"] for t in trans if t["구분"] == "수입")
            tout = sum(t["금액"] for t in trans if t["구분"] == "지출")
            monthly = []
            for mth in range(1, 13):
                pre = f"{cur['연도']}-{mth:02d}"
                monthly.append({"월": mth,
                                "수입": sum(t["금액"] for t in trans if t["구분"] == "수입" and str(t["날짜"]).startswith(pre)),
                                "지출": sum(t["금액"] for t in trans if t["구분"] == "지출" and str(t["날짜"]).startswith(pre))})
            ws, we = util.week_range(today)
            wk = [t for t in trans if ws.isoformat() <= str(t["날짜"]) <= we.isoformat()]
            out["재정"] = {"장부번호": yno, "장부명": cur["장부명"], "수입": tin, "지출": tout, "잔액": tin - tout,
                         "월별": monthly, "이번주수입": sum(t["금액"] for t in wk if t["구분"] == "수입"),
                         "이번주지출": sum(t["금액"] for t in wk if t["구분"] == "지출"),
                         "최근거래": sorted(trans, key=lambda t: (str(t["날짜"]), t["번호"]), reverse=True)[:8]}
    return ok(**out)


def upcoming_birthdays(today, before=3, after=14):
    out = []
    for m in STORE.data["교인"]:
        if not is_active(m) or not m.get("생일"):
            continue
        for y in (today.year - 1, today.year, today.year + 1):
            bd = util.birthday_in_year(m["생일"], m.get("양음") == "음", y)
            if bd and -before <= (bd - today).days <= after:
                out.append({"교인번호": m["교인번호"], "성명": m["성명"], "직분": m["직분"],
                            "날짜": bd.isoformat(), "음력": m.get("양음") == "음",
                            "나이": util.age(m["생일"], bd), "남은날": (bd - today).days})
    return sorted(out, key=lambda x: x["날짜"])


@app.route("/api/birthdays")
def birthdays():
    today = util.parse_date(request.args.get("base")) or date.today()
    return ok(rows=upcoming_birthdays(today, to_int(request.args.get("before"), 3),
                                      to_int(request.args.get("after"), 14)))


@app.route("/api/calendar")
def calendar():
    year = to_int(request.args.get("year"), date.today().year)
    month = to_int(request.args.get("month"), date.today().month)
    pre = f"{year}-{month:02d}"
    items = []
    for m in STORE.data["교인"]:
        if not is_active(m):
            continue
        bd = util.birthday_in_year(m.get("생일"), m.get("양음") == "음", year)
        if bd and bd.month == month:
            items.append({"날짜": bd.isoformat(), "종류": "생일", "제목": f"{m['성명']} {m['직분'] or ''}".strip(),
                          "교인번호": m["교인번호"], "음력": m.get("양음") == "음"})
        wd = util.parse_date(m.get("결혼기념일"))
        if wd and wd.month == month:
            try:
                items.append({"날짜": wd.replace(year=year).isoformat(), "종류": "결혼기념일",
                              "제목": m["성명"], "교인번호": m["교인번호"]})
            except ValueError:
                pass
    for g in STORE.data.get("기념일", []):
        mo, dd = to_int(g.get("월")), to_int(g.get("일"))
        if not (mo and dd):
            continue
        dt = util.lunar_to_solar(year, mo, dd) if g.get("양음") == "음" else None
        if dt is None and g.get("양음") != "음":
            try:
                dt = date(year, mo, dd)
            except ValueError:
                dt = None
        if dt and dt.month == month:
            items.append({"날짜": dt.isoformat(), "종류": "기념일", "제목": g["이름"], "공휴일": bool(g.get("공휴일"))})
    for r in STORE.data["행사연혁"]:
        if str(r["일자"]).startswith(pre):
            items.append({"날짜": r["일자"], "종류": "행사", "제목": r["내용"], "_id": r["_id"],
                          "상세": r.get("상세", "")})
    if can(PASTORAL):
        for r in STORE.data["심방"]:
            if str(r["심방일"]).startswith(pre):
                items.append({"날짜": r["심방일"], "종류": "심방",
                              "제목": f"{STORE.member_name(r['교인번호']) or '삭제된 교인'} {r['제목']}".strip(),
                              "교인번호": r["교인번호"]})
    items.sort(key=lambda x: (x["날짜"], x["종류"]))
    return ok(rows=items, year=year, month=month)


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
    ages = {"~10": 0, "11~20": 0, "21~30": 0, "31~40": 0, "41~50": 0, "51~60": 0, "61~70": 0, "71~": 0, "(미입력)": 0}
    for m in members:
        a = util.age(m["생일"], today)
        if a is None:
            ages["(미입력)"] += 1
        else:
            k = "~10" if a <= 10 else "71~" if a > 70 else f"{(a - 1) // 10 * 10 + 1}~{(a - 1) // 10 * 10 + 10}"
            ages[k] = ages.get(k, 0) + 1
    reg = {}
    for m in STORE.data["교인"]:
        y = str(m["등록일"])[:4]
        if y.isdigit() and m["재적구분"] not in ("단체", "과거교인"):
            reg[y] = reg.get(y, 0) + 1
    jj = {}
    for m in STORE.data["교인"]:
        if m["재적구분"] in ("단체", "과거교인"):
            continue
        k = str(m["재적구분"]).strip() or "(미입력)"
        jj[k] = jj.get(k, 0) + 1
    return ok(성별=count_by("성별"), 직분=count_by("직분"), 신급=count_by("신급"),
              구역=[(area_label(k) if k != "(미입력)" else k, v) for k, v in count_by("구역번호")],
              기관=count_by("소속기관"), 재적=sorted(jj.items(), key=lambda x: -x[1]),
              연령=list(ages.items()), 등록추이=sorted(reg.items()))


@app.route("/api/stats/finance")
def stats_finance():
    yno = request.args.get("book")
    book = STORE.book(yno)
    if not book:
        raise UserError("장부를 선택하세요")
    trans = STORE.transactions(yno)
    monthly = {}
    for t in trans:
        ym = str(t["날짜"])[:7]
        monthly.setdefault(ym, {"수입": 0, "지출": 0})
        if t["구분"] in ("수입", "지출"):
            monthly[ym][t["구분"]] += t["금액"]

    def by_gwan(gubun):
        c = {}
        for t in trans:
            if t["구분"] == gubun:
                c[t["관"] or "(없음)"] = c.get(t["관"] or "(없음)", 0) + t["금액"]
        return sorted(c.items(), key=lambda x: -x[1])
    agg = finance.aggregate(yno)
    bud = [{"구분": g, **r} for g in ("수입", "지출") for r in agg[g] if r["예산"] or r["금액"]]
    return ok(장부=book, 월별=[{"월": k, **v} for k, v in sorted(monthly.items())],
              수입관별=by_gwan("수입"), 지출관별=by_gwan("지출"), 예산대비=bud)


@app.route("/api/stats/attendance")
def stats_attendance():
    year = to_int(request.args.get("year"), date.today().year)
    meet = request.args.get("meeting") or STORE.default_meeting()
    rows = [r for r in STORE.data["출결"] if r["연도"] == year and r["모임"] == meet]
    weekly = [sum(1 for r in rows if r.get(f"주{w}")) for w in range(1, 54)]
    ranking = sorted([{"교인번호": r["교인번호"], "성명": STORE.member_name(r["교인번호"]) or r["성명"],
                       "출석계": r["출석계"]} for r in rows], key=lambda x: -x["출석계"])
    return ok(주별=weekly, 순위=ranking, 연도=year, 모임=meet)


# ================= 보고서 =================
def report_allowed(rtype):
    cat = reports.CATEGORY.get(rtype)
    if cat is None:
        return False
    if is_master():
        return True
    m = menus()
    if cat == "fin":
        return bool(m & FIN)
    if cat == "pastoral":
        return bool(m & PASTORAL)
    if cat == "settings":
        return bool(m & ({"settings"} | FIN))
    return bool(m & MEM)


@app.route("/api/reports/<rtype>", methods=["POST"])
def report_gen(rtype):
    if not report_allowed(rtype):
        return err("이 보고서를 만들 권한이 없습니다", 403)
    fname = reports.generate(rtype, body())
    return ok(file=fname)


# ----- 기부금 영수증 발급 창 (발급 자체는 /api/reports/receipt) -----
@app.route("/api/receipt/<what>", methods=["POST"])
def receipt_api(what):
    if not report_allowed("receipt"):
        return err("기부금 영수증을 다룰 권한이 없습니다", 403)
    p = body()
    year = str(p.get("year") or "")
    if not (year.isdigit() and len(year) == 4):
        return err("발급 연도를 선택하세요")
    if what == "plan":
        out = receipt.plan(year)
        rrn, notes = receipt.rrn_from_notes([x["교인번호"] for x in out["교인"]])
        if can(PASTORAL):
            return ok(**out, 번호=rrn, 번호출처=notes)
        return ok(**out, 번호=None, 번호출처=len(rrn))      # 교역자란을 볼 수 없는 계정에는 번호를 보내지 않는다
    if what == "check":
        try:
            groups = receipt.clean_groups(p.get("groups"))
        except receipt.GroupError as e:
            return err(e)
        return ok(결과=receipt.check(year, groups, p.get("with_rrn", True) is not False))
    if what == "rrn":
        got = receipt.parse_rrn_text(p.get("text"), [x["교인번호"] for x in receipt.plan(year)["교인"]])
        return ok(연결=got["ok"], 못찾음=got["bad"])
    return err("없는 기능입니다", 404)


@app.route("/download/<path:fname>")
def download(fname):
    fname = os.path.basename(fname)
    rtype = reports.type_of_file(fname)
    if not is_master() and (rtype is None or not report_allowed(rtype)):
        return err("이 파일을 받을 권한이 없습니다", 403)
    if not os.path.exists(os.path.join(REPORT_DIR, fname)):
        return err("파일이 없습니다. 보고서를 다시 만들어 주세요.", 404)
    return send_from_directory(REPORT_DIR, fname, as_attachment=True)


@app.route("/api/reports/list")
def report_list():
    files = []
    for f in sorted(os.listdir(REPORT_DIR), key=lambda x: os.path.getmtime(os.path.join(REPORT_DIR, x)), reverse=True):
        if not f.endswith(".xlsx") or f.startswith("~$"):
            continue
        rtype = reports.type_of_file(f)
        if not is_master() and (rtype is None or not report_allowed(rtype)):
            continue
        p = os.path.join(REPORT_DIR, f)
        files.append({"파일": f, "크기": os.path.getsize(p),
                      "시각": datetime.fromtimestamp(os.path.getmtime(p)).strftime("%Y-%m-%d %H:%M")})
    return ok(rows=files[:60])


@app.route("/api/reports/open", methods=["POST"])
def report_open():
    """보고서 파일을 이 PC의 엑셀로 바로 열기 (로컬 전용)"""
    fname = os.path.basename(str(body().get("file", "")))
    rtype = reports.type_of_file(fname)
    if not is_master() and (rtype is None or not report_allowed(rtype)):
        return err("이 파일을 열 권한이 없습니다", 403)
    path = os.path.join(REPORT_DIR, fname)
    if not os.path.exists(path):
        return err("파일이 없습니다", 404)
    if sys.platform == "win32":
        os.startfile(path)  # noqa
    return ok()


@app.route("/print/<path:fname>")
def report_print(fname):
    """보고서 인쇄 화면 — 같은 엑셀 파일을 A4 쪽으로 나눠 보여 주고 바로 인쇄"""
    fname = os.path.basename(fname)
    rtype = reports.type_of_file(fname)
    if not is_master() and (rtype is None or not report_allowed(rtype)):
        return html_page(printview.error_page("이 보고서를 볼 권한이 없습니다."), 403)
    path = os.path.join(REPORT_DIR, fname)
    if not fname.endswith(".xlsx") or not os.path.exists(path):
        return html_page(printview.error_page("파일이 없습니다. 보고서를 다시 만들어 주세요."), 404)
    try:
        page = printview.render(path, fname, STORE.setting("교회명", ""), embed=request.args.get("embed") == "1")
    except Exception as e:
        traceback.print_exc()
        return html_page(printview.error_page(f"인쇄 화면을 만들지 못했습니다. 엑셀로 열어 인쇄해 주세요. ({e})"), 500)
    return html_page(page)


@app.route("/api/reports/folder", methods=["POST"])
def report_folder():
    if sys.platform == "win32":
        os.startfile(REPORT_DIR)  # noqa
    return ok()


# ================= 설정 =================
SETTING_KEYS = ["교회명", "담임목사", "주소", "전화", "고유번호", "집례자", "직위", "교구명칭", "구역명칭",
                "세례명칭", "기부금단체유형", "기부금코드", "기부금근거법령", "결재란", "영수증제외관", "사용자1명칭",
                "사용자2명칭", "사용자3명칭"]


@app.route("/api/settings", methods=["PUT"])
def settings_update():
    for k, v in body().items():
        if k in SETTING_KEYS:
            STORE.set_setting(k, str(v).strip())
    STORE.save_file("설정DB")
    return ok()


@app.route("/api/flush", methods=["POST", "GET"])
def flush():
    errs = STORE.flush(timeout=20)
    if errs:
        return err(" / ".join(errs), 500)
    return ok()


@app.route("/api/status")
def save_status():
    return ok(**STORE.save_status())


@app.route("/api/setup/status")
def setup_status():
    return ok(교인=len(STORE.data.get("교인", [])), 장부=len(STORE.data.get("장부", [])),
              계정과목=len(STORE.data.get("계정과목", [])),
              비어있음=not STORE.data.get("교인") and not STORE.data.get("계정과목"))


@app.route("/api/setup/template")
def setup_template():
    path = setup_excel.make_template()
    return send_file(path, as_attachment=True, download_name="초기설정_서식.xlsx")


def _save_upload(f, exts, prefix):
    if not f or not f.filename:
        raise UserError("파일을 선택하세요")
    ext = os.path.splitext(f.filename)[1].lower()
    if ext not in exts:
        raise UserError(f"{', '.join(exts)} 파일만 올릴 수 있습니다")
    fd, tmp = tempfile.mkstemp(prefix=prefix, suffix=ext)
    os.close(fd)
    f.save(tmp)
    return tmp


@app.route("/api/setup/import", methods=["POST"])
def setup_import():
    tmp = _save_upload(request.files.get("file"), (".xlsx", ".xlsm"), "church_setup_")
    overwrite = str(request.form.get("overwrite", "")).lower() in ("1", "true", "y", "on")
    try:
        result = setup_excel.import_workbook(tmp, overwrite=overwrite)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    ensure_users()
    return ok(**result)


@app.route("/api/import", methods=["POST"])
def import_backup_route():
    tmp = _save_upload(request.files.get("file"), (".rar", ".zip"), "sc2000_upload_")
    photo_dir = str(request.form.get("photo_dir", "")).strip() or None
    if photo_dir and not os.path.isdir(photo_dir):
        os.remove(tmp)
        raise UserError(f"사진 폴더를 찾을 수 없습니다: {photo_dir}")
    try:
        result = importer.import_backup(tmp, photo_dir=photo_dir, name=os.path.basename(request.files["file"].filename or ""))
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    ensure_users()
    return ok(**result)


@app.route("/api/import/local")
def import_local_list():
    """DB 폴더(프로그램 폴더 안)에 넣어 둔 백업 파일 목록"""
    folder = os.path.join(BASE, "DB")
    files = []
    if os.path.isdir(folder):
        for f in sorted(os.listdir(folder), reverse=True):
            if f.lower().endswith((".rar", ".zip")) and f != os.path.basename(sc2000.BASE_ZIP):
                p = os.path.join(folder, f)
                files.append({"파일": f, "크기": os.path.getsize(p),
                              "시각": datetime.fromtimestamp(os.path.getmtime(p)).strftime("%Y-%m-%d %H:%M")})
    for f in sorted(os.listdir(BASE), reverse=True):
        if re.fullmatch(r"B\d{6}\.(rar|zip)", f, re.I):
            p = os.path.join(BASE, f)
            files.append({"파일": "../" + f, "크기": os.path.getsize(p),
                          "시각": datetime.fromtimestamp(os.path.getmtime(p)).strftime("%Y-%m-%d %H:%M")})
    return ok(rows=files, 폴더=folder)


def local_archive(name):
    path = os.path.normpath(os.path.join(BASE, "DB", str(name)))
    if not (path.startswith(os.path.normpath(BASE)) and path.lower().endswith((".rar", ".zip")) and os.path.isfile(path)):
        raise UserError("백업 파일을 찾을 수 없습니다")
    return path


@app.route("/api/import/local", methods=["POST"])
def import_local():
    p = body()
    path = local_archive(p.get("file", ""))
    photo_dir = str(p.get("photo_dir", "")).strip() or None
    if photo_dir and not os.path.isdir(photo_dir):
        raise UserError(f"사진 폴더를 찾을 수 없습니다: {photo_dir}")
    result = importer.import_backup(path, photo_dir=photo_dir)
    ensure_users()
    return ok(**result)


# ================= SC2000용 백업(rar) 만들기 =================
@app.route("/api/sc2000/base")
def sc2000_base():
    return ok(바탕=sc2000.base_info())


@app.route("/api/sc2000/export", methods=["POST"])
def sc2000_export():
    """바탕: 올린 파일 → DB 폴더의 파일 → 보관해 둔 것"""
    if request.files.get("file"):
        tmp = _save_upload(request.files["file"], (".rar", ".zip"), "sc2000_base_")
        try:
            return ok(**sc2000.export(tmp, os.path.basename(request.files["file"].filename or "")))
        finally:
            os.remove(tmp)
    name = (request.get_json(silent=True) or {}).get("file")
    return ok(**sc2000.export(local_archive(name) if name else None))


@app.route("/api/sc2000/folder", methods=["POST"])
def sc2000_folder():
    os.makedirs(sc2000.OUT_DIR, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(sc2000.OUT_DIR)  # noqa
    return ok()


# ================= 백업·복원 =================
@app.route("/api/backup", methods=["POST"])
def backup():
    return ok(file=STORE.backup())


@app.route("/api/backups")
def backups_list():
    rows = []
    for f in sorted(os.listdir(BACKUP_DIR), key=lambda x: os.path.getmtime(os.path.join(BACKUP_DIR, x)), reverse=True):
        if f.endswith(".zip"):
            p = os.path.join(BACKUP_DIR, f)
            rows.append({"파일": f, "크기": os.path.getsize(p),
                         "시각": datetime.fromtimestamp(os.path.getmtime(p)).strftime("%Y-%m-%d %H:%M")})
    return ok(rows=rows, 폴더=BACKUP_DIR)


def restore_zip(path):
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        if not any(n.replace("\\", "/") in ("교적DB.xlsx", "재정DB.xlsx", "설정DB.xlsx") for n in names):
            raise UserError("이 프로그램의 백업 파일이 아닙니다 (교적DB/재정DB/설정DB 가 없음)")
        tmp = tempfile.mkdtemp(prefix="church_restore_", dir=os.path.dirname(DATA_DIR))
        try:
            for n in names:
                target = os.path.normpath(os.path.join(tmp, n))
                if not target.startswith(os.path.normpath(tmp)):
                    raise UserError("백업 파일에 올바르지 않은 경로가 있습니다")
            z.extractall(tmp)
            key = os.path.join(DATA_DIR, ".session_key")
            if os.path.exists(key) and not os.path.exists(os.path.join(tmp, ".session_key")):
                shutil.copy2(key, os.path.join(tmp, ".session_key"))
            prev = STORE.backup("복원전백업")
            old = DATA_DIR + "_old"
            shutil.rmtree(old, ignore_errors=True)
            try:
                os.rename(DATA_DIR, old)
            except PermissionError:
                raise UserError("데이터 폴더의 파일이 다른 프로그램(엑셀 등)에서 열려 있습니다. 닫고 다시 시도하세요.")
            shutil.move(tmp, DATA_DIR)
            tmp = None
            shutil.rmtree(old, ignore_errors=True)
        finally:
            if tmp:
                shutil.rmtree(tmp, ignore_errors=True)
    STORE.reload()
    ensure_users()
    return prev


@app.route("/api/backups/restore", methods=["POST"])
def backups_restore():
    if request.files.get("file"):
        tmp = _save_upload(request.files["file"], (".zip",), "church_restore_up_")
        try:
            prev = restore_zip(tmp)
        finally:
            os.remove(tmp)
    else:
        name = os.path.basename(str(body().get("file", "")))
        path = os.path.join(BACKUP_DIR, name)
        if not os.path.isfile(path):
            raise UserError("백업 파일을 찾을 수 없습니다")
        prev = restore_zip(path)
    return ok(이전백업=prev)


@app.route("/api/backups/folder", methods=["POST"])
def backups_folder():
    if sys.platform == "win32":
        os.startfile(BACKUP_DIR)  # noqa
    return ok()


@app.route("/api/reload", methods=["POST"])
def reload_data():
    STORE.reload()
    ensure_users()
    return ok(경고=STORE.load_warnings[:20])


@app.route("/")
def index():
    resp = send_from_directory(app.static_folder, "index.html")
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.after_request
def no_cache_static(resp):
    if request.path.startswith("/static/") and request.path.endswith((".js", ".css")):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


# ================= 자동 백업 =================
def auto_backup_weekly():
    try:
        if not any(f.endswith(".xlsx") for f in os.listdir(DATA_DIR)):
            return
        recent = [f for f in os.listdir(BACKUP_DIR) if f.startswith("자동백업_")]
        newest = max((os.path.getmtime(os.path.join(BACKUP_DIR, f)) for f in recent), default=0)
        if datetime.now().timestamp() - newest > 7 * 86400:
            STORE.backup("자동백업", keep=12)
    except Exception:
        traceback.print_exc()


def backup_on_exit():
    try:
        if any(f.endswith(".xlsx") for f in os.listdir(DATA_DIR)):
            STORE.backup("종료백업", keep=10)
    except Exception:
        traceback.print_exc()


def cleanup_reports(days=90):
    try:
        limit = datetime.now().timestamp() - days * 86400
        for f in os.listdir(REPORT_DIR):
            p = os.path.join(REPORT_DIR, f)
            if f.endswith(".xlsx") and os.path.getmtime(p) < limit:
                os.remove(p)
    except Exception:
        traceback.print_exc()


# ================= 실행 =================
PORT_FILE = os.path.join(BASE, ".port")      # 실제로 잡은 포트 (8399가 막힌 PC에서는 다음 번호)
PORT_TRIES = 20
_LAST_HIT = [0.0]                            # 화면에서 마지막으로 요청이 온 시각 (브라우저 창 모드의 종료 판단)


@app.before_request
def _touch_last_hit():
    _LAST_HIT[0] = time.time()


def _ping(port, timeout=1.0):
    """그 포트에 이 프로그램이 떠 있는지 (/api/ping 이 버전을 돌려주는지)"""
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=timeout) as r:
            d = json.loads(r.read().decode("utf-8"))
        return bool(d.get("ok")) and "version" in d
    except Exception:
        return False


def _port_busy(port):
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _set_port(port):
    global PORT, URL
    PORT, URL = port, f"http://127.0.0.1:{port}"


def _already_running():
    """이미 실행 중인 이 프로그램이 있으면 그 포트로 URL 을 맞추고 True"""
    cands = []
    try:
        with open(PORT_FILE, encoding="utf-8") as f:
            cands.append(int(f.read().strip()))
    except Exception:
        pass
    cands.append(PORT)
    for p in dict.fromkeys(cands):
        if _ping(p):
            _set_port(p)
            return True
    return False


def _start_server():
    """창을 열기 전에 포트를 확실히 잡고 서버를 띄운다.
    8399가 다른 프로그램에 쓰이거나 Windows가 막아 둔 범위(Hyper-V 등)면 다음 번호를 쓴다."""
    from werkzeug.serving import make_server
    srv, errors, base = None, [], PORT
    for p in range(base, base + PORT_TRIES):
        if _port_busy(p):
            errors.append(f"{p}: 다른 프로그램이 사용 중")
            continue
        try:
            srv = make_server("127.0.0.1", p, app, threaded=True)
            break
        except OSError as e:
            errors.append(f"{p}: {e}")
    if srv is None:
        raise RuntimeError("프로그램 서버를 열 포트를 찾지 못했습니다.\n" + "\n".join(errors[-5:]))
    if errors:
        print("포트를 바꿔 실행합니다:", "; ".join(errors))
    _set_port(srv.server_port)
    try:
        with open(PORT_FILE, "w", encoding="utf-8") as f:
            f.write(str(PORT))
    except OSError:
        pass
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    for _ in range(40):
        if _ping(PORT):
            break
        time.sleep(0.25)
    print(f"서버 시작: {URL}")
    return srv


def _show_start_error(msg):
    """서버를 못 띄웠을 때 브라우저의 '연결할 수 없음' 대신 이유와 로그 위치를 보여 준다"""
    import html as _h
    log = os.path.join(BASE, "실행로그.txt")
    page = (f"<!DOCTYPE html><html lang='ko'><meta charset='utf-8'><title>교회관리 프로그램을 시작하지 못했습니다</title>"
            f"<body style=\"font-family:'Malgun Gothic',sans-serif;background:#f1f4f9;margin:0;padding:48px\">"
            f"<div style='max-width:640px;margin:auto;background:#fff;border-radius:14px;padding:28px 32px;"
            f"box-shadow:0 8px 30px rgba(20,30,60,.12)'><h2 style='margin-top:0'>프로그램을 시작하지 못했습니다</h2>"
            f"<pre style='white-space:pre-wrap;background:#f5f6f8;padding:12px;border-radius:8px'>{_h.escape(str(msg))}</pre>"
            f"<p>컴퓨터를 다시 켠 뒤 다시 실행해 보세요. 그래도 안 되면 아래 파일을 담당자에게 보내 주세요.</p>"
            f"<p><b>{_h.escape(log)}</b></p></div></body></html>")
    try:
        path = os.path.join(tempfile.gettempdir(), "교회관리_시작오류.html")
        with open(path, "w", encoding="utf-8") as f:
            f.write(page)
        if sys.platform == "win32":
            os.startfile(path)  # noqa
        else:
            webbrowser.open("file://" + path)
    except Exception:
        traceback.print_exc()


def _serve_with_browser(idle_limit=600, checks=6, interval=10):
    """브라우저 창으로 실행하고, 화면이 열려 있는 동안 서버를 유지한다.
    엣지·크롬 실행 파일은 이미 떠 있는 같은 창에 일을 넘기고 곧바로 끝나기도 하므로
    그 프로세스가 아니라 화면이 보내는 신호(/api/ping, 30초마다)로 창이 닫혔는지 판단한다.
    절전에서 깨어난 직후를 위해 '신호 없음'이 여러 번 연달아 확인될 때만 끝낸다."""
    _LAST_HIT[0] = time.time()
    _open_in_browser(URL)
    misses = 0
    while True:
        time.sleep(interval)
        misses = misses + 1 if time.time() - _LAST_HIT[0] > idle_limit else 0
        if misses >= checks:
            print("화면이 닫혀 있어 프로그램을 끝냅니다.")
            return


def _find_app_browser():
    for env in ("ProgramFiles(x86)", "ProgramFiles", "LocalAppData"):
        base = os.environ.get(env)
        if not base:
            continue
        for p in (os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"),
                  os.path.join(base, "Google", "Chrome", "Application", "chrome.exe")):
            if os.path.exists(p):
                return p
    return None


def _open_in_browser(url):
    browser = _find_app_browser()
    if browser:
        try:
            import subprocess
            profile = os.path.join(tempfile.gettempdir(), "church_app_profile")
            return subprocess.Popen([browser, f"--app={url}", f"--user-data-dir={profile}",
                                     "--no-first-run", "--no-default-browser-check", "--window-size=1366,880"])
        except Exception:
            pass
    webbrowser.open(url)
    return None


ICON_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "icon.ico")
APP_ID = "ChurchManager.ChurchApp"   # 작업표시줄 묶음용 앱 ID (설치 바로가기와 같아야 함)


def _set_app_id():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            pass


def _apply_window_icon(title, tries=60):
    """앱 창(파이썬 기본 아이콘)을 교회 아이콘으로 바꾼다 — 작업표시줄·Alt+Tab·창 제목줄"""
    if sys.platform != "win32" or not os.path.exists(ICON_PATH):
        return
    import ctypes, time
    from ctypes import wintypes
    u = ctypes.windll.user32
    u.LoadImageW.restype = wintypes.HANDLE
    u.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    u.FindWindowW.restype = wintypes.HWND
    u.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    u.SendMessageW.restype = ctypes.c_ssize_t
    u.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
    setcls = getattr(u, "SetClassLongPtrW", None) or u.SetClassLongW
    setcls.restype = ctypes.c_size_t
    setcls.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    big = u.LoadImageW(None, ICON_PATH, 1, u.GetSystemMetrics(11), u.GetSystemMetrics(12), 0x10)    # SM_CXICON
    small = u.LoadImageW(None, ICON_PATH, 1, u.GetSystemMetrics(49), u.GetSystemMetrics(50), 0x10)  # SM_CXSMICON
    if not big:
        return
    for _ in range(tries):
        hwnd = u.FindWindowW(None, title)
        if hwnd:
            u.SendMessageW(hwnd, 0x0080, 1, big)            # WM_SETICON, ICON_BIG
            u.SendMessageW(hwnd, 0x0080, 0, small or big)   # ICON_SMALL
            setcls(hwnd, -14, big)                          # GCLP_HICON
            setcls(hwnd, -34, small or big)                 # GCLP_HICONSM
            return
        time.sleep(0.25)


def _start_or_explain():
    try:
        _start_server()
        return True
    except Exception as e:
        traceback.print_exc()
        _show_start_error(e)
        return False


def run_browser():
    if _already_running():
        print(f"이미 실행 중인 프로그램이 있어 창만 엽니다: {URL}")
        _open_in_browser(URL)
        return
    if not _start_or_explain():
        return
    print(f"브라우저에서 엽니다: {URL}")
    _serve_with_browser()


def run_desktop():
    if "--browser" in sys.argv:
        return run_browser()
    _set_app_id()
    if _already_running():
        print(f"이미 실행 중인 프로그램이 있어 창만 엽니다: {URL}")
        _open_in_browser(URL)
        return
    if not _start_or_explain():
        return
    try:
        import webview
        title = STORE.setting("교회명", "교회관리") + " 관리 프로그램"
        win = webview.create_window(title, URL, width=1366, height=880, min_size=(1024, 680))
        fix = lambda: threading.Thread(target=_apply_window_icon, args=(title,), daemon=True).start()
        try:
            win.events.shown += fix
        except Exception:
            pass
        fix()
        try:
            webview.start(icon=ICON_PATH)
        except TypeError:
            webview.start()
    except Exception as e:
        print("앱 창을 열 수 없어 브라우저로 실행합니다:", repr(e))
        traceback.print_exc()
        _serve_with_browser()


def ensure_data_files():
    created = []
    for fname in store.FILES:
        path = os.path.join(DATA_DIR, fname + ".xlsx")
        if not os.path.exists(path):
            STORE.save_file(fname)
            created.append(fname)
    if created:
        print("데이터 파일 생성:", ", ".join(created))
    ensure_users()


def _setup_log():
    """콘솔 없이(pythonw) 실행할 때 출력과 오류를 실행로그.txt 에 남긴다"""
    if "--log" not in sys.argv and sys.stdout is not None:
        return
    path = os.path.join(BASE, "실행로그.txt")
    try:
        if os.path.exists(path) and os.path.getsize(path) > 1_000_000:
            os.replace(path, path + ".old")
        f = open(path, "a", encoding="utf-8", buffering=1)
        f.write(f"\n===== 시작 {datetime.now():%Y-%m-%d %H:%M:%S} · 버전 {APP_VERSION} =====\n")
        sys.stdout = sys.stderr = f
    except Exception:
        pass


if __name__ == "__main__":
    import atexit, logging
    _setup_log()
    try:
        import platform
        print(f"Python {sys.version.split()[0]} · {platform.platform()} · {' '.join(sys.argv[1:])}")
    except Exception:
        pass
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    ensure_data_files()
    auto_backup_weekly()
    cleanup_reports()
    atexit.register(backup_on_exit)
    atexit.register(STORE.flush)
    if "--browser" in sys.argv:
        print("교회관리 프로그램을 시작합니다... (브라우저 모드)")
        run_browser()
    elif "--desktop" in sys.argv:
        print("교회관리 프로그램을 시작합니다...")
        run_desktop()
    else:
        if "--no-browser" not in sys.argv:
            threading.Timer(0.8, lambda: webbrowser.open(URL)).start()
        print(f"교회관리 프로그램이 시작되었습니다: {URL}")
        app.run(host="127.0.0.1", port=PORT, debug=False, threaded=True)
# EOF-server
