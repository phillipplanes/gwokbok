# grokbot — fully local multi-worker bot

A completely local "grok" bot: one orchestrator spawns **workers**, you assign
them **tasks**, and workers **communicate with each other** over a local
message bus. No network, no cloud APIs — all state lives in a SQLite file
(`~/.grokbot/grokbot.db`, override with `GROKBOT_DB`).

## Quick start

```bash
cd /workspace/grokbot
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
- **Engine** (`grokbot/engine.py`) — the worker "brain". Ships with a
  deterministic offline engine; set `GROKBOT_ENGINE=ollama` to plug in a local
  Ollama model instead (falls back to the offline engine if unreachable).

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
python3 -m grokbot worker create <name> [--role R]
python3 -m grokbot worker list
python3 -m grokbot task assign <worker> <title> [--description D]
python3 -m grokbot task list [--worker W]
python3 -m grokbot msg send <from> <to> <body>
python3 -m grokbot msg inbox <worker> [--all]
python3 -m grokbot run [worker]
python3 -m grokbot status
python3 -m grokbot bus
```

## Tests

```bash
cd /workspace/grokbot && python3 -m unittest discover -s tests -v
```
