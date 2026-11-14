# -*- coding: utf-8 -*-
"""테스트 환경: 매 세션 임시 폴더를 프로그램 폴더처럼 쓰고, 가짜 SC2000 백업을 가져온다."""
import os, sys, shutil, tempfile
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = tempfile.mkdtemp(prefix="church_test_")
os.environ["CHURCH_BASE"] = BASE
sys.path.insert(0, os.path.join(ROOT, "program"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fixture_dbf  # noqa: E402
import store  # noqa: E402
import server  # noqa: E402
import importer  # noqa: E402

ZIP, SRC = fixture_dbf.build(os.path.join(BASE, "fixture"))


def fresh_import():
    """깨끗한 상태에서 가짜 백업을 다시 가져오기"""
    shutil.rmtree(store.DATA_DIR, ignore_errors=True)
    os.makedirs(store.DATA_DIR, exist_ok=True)
    store.STORE.reload()
    server.ensure_data_files()
    res = importer.import_backup(ZIP)
    server.ensure_users()
    return res


@pytest.fixture(scope="session")
def imported():
    return fresh_import()


def login(client, uid="pastor", pw="pastor"):
    r = client.post("/api/login", json={"아이디": uid, "비밀번호": pw})
    assert r.status_code == 200, r.get_json()
    return r.get_json()


@pytest.fixture()
def app():
    server.app.config["TESTING"] = True
    return server.app


@pytest.fixture()
def master(app, imported):
    c = app.test_client()
    login(c)
    with c.session_transaction() as s:  # 테스트에서는 비밀번호 변경 강제를 건너뜀
        s["변경필요"] = False
    return c


@pytest.fixture()
def finance_user(app, imported):
    c = app.test_client()
    login(c, "income", "income")
    with c.session_transaction() as s:
        s["변경필요"] = False
    return c


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(BASE, ignore_errors=True)
