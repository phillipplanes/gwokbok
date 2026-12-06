import os
import tempfile
import unittest

from grokbot import store
from grokbot.orchestrator import Orchestrator
from grokbot.worker import run_all_workers


class GrokBotTest(unittest.TestCase):
    def setUp(self):
        fd, self.db = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        os.environ["GROKBOT_DB"] = self.db
        self.orch = Orchestrator()

    def tearDown(self):
        os.unlink(self.db)
        os.environ.pop("GROKBOT_DB", None)

    def test_create_worker_and_assign_task(self):
        self.orch.create_worker("alpha", role="researcher")
        task_id = self.orch.assign("alpha", "echo hello world")
        self.assertEqual(store.list_tasks(worker="alpha")[0]["id"], task_id)

    def test_worker_executes_and_reports(self):
        self.orch.create_worker("alpha")
        self.orch.assign("alpha", "echo hello world")
        result = self.orch.run("alpha")
        self.assertEqual(result, {"worker": "alpha", "done": 1, "failed": 0})
        task = store.list_tasks(worker="alpha")[0]
        self.assertEqual(task["status"], "done")
        self.assertEqual(task["result"], "hello world")

    def test_workers_communicate(self):
        self.orch.create_worker("alpha")
        self.orch.create_worker("beta")
        self.orch.assign("alpha", "ping beta | hi from alpha")
        self.orch.run("alpha")
        inbox = store.inbox("beta")
        self.assertEqual(len(inbox), 1)
        self.assertEqual(inbox[0]["body"], "hi from alpha")
        self.assertEqual(inbox[0]["from_worker"], "alpha")

    def test_delegate_creates_task_for_other_worker(self):
        self.orch.create_worker("alpha")
        self.orch.create_worker("beta")
        self.orch.assign("alpha", "delegate beta | echo delegated work")
        run_all_workers()
        beta_tasks = store.list_tasks(worker="beta")
        self.assertEqual(len(beta_tasks), 1)
        self.assertEqual(beta_tasks[0]["status"], "done")
        self.assertEqual(beta_tasks[0]["result"], "delegated work")

    def test_spawn_creates_new_worker_from_task(self):
        self.orch.create_worker("alpha")
        self.orch.assign("alpha", "spawn gamma | analyst")
        self.orch.run("alpha")
        gamma = store.get_worker("gamma")
        self.assertIsNotNone(gamma)
        self.assertEqual(gamma["role"], "analyst")

    def test_status_overview(self):
        self.orch.create_worker("alpha")
        self.orch.assign("alpha", "note something")
        status = self.orch.status()
        self.assertEqual(status["pending_tasks"], 1)
        self.assertEqual(status["workers"][0]["pending_tasks"], 1)


if __name__ == "__main__":
    unittest.main()
