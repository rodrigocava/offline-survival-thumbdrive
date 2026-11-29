import json
import socket
import subprocess
import sys
import time

from survival import services as svcmod
from survival.platform_info import Layout
from survival.services import Services


def test_estimate_comes_from_file_sizes_then_from_the_last_start(tmp_path):
    s = Services(Layout(tmp_path))
    (tmp_path / "library" / "zims").mkdir(parents=True)
    (tmp_path / "library" / "zims" / "a.zim").write_bytes(b"x" * 1000)
    assert 19 < s._guess("library") < 21                      # ~20 s base for a tiny library
    s._boot_start("library")
    s.boot["library"]["since"] -= 42
    s._boot_end("library", True)
    assert json.loads((tmp_path / "logs" / "startup.json").read_text())["library"] == 42
    assert s._guess("library") == 42                          # next start uses this drive's real time
    st = s.startup()["library"]
    assert st["state"] == "ready" and st["elapsed"] == 42


def test_failed_start_is_not_saved_and_ai_times_are_per_model(tmp_path):
    s = Services(Layout(tmp_path))
    s.current_size = "small"
    s._boot_start("ai")
    s._boot_end("ai", False)
    assert s.startup()["ai"]["state"] == "failed"
    assert not (tmp_path / "logs" / "startup.json").exists()
    s._boot_start("ai")
    s._boot_end("ai", True)
    assert "ai:small" in json.loads((tmp_path / "logs" / "startup.json").read_text())


def test_watch_port_marks_ready_when_the_program_answers(tmp_path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    srv = f"import socket,time;time.sleep(1.5);s=socket.socket();s.bind(('127.0.0.1',{port}));s.listen();time.sleep(30)"
    p = subprocess.Popen([sys.executable, "-c", srv])
    try:
        s = Services(Layout(tmp_path))
        s._boot_start("routes")
        assert s.startup()["routes"]["state"] == "starting"
        s._watch_port("routes", p, port, limit=20)
        assert s.startup()["routes"]["state"] == "ready" and s.startup()["routes"]["elapsed"] >= 1
    finally:
        p.kill()
    dead = subprocess.Popen([sys.executable, "-c", "pass"])
    dead.wait()
    s._boot_start("library")
    s._watch_port("library", dead, port, limit=5)
    assert s.startup()["library"]["state"] == "failed"
