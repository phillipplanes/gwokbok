"""Local web UI for the grok bot.

Serves a dashboard and a JSON API bound to 127.0.0.1 only — nothing is
exposed beyond the local machine. Run with: python3 -m grokbot serve
"""

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from . import store
from .orchestrator import Orchestrator

HOST = os.environ.get("GROKBOT_HOST", "127.0.0.1")
PORT = int(os.environ.get("GROKBOT_PORT", "8734"))

DASHBOARD_PATH = os.path.join(os.path.dirname(__file__), "dashboard.html")

orch = Orchestrator()


def _status_payload():
    workers = store.list_workers()
    for w in workers:
        w["pending_tasks"] = store.pending_count(w["name"])
        w["unread_messages"] = len(store.inbox(w["name"], unread_only=True))
    return {
        "workers": workers,
        "tasks": store.list_tasks(),
        "messages": store.all_messages(),
        "pending_tasks": store.pending_count(),
        "engine": _engine_name(),
    }


def _engine_name():
    from .engine import get_engine

    try:
        return get_engine().name
    except Exception:
        return "unknown"


class Handler(BaseHTTPRequestHandler):
    server_version = "grokbot/0.1"

    def log_message(self, *args):  # keep the console quiet
        pass

    def _json(self, payload, code=200):
        body = json.dumps(payload, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _error(self, message, code=400):
        self._json({"error": message}, code)

    def _body(self):
        length = int(self.headers.get("Content-Length", 0))
        if not length:
            return {}
        return json.loads(self.rfile.read(length).decode())

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/" or parsed.path == "/dashboard":
            try:
                with open(DASHBOARD_PATH, "rb") as fh:
                    body = fh.read()
            except OSError:
                return self._error("dashboard.html not found", 500)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if parsed.path == "/api/status":
            return self._json(_status_payload())
        if parsed.path == "/api/summary":
            return self._json(orch.summary())
        if parsed.path == "/api/models":
            from .ollama_engine import list_models

            return self._json({"models": list_models(), "default": os.environ.get("GROKBOT_MODEL", "llama3.2")})
        if parsed.path == "/api/inbox":
            worker = parse_qs(parsed.query).get("worker", [None])[0]
            if not worker:
                return self._error("missing 'worker' parameter")
            return self._json(store.inbox(worker))
        return self._error("not found", 404)

    def do_POST(self):
        parsed = urlparse(self.path)
        try:
            data = self._body()
        except json.JSONDecodeError:
            return self._error("invalid JSON body")
        try:
            if parsed.path == "/api/workers":
                return self._json(orch.create_worker(
                    data["name"], data.get("role", "generalist"), data.get("model")))
            if parsed.path == "/api/tasks":
                return self._json({"task_id": orch.assign(
                    data["worker"], data["title"], data.get("description", ""))})
            if parsed.path == "/api/messages":
                return self._json({"message_id": orch.message(
                    data["from"], data["to"], data["body"])})
            if parsed.path == "/api/run":
                return self._json(orch.run(data.get("worker")))
        except (KeyError, ValueError) as exc:
            return self._error(str(exc))
        return self._error("not found", 404)


def make_server(host=HOST, port=PORT):
    return ThreadingHTTPServer((host, port), Handler)


def main():
    server = make_server(HOST, PORT)
    print(f"grokbot dashboard: http://{HOST}:{PORT}  (local only)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
