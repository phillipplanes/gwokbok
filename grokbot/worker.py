"""Worker loop: claim pending tasks, execute them with the local engine,
and report results. Workers communicate through the shared message bus."""

from . import store
from .engine import get_engine


def run_worker(name, max_tasks=None):
    worker = store.get_worker(name)
    if not worker:
        return {"error": f"no worker named '{name}'"}
    engine = get_engine(model=worker.get("model"))
    store.set_worker_status(name, "working")
    done, failed = 0, 0
    try:
        while True:
            if max_tasks is not None and (done + failed) >= max_tasks:
                break
            task = store.claim_next_task(name)
            if task is None:
                break
            try:
                result = engine.execute(name, dict(task))
                store.finish_task(task["id"], "done", result)
                done += 1
            except Exception as exc:  # noqa: BLE001 - recorded on the task
                store.finish_task(task["id"], "failed", f"{type(exc).__name__}: {exc}")
                failed += 1
    finally:
        store.set_worker_status(name, "idle")
    return {"worker": name, "done": done, "failed": failed}


def run_all_workers(max_rounds=100):
    """Run every worker repeatedly until no pending tasks remain.

    Delegated/spawned tasks created mid-run are picked up in later rounds,
    so chains like delegate -> spawn complete in a single invocation.
    """
    results = []
    for _ in range(max_rounds):
        if store.pending_count() == 0:
            break
        for worker in store.list_workers():
            result = run_worker(worker["name"])
            if result["done"] or result["failed"]:
                results.append(result)
    return results
