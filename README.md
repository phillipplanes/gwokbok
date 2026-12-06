# grokbot — fully local multi-worker bot

A completely local "grok" bot: one orchestrator spawns **workers**, you assign
them **tasks**, and workers **communicate with each other** over a local
message bus. No network, no cloud APIs — all state lives in a SQLite file
(`~/.grokbot/grokbot.db`, override with `GROKBOT_DB`).

## Quick start

```bash
cd /workspace/grokbot
python3 -m grokbot serve          # dashboard UI at http://127.0.0.1:8734 (local only)
```

Or from the CLI:

```bash
python3 -m grokbot worker create researcher --role research
python3 -m grokbot worker create writer --role writing
python3 -m grokbot task assign researcher "echo gather facts about Mars"
python3 -m grokbot task assign researcher "ping writer | facts are ready"
python3 -m grokbot run            # runs all workers until queues are drained
python3 -m grokbot msg inbox writer
python3 -m grokbot status
```

## Concepts

- **Orchestrator** (`grokbot/orchestrator.py`) — the central "grok" bot. Creates
  workers, assigns tasks, relays messages, runs workers.
- **Worker** (`grokbot/worker.py`) — claims its pending tasks one at a time,
  executes them with the local engine, records the result.
- **Message bus** (`grokbot/store.py`) — SQLite-backed inbox every worker can
  read; this is how workers talk to each other.
- **Engine** (`grokbot/engine.py`, `grokbot/ollama_engine.py`) — the worker
  "brain". With Ollama running locally it uses your local model
  (`GROKBOT_MODEL`, default `llama3.2`, server at `GROKBOT_OLLAMA_URL`,
  default `http://127.0.0.1:11434`); otherwise it falls back to a
  deterministic offline engine. Force either with `GROKBOT_ENGINE=ollama|local|auto`.
  Ollama-powered workers can emit `PING`/`DELEGATE`/`SPAWN` directives to
  message, delegate, and create bots. Each bot can use its own installed
  model: `worker create --model mistral`, the model dropdown in the
  dashboard, or `python3 -m grokbot models` to list installed models.
- **Dashboard** (`grokbot/server.py`, `grokbot/dashboard.html`) — web UI bound
  to `127.0.0.1` only: create bots with name/role/initial assignment, assign
  tasks, message bots, run all bots, and watch live status, tasks, and the
  message bus. Port via `GROKBOT_PORT` or `--port`.

## Task language (understood by the default engine)

| Task | Effect |
|---|---|
| `echo <text>` | returns the text as the result |
| `note <text>` | stores the text as the result |
| `shell <command>` | runs a local command, returns its output |
| `ping <worker> \| <text>` | sends a message to another worker |
| `delegate <worker> \| <task>` | creates a new task for another worker |
| `spawn <name> \| <role>` | creates a brand-new worker |
| `help` | lists the supported forms |

## CLI reference

```
python3 -m grokbot worker create <name> [--role R] [--model M]
python3 -m grokbot models
python3 -m grokbot worker list
python3 -m grokbot task assign <worker> <title> [--description D]
python3 -m grokbot task list [--worker W]
python3 -m grokbot msg send <from> <to> <body>
python3 -m grokbot msg inbox <worker> [--all]
python3 -m grokbot run [worker]
python3 -m grokbot status
python3 -m grokbot bus
python3 -m grokbot serve [--port N]
```

## Executive summary

```bash
python3 -m grokbot summary      # or GET /api/summary; per-bot done/failed/pending,
```                                # findings (recent task results) and message traffic

## Dashboard API (loopback only)

```
GET  /api/status           workers + tasks + messages + active engine
GET  /api/models           models installed on the local Ollama server
GET  /api/summary          executive summary: per-bot activity, findings, messages
POST /api/workers          {name, role, model?}
POST /api/tasks            {worker, title, description?}
POST /api/messages         {from, to, body}
POST /api/run              {worker?}   run one bot or all bots
GET  /api/inbox?worker=W
```

## Tests

```bash
cd /workspace/grokbot && python3 -m unittest discover -s tests -v
```
