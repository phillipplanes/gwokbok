import json
import os
import tempfile
import threading
import unittest
import urllib.request

from grokbot import server, store


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fd, cls.db = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        os.environ["GROKBOT_DB"] = cls.db
        cls.httpd = server.make_server("127.0.0.1", 0)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        os.unlink(cls.db)
        os.environ.pop("GROKBOT_DB", None)

    def _url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def _post(self, path, payload):
        req = urllib.request.Request(
            self._url(path),
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode())

    def _get(self, path):
        with urllib.request.urlopen(self._url(path), timeout=5) as resp:
            return resp.status, resp.read()

    def test_dashboard_served(self):
        status, body = self._get("/")
        self.assertEqual(status, 200)
        self.assertIn(b"grokbot dashboard", body)

    def test_worker_task_run_flow(self):
        status, worker = self._post("/api/workers", {"name": "webbot", "role": "tester"})
        self.assertEqual(status, 200)
        self.assertEqual(worker["role"], "tester")
        status, task = self._post("/api/tasks", {"worker": "webbot", "title": "echo via api"})
        self.assertEqual(status, 200)
        status, _ = self._post("/api/run", {})
        self.assertEqual(status, 200)
        result = store.list_tasks(worker="webbot")[0]
        self.assertEqual(result["status"], "done")
        self.assertEqual(result["result"], "via api")

    def test_status_endpoint(self):
        status, body = self._get("/api/status")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertIn("workers", data)
        self.assertIn("tasks", data)
        self.assertIn("engine", data)

    def test_models_endpoint(self):
        status, body = self._get("/api/models")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertIn("models", data)
        self.assertIn("default", data)

    def test_worker_with_model(self):
        status, worker = self._post("/api/workers", {"name": "modelbot", "role": "tester", "model": "mistral"})
        self.assertEqual(status, 200)
        self.assertEqual(worker["model"], "mistral")

    def test_summary_endpoint(self):
        self._post("/api/workers", {"name": "sumbot", "role": "tester"})
        self._post("/api/tasks", {"worker": "sumbot", "title": "note a finding"})
        self._post("/api/run", {})
        status, body = self._get("/api/summary")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertIn("bots", data)
        self.assertIn("engine", data)
        bot = next(b for b in data["bots"] if b["name"] == "sumbot")
        self.assertEqual(bot["tasks_done"], 1)
        self.assertEqual(bot["recent_findings"][0]["result"], "a finding")

    def test_invalid_worker_returns_400(self):
        try:
            self._post("/api/tasks", {"worker": "ghost", "title": "x"})
            self.fail("expected HTTPError")
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, 400)


class OllamaFallbackTest(unittest.TestCase):
    def test_get_engine_falls_back_when_ollama_down(self):
        os.environ["GROKBOT_ENGINE"] = "ollama"
        os.environ["GROKBOT_OLLAMA_URL"] = "http://127.0.0.1:1"  # nothing listening
        try:
            from grokbot.engine import get_engine, LocalEngine

            engine = get_engine()
            self.assertIsInstance(engine, LocalEngine)
        finally:
            os.environ.pop("GROKBOT_ENGINE", None)
            os.environ.pop("GROKBOT_OLLAMA_URL", None)


if __name__ == "__main__":
    unittest.main()
