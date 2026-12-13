# -*- coding: utf-8 -*-
import io
from datetime import date
from openpyxl import Workbook, load_workbook
from store import STORE
from conftest import fresh_import


def xlsx(rows):
    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    b = io.BytesIO()
    wb.save(b)
    b.seek(0)
    return b


def j(r):
    return r.get_json()


def test_fin_upload_preview_and_commit(master):
    f = xlsx([["날짜", "구분", "계정", "이름", "금액", "비고"],
              ["2026-11-08", "수입", "십일조", "박집사", "50,000", ""],
              ["2026.11.8", "", "주일대예배", "", 12000, ""],           # 무명
              [date(2026, 11, 8), "수입", "없는계정", "김목사", 1000, ""],  # 계정 확인 필요
              ["2026-01-04", "수입", "십일조", "김목사", 300000, ""],     # 이미 있는 거래(중복 의심)
              ["2026-11-08", "지출", "공과금", "전기요금", 90000, ""],
              ["2026-11-08", "수입", "십일조", "예시사람", 1, "예시"],     # 예시 줄은 건너뜀
              ["", "", "", "", "", ""]])
    r = master.post("/api/fin/import/preview", data={"file": (f, "a.xlsx"), "book": "202601"},
                    content_type="multipart/form-data")
    d = j(r)
    assert d["ok"], d
    rows = d["rows"]
    assert len(rows) == 5
    assert rows[0]["교인번호"] == "000201" and rows[0]["금액"] == 50000 and rows[0]["상태"] == "정상"
    assert rows[1]["유형"] == "무명" and rows[1]["날짜"] == "2026-11-08"
    assert rows[2]["상태"] == "확인필요" and not rows[2]["선택"]
    assert rows[3]["상태"] == "중복의심" and not rows[3]["선택"]
    assert rows[4]["구분"] == "지출" and rows[4]["계정코드"] == "010101"
    before = len(STORE.transactions("202601"))
    items = [dict(x, 장부번호="202601") for x in rows if x["선택"]]
    r = master.post("/api/transactions/bulk", json={"장부번호": "202601", "items": items})
    assert j(r)["건수"] == 3
    assert len(STORE.transactions("202601")) == before + 3
    for t in j(r)["rows"]:
        master.delete(f"/api/transactions/202601/{t['번호']}")


def test_fin_upload_bank_statement(master):
    STORE.data["자동분류"] = []
    f = xlsx([["○○은행 거래내역"], [],
              ["거래일시", "적요", "보낸분", "출금액", "입금액", "잔액"],
              ["2026-11-08 10:21:03", "인터넷", "박집사", "", "30,000", "100"],
              ["2026-11-09 09:00:00", "자동이체", "관리비", "200,000", "", "100"]])
    r = master.post("/api/fin/import/preview", data={"file": (f, "bank.xlsx"), "book": "202601", "account": ""},
                    content_type="multipart/form-data")
    d = j(r)
    assert d["ok"], d
    a, b = d["rows"]
    assert a["구분"] == "수입" and a["금액"] == 30000 and a["날짜"] == "2026-11-08"
    assert b["구분"] == "지출" and b["금액"] == 200000
    assert a["상태"] == "확인필요"   # 계정이 없으니 골라야 함


def test_fin_template(master):
    r = master.get("/api/fin/import/template?book=202601")
    wb = load_workbook(io.BytesIO(r.data))
    assert wb.sheetnames[:2] == ["입력", "계정목록"]


def test_member_upload_new_and_update(master):
    f = xlsx([["교인번호", "가족번호", "성명", "가족관계", "생일", "휴대폰", "구역", "직분"],
              ["000201", "", "박집사", "", "", "01099998888", "", "장로"],   # 고치기 (직분)
              ["", "새가정", "새아빠", "본인", "1980.1.2", "", "믿음구역", ""],
              ["", "새가정", "새엄마", "처", "1982-03-04", "", "", ""],
              ["", "", "", "", "", "", "", ""]])
    r = master.post("/api/members/import/preview", data={"file": (f, "m.xlsx")}, content_type="multipart/form-data")
    d = j(r)
    assert d["ok"], d
    up, n1, n2 = d["rows"]
    assert up["모드"] == "update" and up["변경"]["직분"]["후"] == "장로" and up["변경"]["휴대폰"]["후"] == "010-9999-8888"
    assert n1["모드"] == "new" and n1["자료"]["생일"] == "1980-01-02" and n1["자료"]["구역번호"] == "010101"
    r = master.post("/api/members/import/commit", json={"items": [up, n1, n2]})
    d = j(r)
    assert d["추가"] == 2 and d["수정"] == 1 and d["이력"] == 1
    a, b = (STORE.member(c) for c in d["새번호"])
    assert a["가족번호"] == b["가족번호"] and a["가족관계"] == "본인"
    assert STORE.member("000201")["직분"] == "장로"
    fresh_import()


BANK_HTML = """<html><head><meta charset="utf-8"></head><body>
<table><tr><td>예금주</td><td>시험교회</td></tr><tr><td>조회기간</td><td>2026.11.01~2026.11.30</td></tr></table>
<table>
<tr><th>거래일시</th><th>적요</th><th>보낸분/받는분</th><th>출금액(원)</th><th>입금액(원)</th><th>잔액(원)</th></tr>
<tr><td>2026.11.08 09:10:11</td><td>모바일</td><td>박집사</td><td>0</td><td>100,000</td><td>1</td></tr>
<tr><td>2026.11.08 10:00:00</td><td>인터넷</td><td>김목사십일조</td><td>0</td><td>70,000</td><td>1</td></tr>
<tr><td>2026.11.09 08:00:00</td><td>자동이체</td><td>한국전력</td><td>45,000</td><td>0</td><td>1</td></tr>
<tr><td>합계</td><td></td><td></td><td>45,000</td><td>170,000</td><td></td></tr>
</table></body></html>"""


def test_bank_html_xls_split_and_learn(master):
    STORE.data["자동분류"] = []
    def up():
        f = io.BytesIO(BANK_HTML.encode("utf-8"))
        r = master.post("/api/fin/import/preview", data={"file": (f, "거래내역조회.xls"), "book": "202601"},
                        content_type="multipart/form-data")
        d = j(r)
        assert d["ok"], d
        return d["rows"]
    a, b, c = up()                     # 합계 줄은 건너뜀
    assert a["구분"] == "수입" and a["교인번호"] == "000201" and a["금액"] == 100000 and a["적요"] == "모바일"
    assert b["내역"] == "김목사" and b["교인번호"] == "000101" and b["계정코드"] == "020101"   # 이름+십일조 분리
    assert b["상태"] == "주의"
    assert c["구분"] == "지출" and c["상태"] == "확인필요" and c["원문"] == "한국전력"
    c["계정코드"] = "010101"           # 사람이 공과금으로 고름
    a["계정코드"] = "020101"
    r = master.post("/api/transactions/bulk", json={"장부번호": "202601", "items": [a, c]})
    assert j(r)["기억"] == 2
    a2, b2, c2 = up()
    assert c2["계정코드"] == "010101" and "지난번" in " ".join(c2["안내"])          # 기억한 분류 적용
    assert a2["계정코드"] == "020101" and a2["상태"] == "중복의심"                    # 방금 등록한 것은 중복 의심
    for t in j(r)["rows"]:
        master.delete(f"/api/transactions/202601/{t['번호']}")
    rows = j(master.get("/api/rows/자동분류"))["rows"]
    assert {x["원문"] for x in rows} >= {"한국전력", "박집사"}


def test_guess_account_bank_shorthand():
    """은행 메모의 줄임말(주정·주일헌금·감사헌금·(비전)·구제)을 이 교회 계정 이름에 잇는다"""
    import bulk
    accs = [{"구분": "수입", "관": "주일헌금", "목": "주일대예배", "계정코드": "1"},
            {"구분": "수입", "관": "주일헌금", "목": "주일비전예배", "계정코드": "2"},
            {"구분": "수입", "관": "감사헌금", "목": "일반감사헌금", "계정코드": "3"},
            {"구분": "수입", "관": "감사헌금", "목": "생일감사헌금", "계정코드": "4"},
            {"구분": "수입", "관": "십일조헌금", "목": "십일조", "계정코드": "5"},
            {"구분": "수입", "관": "지정헌금", "목": "구제헌금", "계정코드": "6"},
            {"구분": "지출", "관": "관리비", "목": "주일식사", "계정코드": "9"}]
    g = lambda w: (bulk.guess_account(w, accs) or {}).get("계정코드")
    assert g("주정") == "1" and g("주정헌금") == "1" and g("주일헌금") == "1"
    assert g("감사헌금") == "3" and g("감사") == "3" and g("생일감사") == "4"
    assert g("비전") == "2" and g("십일조") == "5" and g("구제") == "6" and g("십일") == "5"
    assert g("임직감사") is None and g("a") is None
