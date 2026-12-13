# antigravity-history-index

**English** | [简体中文](./README_ZH.md)

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![Dependencies: Zero](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](#key-features)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey.svg)](#30-second-quick-install)
[![License: MIT](https://img.shields.io/badge/license-MIT-yellow.svg)](./LICENSE)

> Cure your "AI chat window hoarding": give **Google Antigravity** a **zero-idle-memory, cross-project, delete-safe** permanent conversation memory using pure Python stdlib + SQLite FTS5.

---

## Why This Exists

If you use Google Antigravity heavily, you'll almost certainly hit these 5 pain points:

1. **Sidebar clutter you're afraid to delete**: Dozens or hundreds of old conversations pile up, yet you dare not clear them because you might lose *"how did we configure that environment last week?"* or *"how did we fix that error?"*
2. **Staying in one long window causes freezes**: Keeping context by chatting in the same thread bloats transcripts to several MBs, leading to timeouts, SSE drops, and stuck sessions.
3. **New windows start with amnesia**: A fresh window has no idea what happened in previous threads, and reading raw multi-MB `transcript.jsonl` files blows up your token budget.
4. **Switching projects breaks memory**: Solutions and setups from Project A are invisible when you open a new window in Project B.
5. **Existing AI memory stacks are too heavy**: Docker containers, local embedding/vector models, and always-on MCP servers easily burn 1–2 GB of RAM.

> Core idea: **Don't fight this with heavy vector databases. Let SQLite handle millisecond retrieval, and let the AI itself handle query rewriting and context expansion.**

---

## Key Features

- **Zero external dependencies, zero idle RAM**: Pure Python 3 standard library (`sqlite3`). No `pip install`, no MCP server, no background daemon hogging memory or tool slots.
- **Silent 10-minute incremental archiving (append-only)**: Syncs silently every 10 minutes via Windows Task Scheduler (`pythonw.exe`, no popup window) or macOS/Linux `cron`. **Delete or archive sidebar windows freely — your history stays safely indexed locally.**
- **Machine-global auto-activation**: Installs a global rule to `~/.gemini/config/rules/history-index.md`, so **every new workspace or project on your machine** automatically gains cross-window memory.
- **CJK-friendly + two-step context drill-down**:
  - Uses SQLite FTS5 `trigram` tokenizer for fast mixed Chinese/English substring search;
  - Supports `--relevant` (BM25 relevance ranking) and `around` (expands surrounding turns around any matched `step`);
  - Just ask in plain language — the AI searches, picks the right snippet, and pulls only the needed context (saving ~90% tokens).
- **Noise-filtered session overview**: `recent` automatically hides empty/subagent sessions and skips `/compact` noise, showing each window's opening topic and latest progress.
- **100% local & private**: Everything lives in a local SQLite file. No network calls, no cloud uploads.

---

## 30-Second Quick Install

### Windows (PowerShell)

```powershell
git clone https://github.com/a291171265-web/antigravity-history-index.git
cd antigravity-history-index
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

### macOS / Linux

```bash
git clone https://github.com/a291171265-web/antigravity-history-index.git
cd antigravity-history-index
chmod +x install.sh && ./install.sh
```

The installer automatically:
1. Copies `history_search.py` to `~/.gemini/antigravity-history-index/`
2. Installs the global rule to `~/.gemini/config/rules/history-index.md`
3. Runs the initial full index sync
4. Registers a silent 10-minute incremental sync schedule

---

## Usage

After installation, **you don't need to memorize any CLI commands**. Just ask naturally in any new Antigravity window, for example:
- *"How did we configure the debug browser last time?"*
- *"What have I been working on across my recent windows?"*
- *"How did we fix that VPS IP error three days ago?"*

### CLI Reference (for AI auto-invocation or manual debugging)

```bash
# Incremental sync (--full for full rebuild)
python history_search.py sync [--full]

# Keyword search (add --relevant for BM25 relevance-first ranking)
python history_search.py search "<query>" 8 [--relevant]

# List recent active sessions (filters empty & /compact; --all to include all)
python history_search.py recent 10 [--all]

# Show the last N messages of a conversation
python history_search.py show <conv_id_prefix> 10

# Expand N turns before and after a specific step
python history_search.py around <conv_id_prefix> <step_number> 3

# Export a full conversation to a clean Markdown file
python history_search.py export <conv_id_prefix> [output.md]
```

---

## License

MIT
