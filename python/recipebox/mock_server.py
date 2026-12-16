# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Recipe Box · contributor: Korg (AI assistant)
"""A tiny local OpenAI-compatible server for tests and offline demos. It never calls a real AI.

python -m recipebox.mock_server --port 8765 --reply "text"   (answers every chat request with that text)
"""

from __future__ import annotations

import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


def completion(text: str) -> str:
    return json.dumps(
        {
            "id": "mock-1",
            "object": "chat.completion",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
        }
    )


class MockServer:
    """Answers every POST with (status, body) and records what it received."""

    def __init__(self, status: int = 200, body: str = "", port: int = 0) -> None:
        self.status, self.body = status, body
        self.seen: list[dict[str, Any]] = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                n = int(self.headers.get("Content-Length", "0"))
                data = self.rfile.read(n).decode("utf-8", errors="replace")
                outer.seen.append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}, "body": data})
                payload = outer.body.encode()
                self.send_response(outer.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *a: Any) -> None:
                pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", port), H)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.httpd.server_address[1]}/v1"

    def __enter__(self) -> MockServer:
        self.thread.start()
        return self

    def __exit__(self, *exc: Any) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--reply", default="Mock answer.")
    a = ap.parse_args()
    with MockServer(200, completion(a.reply), a.port) as m:
        print(f"mock OpenAI-compatible server at {m.base_url} (Ctrl+C to stop)", flush=True)
        try:
            m.thread.join()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
