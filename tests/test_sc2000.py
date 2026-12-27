# -*- coding: utf-8 -*-
"""SC2000용 백업(rar) 만들기: 원본 보존, 달라진 자료 반영, 색인, 다시 읽어 확인하기"""
import io
import os
import re
import struct
import pytest
import conftest
import foxfile
import importer
import sc2000
import store
from store import STORE


@pytest.fixture(scope="module", autouse=True)
def fresh():
    conftest.fresh_import()


@pytest.fixture()
def db(fresh):
    yield
    conftest.fresh_import()


def unpack(res, tmp_path):
    out = tmp_path / "out"
    out.mkdir(exist_ok=True)
    importer.extract_archive(os.path.join(res["폴더"], res["파일"]), str(out))
    return str(out)


def blank(sheet, **kw):
    return {**{c: "" for c in store.SCHEMA[sheet]}, "_id": store.new_id(), **kw}


def find(sheet, **kw):
    return next(r for r in STORE.data[sheet] if all(r[k] == v for k, v in kw.items()))


def changes(res):
    return {r["자료"]: (r["추가"], r["변경"], r["삭제"]) for r in res["변경"]}


def test_nothing_changed_gives_original_files(db, tmp_path):
    res = sc2000.export()
    assert re.fullmatch(r"B\d{6}\.rar", res["파일"]) and res["변경"] == [] and res["바탕"]["이름"] == "B260101.zip"
    out = unpack(res, tmp_path)
    names = {f for f in os.listdir(conftest.SRC) if not f.startswith("__rar")}
    assert set(os.listdir(out)) == names
    for f in names:
        with open(os.path.join(conftest.SRC, f), "rb") as a, open(os.path.join(out, f), "rb") as b:
            assert a.read() == b.read(), f


def test_rar_is_stored_and_readable_by_old_versions(db):
    res = sc2000.export()
    with open(os.path.join(res["폴더"], res["파일"]), "rb") as f:
        b = f.read()
    assert b[:7] == b"Rar!\x1a\x07\x00"
    at, seen = 20, 0
    while at < len(b):
        kind, flags, size = struct.unpack_from("<BHH", b, at + 2)
        packed, full = struct.unpack_from("<II", b, at + 7)
        assert (kind, flags, packed) == (0x74, 0x8000, full) and b[at + 24:at + 26] == bytes((20, 0x30))
        at += size + packed
        seen += 1
    assert at == len(b) and seen == len(os.listdir(conftest.SRC)) - 1


def test_changes_go_back_to_sc2000(db, tmp_path):
    d = STORE.data
    park = find("교인", 교인번호="000201")
    park.update(주소="서울시 테스트구 새주소로 2", 구역번호="010101", 메모="첫 줄\n둘째 줄")
    find("구역", 구역번호="010201")["구역"] = "사랑구역"
    d["교인"].remove(find("교인", 교인번호="000203"))
    d["교인"].append(blank("교인", 교인번호="000501", 가족번호="0005", 성명="새교인", 생일="1988-02-29", 가족관계="본인", 재적구분="새신자",
                         양음="양", 성별="여", 구역번호="010201", 이메일="아주" * 20 + "@긴주소"))
    d["가족"].append(blank("가족", 가족번호="0005", 대표성도="새교인", 가족수=1))
    d["심방"].append(blank("심방", 심방일="2026-05-03", 교인번호="000501", 제목="첫 심방", 예배내용="환영\n기도 😀"))
    d["기초코드"].append(blank("기초코드", 분류번호=4, 분류명="예배", 코드=3, 내용="새벽기도", 구분=0))
    d["출결"].append(blank("출결", 교인번호="000501", 연도=2026, 모임="새벽기도", 주1="1", 주53="1"))
    row = next(r for r in d["출결"] if r["교인번호"] == "000201" and r["모임"] == "주일대예배")
    row["주6"] = "1"
    t = STORE.transactions("202601")
    gone = t.pop(1)
    t[0]["금액"] = 310000
    base = {k: gone[k] for k in ("구분", "계정코드", "관", "항", "목")}
    t.append(blank("거래", 날짜="2026-06-07", 유형="성도", 교인번호="000501", 내역="새교인", 금액=50000, 비고="비고", **base))
    d["장부"].append(blank("장부", 장부번호="202701", 연도="2027", 장부명="2027년도 예산", 구분="일반예산", 시작일="2027-01-01",
                         종료일="2027-12-31", 수입표시레벨=3, 지출표시레벨=3))
    d["계정과목"] += [{**a, "장부번호": "202701", "_id": store.new_id()} for a in list(d["계정과목"]) if a["장부번호"] == "202601"]
    STORE.transactions("202701").append(blank("거래", 날짜="2027-01-03", 유형="무명", 금액=7000, **base))

    res = sc2000.export()
    got = changes(res)
    assert got["교인"] == (1, 1, 1) and got["거래"] == (2, 1, 1) and got["장부"] == (1, 0, 0) and got["출결"] == (1, 1, 0)
    assert got["구역"] == (0, 1, 0) and got["심방"] == (1, 0, 0) and got["계정과목"] == (5, 0, 0)
    notes = " ".join(res["안내"])
    assert "거래의 비고 1건" in notes and "교인의 이메일 1건" in notes and "심방의 예배내용 1건" in notes

    out = unpack(res, tmp_path)
    saint = foxfile.Table(os.path.join(out, "SAINT.DBF"))
    people = {saint.get(r, "CODE"): r for r in saint.rows}
    r = people["000201"]
    assert saint.get(r, "BIGO") == "첫 줄\r\n둘째 줄" and saint.get(r, "MYSTERY") == "모르는 칸"      # 모르는 칸은 그대로
    assert saint.get(r, "GYOKU") == "믿음구역" and saint.get(people["000202"], "GYOKU") == "사랑구역"   # 구역 이름 사본도 갱신
    assert "000203" not in people and saint.get(people["000501"], "GUBUN") == 2
    chul = foxfile.Table(os.path.join(out, "CHUL.DBF"))
    codes = foxfile.Table(os.path.join(out, "CODE.DBF"))
    wno = next(codes.get(x, "WNO") for x in codes.rows if codes.get(x, "CONT") == "새벽기도")
    new = next(x for x in chul.rows if chul.get(x, "CODE") == "000501")
    assert wno and chul.get(new, "WNO") == wno and (chul.get(new, "A1"), chul.get(new, "A53"), chul.get(new, "ATOT")) == ("출", "출", 2)
    marks = [x for x in chul.rows if chul.get(x, "CODE") == "000201"]
    assert len(marks) == 1 and chul.get(marks[0], "ATOT") == 4                     # 나뉘어 있던 두 줄이 합쳐짐
    _, trans, _, totals = importer.convert(out)
    assert totals["202601"][0] == len(t) and totals["202701"] == (1, 7000, 0) and trans["202701"][0]["유형"] == "무명"


def test_indexes_match_the_data(db, tmp_path):
    for i in range(300):
        STORE.transactions("202601").append(blank("거래", 날짜=f"2026-{i % 12 + 1:02}-{i % 28 + 1:02}", 구분="지출", 계정코드="010101", 관="(경)시설비",
                                                  항="1-01", 목="공과금", 내역=f"물품 {i * 7919 % 300}", 금액=i))
    out = unpack(sc2000.export(), tmp_path)
    t = foxfile.Table(os.path.join(out, "MN202601.DBF"))
    with open(os.path.join(out, "MN202601.CDX"), "rb") as f:
        b = f.read()
    where = {k.strip(): at for k, at in foxfile.cdx_keys(b, 0, b" ")}
    amount = [n for _, n in foxfile.cdx_keys(b, where[b"AMT1"])]
    assert sorted(amount) == list(range(1, len(t.rows) + 1))
    values = [t.get(t.rows[n - 1], "AMT1") for n in amount]
    assert values == sorted(values) and values[0] == -20000
    day = [(k.rstrip(), n) for k, n in foxfile.cdx_keys(b, where[b"P_DATE"], b" ")]
    assert day == sorted(day) and len(day) == len(t.rows)
    for k, n in day:
        r = t.rows[n - 1]
        assert k.decode() == t.get(r, "P_DATE")[2:].replace("-", "/") + str(t.get(r, "GUBUN")) + t.get(r, "MNO")
    text = [n for _, n in foxfile.cdx_keys(b, where[b"CONT"])]
    assert sorted(text) == sorted(amount)


def test_wrong_result_is_not_handed_out(db, monkeypatch):
    write = sc2000.write_rar

    def broken(path, files):
        src = dict(files)["MN202601.DBF"]
        t = foxfile.Table(src)
        t.put(t.rows[0], "AMT1", 1)
        t.save()
        write(path, files)
    monkeypatch.setattr(sc2000, "write_rar", broken)
    before = set(os.listdir(sc2000.OUT_DIR)) if os.path.isdir(sc2000.OUT_DIR) else set()
    with pytest.raises(RuntimeError, match="202601"):
        sc2000.export()
    assert before == (set(os.listdir(sc2000.OUT_DIR)) if os.path.isdir(sc2000.OUT_DIR) else set())


def test_api(db, master, finance_user):
    assert finance_user.post("/api/sc2000/export", json={}).status_code == 403
    assert finance_user.get("/api/sc2000/base").status_code == 403
    assert master.get("/api/sc2000/base").get_json()["바탕"]["이름"] == "B260101.zip"
    assert os.path.basename(sc2000.BASE_ZIP) not in str(master.get("/api/import/local").get_json()["rows"])
    assert master.post("/api/sc2000/export", json={"file": "../../밖.rar"}).status_code == 400
    os.remove(sc2000.BASE_ZIP)
    r = master.post("/api/sc2000/export", json={})
    assert r.status_code == 400 and "골라" in r.get_json()["error"]
    with open(conftest.ZIP, "rb") as f:
        r = master.post("/api/sc2000/export", data={"file": (io.BytesIO(f.read()), "B260315.zip")})
    assert r.get_json()["바탕"]["이름"] == "B260315.zip" and os.path.exists(sc2000.BASE_ZIP)


def test_line_breaks_do_not_double(db):
    for _ in range(2):
        STORE.reload()
        note = find("심방", 제목="대심방")
        assert note["예배내용"] == "시편 23편\n찬송 1장"
        STORE.save_sheet("심방")
        STORE.flush()
