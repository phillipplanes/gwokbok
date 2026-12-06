"""Local brain for workers.

The default engine is fully offline and deterministic: it interprets a small
task DSL. A real local model (e.g. Ollama) can be plugged in later by setting
GROKBOT_ENGINE=ollama without changing the orchestration layer.
"""

import os
import shlex
import subprocess

from . import store


class LocalEngine:
    """Deterministic offline task interpreter.

    Supported task forms (matched case-insensitively at the start):
      echo <text>                     -> returns <text>
      note <text>                     -> stores <text> as the result verbatim
      shell <command>                 -> runs a local command, returns stdout
      delegate <worker> | <task>      -> creates a task for another worker
      spawn <name> | <role>           -> asks the orchestrator for a new worker
      ping <worker> | <text>          -> sends a message to another worker
      help                            -> lists supported forms
    Anything else is treated as a free-form note and echoed back with context.
    """

    name = "local-deterministic"

    def execute(self, worker_name, task):
        text = (task.get("title") or task.get("description") or "").strip()
        low = text.lower()

        if low.startswith("echo "):
            return text[5:].strip()
        if low.startswith("note "):
            return text[5:].strip()
        if low.startswith("help"):
            return self.execute(worker_name, {"title": "help"})
        if low.startswith("shell "):
            return self._shell(text[6:].strip())
        if low.startswith("delegate "):
            return self._delegate(worker_name, text[9:].strip())
        if low.startswith("spawn "):
            return self._spawn(text[6:].strip())
        if low.startswith("ping "):
            return self._ping(worker_name, text[5:].strip())
        if low == "help":
            return (
                "Supported task forms:\n"
                "  echo <text>\n"
                "  note <text>\n"
                "  shell <command>\n"
                "  delegate <worker> | <task>\n"
                "  spawn <name> | <role>\n"
                "  ping <worker> | <text>\n"
            )
        return (
            f"[{worker_name}] processed task '{text}' "
            f"(offline engine — no LLM available, so no analysis was produced; "
            f"run Ollama or set GROKBOT_ENGINE=ollama for real results)"
        )

    def _shell(self, command):
        try:
            proc = subprocess.run(
                shlex.split(command),
                capture_output=True,
                text=True,
                timeout=30,
            )
            out = (proc.stdout + proc.stderr).strip()
            return out or f"(exit {proc.returncode}, no output)"
        except Exception as exc:  # noqa: BLE001 - surfaced to the task result
            return f"shell error: {exc}"

    def _delegate(self, from_worker, spec):
        if "|" not in spec:
            return "delegate error: expected 'delegate <worker> | <task>'"
        target, title = spec.split("|", 1)
        target = target.strip()
        title = title.strip()
        if not store.get_worker(target):
            return f"delegate error: no worker named '{target}'"
        task_id = store.create_task(title, target, description=f"delegated by {from_worker}")
        return f"delegated task #{task_id} to {target}: {title}"

    def _spawn(self, spec):
        if "|" not in spec:
            return "spawn error: expected 'spawn <name> | <role>'"
        name, role = spec.split("|", 1)
        name, role = name.strip(), role.strip() or "generalist"
        if store.get_worker(name):
            return f"spawn error: worker '{name}' already exists"
        store.create_worker(name, role)
        return f"spawned worker '{name}' with role '{role}'"

    def _ping(self, from_worker, spec):
        if "|" not in spec:
            return "ping error: expected 'ping <worker> | <text>'"
        target, body = spec.split("|", 1)
        target, body = target.strip(), body.strip()
        if not store.get_worker(target):
            return f"ping error: no worker named '{target}'"
        store.send_message(from_worker, target, body, kind="text")
        return f"sent message to {target}: {body}"


def get_engine(model=None):
    """Pick the worker brain.

    GROKBOT_ENGINE=local   -> always the deterministic offline engine
    GROKBOT_ENGINE=ollama  -> Ollama if reachable, else offline fallback
    GROKBOT_ENGINE=auto (default) -> Ollama if reachable, else offline
    `model` overrides GROKBOT_MODEL for this worker (per-bot model choice).
    """
    backend = os.environ.get("GROKBOT_ENGINE", "auto")
    if backend in ("ollama", "auto"):
        try:
            from .ollama_engine import OllamaEngine

            engine = OllamaEngine(model=model or os.environ.get("GROKBOT_MODEL", "llama3.2"))
            if engine.available():
                return engine
        except Exception:
            pass  # fall back to the offline engine
    return LocalEngine()
