# Cross-Window Conversation History Index (Antigravity)

A local SQLite FTS5 full-text index (`{{DB_PATH}}`) is maintained over Antigravity's historical conversation transcripts (`~/.gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl`), with zero idle memory or token overhead.

- When the user asks about previous conversations ("what were we doing last time?", "how did we configure X before?", "find that error from yesterday") or needs cross-window context, run the following commands on demand (each query automatically performs a millisecond-level incremental sync first):
  - **Search by keyword**: `python "{{SCRIPT_PATH}}" search "<keyword>" 8` (add `--relevant` to rank by BM25 relevance instead of recency)
  - **List recent active sessions**: `python "{{SCRIPT_PATH}}" recent 10` (filters out empty/subagent sessions and skips `/compact` noise)
  - **Show tail of a session**: `python "{{SCRIPT_PATH}}" show <conv_id_prefix> 10`
  - **Expand context around a matched step**: `python "{{SCRIPT_PATH}}" around <conv_id_prefix> <step_index> 3`
- To manually trigger sync or full rebuild:
  - `python "{{SCRIPT_PATH}}" sync`
  - `python "{{SCRIPT_PATH}}" sync --full`
- Never read multi-megabyte raw `transcript.jsonl` files in full; always use this index to locate relevant snippets first.
