"""CheckFirst web server (Python standard library only).

Serves the single-page UI and a JSON API:
  GET /                    the CheckFirst page
  GET /api/check?address=<mint>   live verdict as JSON

All CoinGecko calls happen server-side in checkfirst.checker; the
browser never sees the API key.
"""

import json
import os
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .checker import check_token

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load_index():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "index.html")
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep the console quiet
        pass

    def _send(self, status, body, content_type):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/":
            self._send(200, _load_index(), "text/html; charset=utf-8")
            return
        if parsed.path == "/api/check":
            query = urllib.parse.parse_qs(parsed.query)
            address = (query.get("address") or [""])[0]
            result = check_token(address)
            status = 200 if "error" not in result else 400
            self._send(status, json.dumps(result), "application/json")
            return
        self._send(404, "Not found", "text/plain; charset=utf-8")


def serve(port=8000):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print("CheckFirst running at http://127.0.0.1:%d/" % port)
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    return 0
