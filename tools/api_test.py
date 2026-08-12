# -*- coding: utf-8 -*-
"""전체 API 자동 검증 스크립트 (테스트 데이터 사본에서 실행)"""
import os, sys, shutil, subprocess, time, json, urllib.request, urllib.parse, tempfile, http.cookiejar

OPENER = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

BASE = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = "http://127.0.0.1:8399"
PASS, FAIL = [], []


def call(method, path, body=None):
    path = urllib.parse.quote(path, safe="/?&=:")
    req = urllib.request.Request(URL + path, method=method)
    req.add_header("Content-Type", "application/json")
    data = json.dumps(body).encode() if body is not None else None
    with OPENER.open(req, data, timeout=30) as r:
        return json.loads(r.read().decode())


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(f"  {'OK  ' if cond else 'FAIL'} {name} {detail}")


def main():
    tmp = tempfile.mkdtemp(prefix="church_test_")
    shutil.copytree(os.path.join(BASE, "데이터"), os.path.join(tmp, "데이터"))
    env = dict(os.environ, CHURCH_BASE=tmp)
    proc = subprocess.Popen([sys.executable, os.path.join(BASE, "program", "server.py"),
                             "--no-browser"],
                            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        for _ in range(40):
            time.sleep(0.5)
            try:
                call("GET", "/api/bootstrap")
                break
            except Exception:
                if proc.poll() is not None:
                    print(proc.stderr.read().decode())
                    sys.exit(1)
        run_tests()
    finally:
        proc.terminate()
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n결과: {len(PASS)} 통과 / {len(FAIL)} 실패")
    if FAIL:
        print("실패 목록:", FAIL)
        sys.exit(1)


def run_tests():
    print("== 로그인/권한 ==")
    b0 = call("GET", "/api/bootstrap")
    check("로그인 전 잠금", b0.get("로그인필요") is True)
    bad = False
    try:
        call("POST", "/api/login", {"아이디": "pastor", "비밀번호": "wrong"})
    except Exception:
        bad = True
    check("잘못된 비번 거절", bad)
    r = call("POST", "/api/login", {"아이디": "income", "비밀번호": "income"})
    check("재정 로그인", r["ok"] and r["권한"] == "일반" and "entry" in r["메뉴"] and "members" not in r["메뉴"])
    blocked = False
    try:
        call("POST", "/api/members", {"성명": "권한테스트"})
    except Exception:
        blocked = True
    check("재정 권한 교적수정 차단", blocked)
    blocked2 = False
    try:
        call("POST", "/api/reports/members", {"gubun": "전체"})
    except Exception:
        blocked2 = True
    check("재정 권한 교인명부 차단", blocked2)
    t_ok = call("GET", "/api/transactions?book=202601")
    check("재정 권한 거래조회 허용", t_ok["ok"])
    r = call("POST", "/api/login", {"아이디": "pastor", "비밀번호": "pastor"})
    check("마스터 로그인", r["ok"] and r["권한"] == "마스터" and len(r["메뉴"]) == 14)
    # 메뉴권한 계정 생성/적용 시나리오
    r = call("POST", "/api/rows/사용자", {"아이디": "chulsu", "비밀번호": "1234", "권한": "일반",
                                      "이름": "교적담당", "메뉴권한": "members,family,reports"})
    check("계정 추가(메뉴지정)", r["ok"])
    r = call("POST", "/api/login", {"아이디": "chulsu", "비밀번호": "1234"})
    check("지정메뉴 로그인", r["ok"] and set(r["메뉴"]) == {"members", "family", "reports"})
    ok_w = call("POST", "/api/members", {"성명": "권한확인용", "재적구분": "등록교인"})
    check("허용메뉴 쓰기(교인)", ok_w["ok"])
    call("DELETE", f"/api/members/{ok_w['교인번호']}")
    blocked3 = False
    try:
        call("POST", "/api/transactions", {"장부번호": "202601", "날짜": "2026-01-01",
                                           "구분": "수입", "계정코드": "x", "금액": 1})
    except Exception:
        blocked3 = True
    check("비허용메뉴 쓰기 차단(재정)", blocked3)
    r = call("POST", "/api/login", {"아이디": "pastor", "비밀번호": "pastor"})
    check("마스터 재로그인", r["ok"])

    print("== 부트스트랩/조회 ==")
    b = call("GET", "/api/bootstrap")
    check("bootstrap", b["ok"] and len(b["장부"]) >= 97 and len(b["교인"]) == 100)
    d = call("GET", "/api/stats/dashboard")
    check("dashboard", d["ok"] and d["재적교인"] > 0 and d["재정"]["장부명"] != "")
    sm = call("GET", "/api/stats/members")
    check("stats/members", sm["ok"] and len(sm["연령"]) > 0)
    sf = call("GET", "/api/stats/finance?book=202601")
    check("stats/finance", sf["ok"] and len(sf["월별"]) > 0 and len(sf["예산대비"]) > 0)
    sa = call("GET", "/api/stats/attendance?year=2025")
    check("stats/attendance", sa["ok"])

    print("== 거래 정합성 ==")
    t = call("GET", "/api/transactions?book=202601")
    tin = sum(x["금액"] for x in t["rows"] if x["구분"] == "수입")
    tout = sum(x["금액"] for x in t["rows"] if x["구분"] == "지출")
    check("202601 합계", tin == 114792302 and tout == 112016288, f"{tin:,}/{tout:,}")
    t2 = call("GET", "/api/transactions?book=200001")
    check("200001 건수", len(t2["rows"]) == 416, len(t2["rows"]))

    print("== 거래 CRUD ==")
    accs = call("GET", "/api/accounts?book=202601")["rows"]
    acc = next(a for a in accs if a["구분"] == "수입")
    r = call("POST", "/api/transactions", {"장부번호": "202601", "날짜": "2026-03-01",
             "구분": "수입", "계정코드": acc["계정코드"], "내역": "테스트헌금",
             "교인번호": "000101", "금액": 12345})
    no = r["번호"]
    check("거래 추가", r["ok"])
    r = call("PUT", f"/api/transactions/202601/{no}", {"금액": 54321, "내역": "수정됨"})
    check("거래 수정", r["ok"])
    t3 = call("GET", "/api/transactions?book=202601&q=수정됨")
    check("거래 검색", len(t3["rows"]) == 1 and t3["rows"][0]["금액"] == 54321)
    r = call("DELETE", f"/api/transactions/202601/{no}")
    check("거래 삭제", r["ok"])
    t4 = call("GET", "/api/transactions?book=202601")
    tin2 = sum(x["금액"] for x in t4["rows"] if x["구분"] == "수입")
    check("삭제 후 합계 복원", tin2 == 114792302)

    print("== 교인 CRUD ==")
    r = call("POST", "/api/members", {"성명": "테스트교인", "가족번호": "", "성별": "남",
                                      "재적구분": "재적", "생일": "1990-05-05"})
    code = r["교인번호"]
    check("교인 추가(새가족)", r["ok"] and len(code) == 6)
    r = call("PUT", f"/api/members/{code}", {"직분": "성도", "휴대폰": "010-0000-0000"})
    check("교인 수정", r["ok"])
    m = call("GET", f"/api/members/{code}")
    check("교인 조회", m["row"]["직분"] == "성도")
    r = call("DELETE", f"/api/members/{code}")
    check("교인 삭제", r["ok"])

    print("== 출결 ==")
    r = call("POST", "/api/attendance/mark", {"교인번호": "000101", "연도": 2026, "주": 10, "값": "1"})
    check("출결 체크", r["ok"] and r["출석계"] >= 1)
    r = call("POST", "/api/attendance/mark", {"교인번호": "000101", "연도": 2026, "주": 10, "값": ""})
    check("출결 해제", r["ok"])
    r = call("POST", "/api/attendance/week", {"연도": 2026, "주": 11, "출석": ["000101", "000102"]})
    a = call("GET", "/api/attendance?year=2026")
    marked = {x["교인번호"] for x in a["rows"] if str(x.get("주11", "")).strip()}
    check("주간 일괄 출결", r["ok"] and {"000101", "000102"} <= marked, f"주11={len(marked)}명")

    print("== 장부/계정 ==")
    r = call("POST", "/api/books", {"연도": 2099, "장부명": "테스트장부",
                                    "계정복사장부": "202601", "이월금액": 1000000})
    yno = r["장부번호"]
    check("장부 생성(계정복사+이월)", r["ok"])
    accs2 = call("GET", f"/api/accounts?book={yno}")["rows"]
    check("계정 복사됨", len(accs2) >= len(accs) - 1, f"{len(accs2)}개")
    t5 = call("GET", f"/api/transactions?book={yno}")
    check("이월거래 생성", len(t5["rows"]) == 1 and t5["rows"][0]["금액"] == 1000000)
    r = call("POST", "/api/accounts", {"장부번호": yno, "구분": "지출", "관": "테스트관",
                                       "항": "01", "목": "테스트목", "예산액": 500000})
    check("계정 추가", r["ok"])
    r = call("POST", "/api/accounts/update", {"장부번호": yno, "구분": "지출",
             "계정코드": r["계정코드"], "목": "변경목", "예산액": 700000})
    check("계정 수정", r["ok"])
    failed = False
    try:
        call("DELETE", f"/api/books/{yno}")
    except Exception:
        failed = True
    check("거래있는 장부 삭제 거절", failed)
    no2 = t5["rows"][0]["번호"]
    call("DELETE", f"/api/transactions/{yno}/{no2}")
    r = call("DELETE", f"/api/books/{yno}")
    check("빈 장부 삭제", r["ok"])

    print("== 범용 시트 ==")
    r = call("POST", "/api/rows/심방", {"심방일": "2026-07-01", "교인번호": "000101",
                                      "제목": "테스트심방"})
    idx = r["_idx"]
    check("심방 추가", r["ok"])
    r = call("PUT", f"/api/rows/심방/{idx}", {"제목": "수정된심방"})
    check("심방 수정", r["ok"])
    r = call("DELETE", f"/api/rows/심방/{idx}")
    check("심방 삭제", r["ok"])

    print("== 보고서 (전체 26종) ==")
    reports = [
        ("cashbook", {"book": "202601", "from": "2026-01-01", "to": "2026-01-31", "label": "2026년 1월"}),
        ("ledger", {"book": "202601"}),
        ("summary", {"book": "202601", "from": "2026-01-01", "to": "2026-12-31", "title": "연계표"}),
        ("budget", {"book": "202601", "gubun": "전체"}),
        ("yoy", {"book": "202601", "prev": "202501"}),
        ("personal", {"book": "202601"}),
        ("receipt", {"year": "2025"}),
        ("members", {"gubun": "활동교인"}),
        ("families", {}),
        ("areas", {}),
        ("birthdays", {"month": 7}),
        ("newcomers", {"from": "2000-01-01", "to": "2026-12-31"}),
        ("attendance", {"year": 2025}),
        ("visits", {"from": "2000-01-01", "to": "2026-12-31"}),
        ("equipment", {}),
        ("sunday_stats", {"book": "202601", "from": "2026-01-01", "to": "2026-08-02"}),
        ("expense_detail", {"book": "202601", "from": "2026-01-01", "to": "2026-08-02"}),
        ("sunday_donors", {"book": "202601", "date": "2026-08-02"}),
        ("history_log", {"from": "2000-01-01", "to": "2026-12-31"}),
        ("personal_card", {"code": "000101"}),
        ("member_card", {"code": "000101"}),
        ("family_card", {"fcode": "0001"}),
        ("absentees", {"year": 2026, "n": 4}),
        ("leaders", {}),
        ("codes", {}),
        ("schedule", {"year": 2026, "month": 8}),
    ]
    for rtype, params in reports:
        try:
            r = call("POST", f"/api/reports/{rtype}", params)
            check(f"보고서 {rtype}", r["ok"] and r["file"].endswith(".xlsx"), r.get("file", ""))
        except Exception as e:
            check(f"보고서 {rtype}", False, str(e)[:80])

    print("== 지연 저장 flush ==")
    r = call("POST", "/api/flush")
    check("flush", r["ok"])

    print("== 백업 가져오기 (fixture) ==")
    fixture = os.environ.get("IMPORT_FIXTURE")
    if fixture and os.path.exists(fixture):
        import http.client, uuid
        boundary = uuid.uuid4().hex
        with open(fixture, "rb") as fh:
            fdata = fh.read()
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; "
                f"filename=\"fixture.zip\"\r\nContent-Type: application/zip\r\n\r\n").encode()                + fdata + f"\r\n--{boundary}--\r\n".encode()
        conn = http.client.HTTPConnection("127.0.0.1", 8399, timeout=120)
        conn.request("POST", "/api/import", body,
                     {"Content-Type": f"multipart/form-data; boundary={boundary}"})
        resp = conn.getresponse()
        d = json.loads(resp.read().decode())
        check("가져오기 실행", resp.status == 200 and d.get("ok"), str(d.get("error", ""))[:60])
        if d.get("ok"):
            b2 = call("GET", "/api/bootstrap")
            check("가져오기 후 장부 로드", len(b2["장부"]) >= 6, f"{len(b2['장부'])}개 장부")
            check("가져오기 검증 합계", d["거래건수"] > 0 and d["수입합계"] > 0)
    else:
        print("  (IMPORT_FIXTURE 미지정 - 건너뜀)")

    print("== 처음 시작하기 (엑셀 서식) ==")
    st = call("GET", "/api/setup/status")
    check("setup/status", st["ok"] and st["교인"] > 0 and st["비어있음"] is False)
    import io
    r0 = OPENER.open(URL + "/api/setup/template", timeout=60)
    tpl_bytes = r0.read()
    check("서식 내려받기", r0.status == 200 and len(tpl_bytes) > 8000, f"{len(tpl_bytes)//1024}KB")
    try:
        from openpyxl import load_workbook
        wbt = load_workbook(io.BytesIO(tpl_bytes))
        need = ["① 교회정보", "② 구역", "③ 교인", "④ 수입계정", "⑤ 지출계정"]
        check("서식 시트 구성", all(s in wbt.sheetnames for s in need))
        check("표준 계정과목 포함", wbt["④ 수입계정"].max_row > 10 and wbt["⑤ 지출계정"].max_row > 10)
    except ImportError:
        print("  (openpyxl 없음 - 서식 내용 검사 생략)")
    blocked_setup = False
    try:
        call("POST", "/api/login", {"아이디": "income", "비밀번호": "income"})
        OPENER.open(URL + "/api/setup/template", timeout=30)
    except Exception:
        blocked_setup = True
    check("일반 권한 초기설정 차단", blocked_setup)
    call("POST", "/api/login", {"아이디": "pastor", "비밀번호": "pastor"})

    print("== 설정/백업 ==")
    r = call("PUT", "/api/settings", {"고유번호": "123-45-67890"})
    check("설정 저장", r["ok"])
    r = call("POST", "/api/backup")
    check("백업 생성", r["ok"] and r["file"].startswith("백업_"))


if __name__ == "__main__":
    main()
# EOF-api_test
