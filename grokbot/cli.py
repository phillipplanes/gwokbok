"""Command line interface for the local grok bot."""

import argparse
import json
import sys

from .orchestrator import Orchestrator
from . import store


def _print(data):
    if isinstance(data, (dict, list)):
        print(json.dumps(data, indent=2, default=str))
    else:
        print(data)


def build_parser():
    orch = Orchestrator()
    p = argparse.ArgumentParser(
        prog="grok",
        description="Fully local grok bot: spawn workers, assign tasks, "
        "and let workers communicate with each other.",
    )
    sub = p.add_subparsers(dest="command", required=True)

    w = sub.add_parser("worker", help="manage workers")
    wsub = w.add_subparsers(dest="action", required=True)
    wc = wsub.add_parser("create", help="create a new worker")
    wc.add_argument("name")
    wc.add_argument("--role", default="generalist")
    wc.add_argument("--model", default=None, help="ollama model for this worker")
    wsub.add_parser("list", help="list workers")

    sub.add_parser("models", help="list models installed on the local Ollama server")

    t = sub.add_parser("task", help="manage tasks")
    tsub = t.add_subparsers(dest="action", required=True)
    ta = tsub.add_parser("assign", help="assign a task to a worker")
    ta.add_argument("worker")
    ta.add_argument("title")
    ta.add_argument("--description", default="")
    tl = tsub.add_parser("list", help="list tasks")
    tl.add_argument("--worker")

    m = sub.add_parser("msg", help="inter-worker messages")
    msub = m.add_subparsers(dest="action", required=True)
    ms = msub.add_parser("send", help="send a message from one worker to another")
    ms.add_argument("from_worker")
    ms.add_argument("to_worker")
    ms.add_argument("body")
    mi = msub.add_parser("inbox", help="show a worker's inbox")
    mi.add_argument("worker")
    mi.add_argument("--all", action="store_true", help="include read messages")

    r = sub.add_parser("run", help="run workers to drain their task queues")
    r.add_argument("worker", nargs="?", help="run one worker, or all if omitted")

    sub.add_parser("status", help="show workers, tasks, and message counts")
    sub.add_parser("summary", help="executive summary: what each bot did, found, and said")
    sub.add_parser("bus", help="show the full message bus")

    s = sub.add_parser("serve", help="start the local dashboard UI (127.0.0.1 only)")
    s.add_argument("--port", type=int, default=None, help="override GROKBOT_PORT")
    return p, orch


def main(argv=None):
    parser, orch = build_parser()
    args = parser.parse_args(argv)

    if args.command == "worker" and args.action == "create":
        _print(orch.create_worker(args.name, args.role, args.model))
    elif args.command == "models":
        import os

        from .ollama_engine import list_models

        _print({"models": list_models(), "default": os.environ.get("GROKBOT_MODEL", "llama3.2")})
    elif args.command == "worker" and args.action == "list":
        _print(store.list_workers())
    elif args.command == "task" and args.action == "assign":
        _print({"task_id": orch.assign(args.worker, args.title, args.description)})
    elif args.command == "task" and args.action == "list":
        _print(store.list_tasks(worker=args.worker))
    elif args.command == "msg" and args.action == "send":
        _print({"message_id": orch.message(args.from_worker, args.to_worker, args.body)})
    elif args.command == "msg" and args.action == "inbox":
        msgs = store.inbox(args.worker, unread_only=not args.all)
        for m in msgs:
            store.mark_read(m["id"])
        _print(msgs)
    elif args.command == "run":
        _print(orch.run(args.worker))
    elif args.command == "status":
        _print(orch.status())
    elif args.command == "summary":
        _print(orch.summary())
    elif args.command == "bus":
        _print(store.all_messages())
    elif args.command == "serve":
        from . import server

        if args.port is not None:
            server.PORT = args.port
        server.main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
