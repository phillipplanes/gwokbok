"""The 'grok' orchestrator: the central bot that creates workers, assigns
tasks, and oversees execution. Fully local — all state lives in SQLite."""

from . import store
from .worker import run_all_workers, run_worker


class Orchestrator:
    def create_worker(self, name, role="generalist", model=None):
        if store.get_worker(name):
            raise ValueError(f"worker '{name}' already exists")
        return store.create_worker(name, role, model)

    def assign(self, worker_name, title, description=""):
        if not store.get_worker(worker_name):
            raise ValueError(f"no worker named '{worker_name}'")
        return store.create_task(title, worker_name, description)

    def message(self, from_worker, to_worker, body, kind="text"):
        for w in (from_worker, to_worker):
            if not store.get_worker(w):
                raise ValueError(f"no worker named '{w}'")
        return store.send_message(from_worker, to_worker, body, kind)

    def run(self, worker_name=None):
        if worker_name:
            return run_worker(worker_name)
        return run_all_workers()

    def status(self):
        workers = store.list_workers()
        for w in workers:
            w["pending_tasks"] = store.pending_count(w["name"])
            w["unread_messages"] = len(store.inbox(w["name"], unread_only=True))
        return {
            "workers": workers,
            "tasks": store.list_tasks(),
            "pending_tasks": store.pending_count(),
        }

    def summary(self, recent=5):
        """Executive summary: what each bot has done, found, and said."""
        bots = []
        for w in store.list_workers():
            tasks = store.list_tasks(worker=w["name"])
            done = [t for t in tasks if t["status"] == "done"]
            failed = [t for t in tasks if t["status"] == "failed"]
            sent = [m for m in store.all_messages() if m["from_worker"] == w["name"]]
            received = store.inbox(w["name"])
            bots.append({
                "name": w["name"],
                "role": w["role"],
                "model": w.get("model"),
                "status": w["status"],
                "tasks_done": len(done),
                "tasks_failed": len(failed),
                "tasks_pending": store.pending_count(w["name"]),
                "messages_sent": len(sent),
                "messages_received": len(received),
                "recent_findings": [
                    {"task": t["title"], "result": t["result"]} for t in done[-recent:]
                ],
            })
        return {
            "engine": self._engine_name(),
            "pending_tasks": store.pending_count(),
            "bots": bots,
            "recent_messages": store.all_messages()[-10:],
        }

    def _engine_name(self):
        from .engine import get_engine

        try:
            return get_engine().name
        except Exception:
            return "unknown"
