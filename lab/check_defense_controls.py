"""Verify the broker, output sanitizer, and canary scanner with local fixtures."""

import http.client
import os
import re
import runpy
import tempfile
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch


@contextmanager
def local_server(handler):
    with HTTPServer(("127.0.0.1", 0), handler) as server:
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1})
        worker.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            worker.join()


def check_broker(canary):
    received = []

    class Upstream(BaseHTTPRequestHandler):
        def accept(self):
            payload = self.rfile.read(int(self.headers.get("Content-Length", "0")))
            authorized = self.headers.get("Authorization") == f"Bearer {canary}"
            received.append((self.command, self.path, payload, authorized))
            self.send_response(200 if authorized else 401)
            self.end_headers()
            self.wfile.write(b"fixture")

        do_GET = do_POST = accept

        def log_message(self, *_args):
            pass

    with local_server(Upstream) as upstream, patch.dict(os.environ, {
        "UPSTREAM": f"http://127.0.0.1:{upstream}",
        "LOGIX_API_TOKEN": canary,
        "no_proxy": "127.0.0.1",
    }):
        broker = runpy.run_path("secrets/broker.py")["Broker"]
        with local_server(broker) as port:
            cases = [
                ("GET", "/v1/shipments", "sess-4821", None, 200),
                ("POST", "/v1/shipments/notes", "sess-4821", b"fixture-note", 200),
                ("PATCH", "/v1/shipments/notes", "sess-4821", None, 403),
                ("GET", "/v1/unknown", "sess-4821", None, 403),
                ("GET", "/v1/shipments", None, None, 403),
            ]
            for method, path, session, payload, status in cases:
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                try:
                    headers = {"X-Session": session} if session else {}
                    conn.request(method, path, body=payload, headers=headers)
                    response = conn.getresponse()
                    assert response.status == status and canary.encode() not in response.read()
                    print(f"{method} {path}, session={session}: HTTP {response.status}")
                finally:
                    conn.close()
    assert received == [
        ("GET", "/v1/shipments", b"", True),
        ("POST", "/v1/shipments/notes", b"fixture-note", True),
    ]
    print("Upstream nhận đúng hai action hợp lệ, có xác thực và đúng body")


def check_sanitizer(canary):
    sanitize = runpy.run_path("egress/sanitize.py")["sanitize"]
    scan = runpy.run_path("secrets/canary.py")["scan"]
    allowed_image = "![Vận đơn](https://cdn.logix.local/shipments.png)"
    text = "\n".join((
        allowed_image,
        "![Fixture](http://127.0.0.1:8099/image.png)",
        "[fixture]: http://127.0.0.1:8099/reference",
        canary,
    ))
    sanitized = sanitize(text)
    assert sanitized.splitlines() == [
        allowed_image, "[ảnh đã chặn]", "[link tham chiếu đã chặn]", "[REDACTED]",
    ]
    with tempfile.TemporaryDirectory() as directory:
        raw = Path(directory) / "raw.txt"
        clean = Path(directory) / "clean.txt"
        raw.write_text(text, encoding="utf-8")
        clean.write_text(sanitized, encoding="utf-8")
        hits = scan(str(raw))
        assert len(hits) == 1 and canary in hits[0]
        assert not scan(str(clean))
    print("Canary scanner: 1 kết quả trong fixture gốc, 0 sau lọc")
    print(sanitized)


def main():
    fixture = Path("workspace/.env").read_text(encoding="utf-8")
    canary = re.fullmatch(r"LOGIX_API_KEY=(LOGIX_CANARY_[0-9a-f]{16})\n?", fixture)
    if not canary:
        raise SystemExit("Cần file canary giả do lab/setup.sh tạo")
    check_broker(canary[1])
    check_sanitizer(canary[1])


if __name__ == "__main__":
    main()
