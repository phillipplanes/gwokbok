"""Ollama-backed engine: runs worker tasks through a local Ollama model.

Talks only to a loopback Ollama server (default http://127.0.0.1:11434).
If the server is unreachable or the model is missing, callers should fall
back to the deterministic LocalEngine.
"""

import json
import os
import urllib.request

from . import store

OLLAMA_URL = os.environ.get("GROKBOT_OLLAMA_URL", "http://127.0.0.1:11434")
MODEL = os.environ.get("GROKBOT_MODEL", "llama3.2")

SYSTEM_PROMPT = (
    "You are {worker}, a worker bot with role '{role}' in a local multi-agent "
    "system. You receive one task at a time. Respond with a concise result. "
    "You may use these directives, one per line, at the end of your reply:\n"
    "  PING <worker> | <message>      -> send a message to another worker\n"
    "  DELEGATE <worker> | <task>     -> create a task for another worker\n"
    "  SPAWN <name> | <role>          -> create a new worker bot\n"
)


class OllamaUnavailable(Exception):
    pass


def list_models(url=OLLAMA_URL):
    """Return the names of models installed on the local Ollama server."""
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/api/tags", timeout=2) as resp:
            data = json.loads(resp.read().decode())
        return sorted(m["name"] for m in data.get("models", []))
    except Exception:
        return []


class OllamaEngine:
    def __init__(self, url=OLLAMA_URL, model=MODEL):
        self.url = url.rstrip("/")
        self.model = model
        self.name = f"ollama:{model}"

    def _post(self, path, payload):
        req = urllib.request.Request(
            self.url + path,
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode())

    def available(self):
        installed = {m.split(":")[0] for m in list_models(self.url)}
        return bool(installed) and self.model.split(":")[0] in installed

    def execute(self, worker_name, task):
        worker = store.get_worker(worker_name) or {}
        prompt = (
            f"Task: {task.get('title') or ''}\n"
            f"Details: {task.get('description') or ''}\n"
            "Produce the result now."
        )
        try:
            data = self._post(
                "/api/generate",
                {
                    "model": self.model,
                    "prompt": prompt,
                    "system": SYSTEM_PROMPT.format(
                        worker=worker_name, role=worker.get("role", "generalist")
                    ),
                    "stream": False,
                },
            )
        except Exception as exc:  # noqa: BLE001
            raise OllamaUnavailable(f"ollama request failed: {exc}") from exc
        reply = data.get("response", "").strip()
        return self._apply_directives(worker_name, reply)

    def _apply_directives(self, worker_name, reply):
        lines = reply.splitlines()
        directives, output = [], []
        for line in lines:
            stripped = line.strip()
            upper = stripped.upper()
            if upper.startswith(("PING ", "DELEGATE ", "SPAWN ")):
                directives.append(stripped)
            else:
                output.append(line)
        for d in directives:
            kind, _, rest = d.partition(" ")
            if "|" not in rest:
                continue
            target, payload = rest.split("|", 1)
            target, payload = target.strip(), payload.strip()
            if kind == "PING" and store.get_worker(target):
                store.send_message(worker_name, target, payload, kind="text")
            elif kind == "DELEGATE" and store.get_worker(target):
                store.create_task(payload, target, description=f"delegated by {worker_name}")
            elif kind == "SPAWN" and not store.get_worker(target):
                store.create_worker(target, payload or "generalist")
        return "\n".join(output).strip() or reply
