import http.server
import socket
import threading

from survival import services
from survival.platform_info import Layout
from survival.services import Services


class FakeProc:
    def poll(self):
        return None


def test_ai_is_ready_only_after_a_warm_up_answer(tmp_path, monkeypatch):
    seen = []

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            seen.append(self.path)
            self.send_response(200)
            self.end_headers()

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            seen.append(self.path)
            assert svc.llm_state == "loading"          # not "ready" while warming up
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{}")

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = http.server.HTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(services, "LLM_PORT", port)
    svc = Services(Layout(tmp_path))
    p = FakeProc()
    svc.llm, svc.llm_state = p, "loading"
    try:
        svc._wait_ready(p)
    finally:
        srv.shutdown()
        srv.server_close()
    assert seen == ["/health", "/v1/chat/completions"]
    assert svc.llm_state == "ready"
