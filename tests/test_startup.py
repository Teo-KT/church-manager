# -*- coding: utf-8 -*-
"""프로그램 시작: 포트가 막혀도 다음 번호로 서버를 띄우고, 브라우저 창 모드에서는 화면 신호로만 끝낸다"""
import socket
import threading
import time
import server


def _restore(old):
    server._set_port(old)


def test_start_server_skips_busy_port(tmp_path, monkeypatch, imported):
    monkeypatch.setattr(server, "PORT_FILE", str(tmp_path / ".port"))
    old = server.PORT
    blocker = socket.socket()
    blocker.bind(("127.0.0.1", 0))
    blocker.listen(1)
    busy = blocker.getsockname()[1]
    server._set_port(busy)
    srv = None
    try:
        srv = server._start_server()
        assert server.PORT != busy                       # 막힌 포트는 건너뜀
        assert server._ping(server.PORT)                 # 창을 열기 전에 이미 응답함
        assert (tmp_path / ".port").read_text(encoding="utf-8") == str(server.PORT)
        # 다음 실행은 포트 파일을 보고 떠 있는 프로그램을 찾는다
        running = server.PORT
        server._set_port(busy)
        assert server._already_running() and server.PORT == running
    finally:
        if srv:
            srv.shutdown()
        blocker.close()
        _restore(old)


def test_browser_mode_exits_only_after_screen_signal_stops(monkeypatch):
    opened = []
    monkeypatch.setattr(server, "_open_in_browser", lambda url: opened.append(url))
    done = threading.Event()

    def run():
        server._serve_with_browser(idle_limit=0.3, checks=3, interval=0.05)
        done.set()

    t = threading.Thread(target=run, daemon=True)
    t.start()
    # 화면이 신호를 보내는 동안은 끝나지 않는다 (엣지 실행 파일이 곧바로 끝나도 상관없음)
    for _ in range(12):
        server._LAST_HIT[0] = time.time()
        time.sleep(0.05)
    assert not done.is_set() and opened
    # 신호가 끊기면 잠시 뒤 끝난다
    assert done.wait(3)
