import json
import os
import re
import sqlite3
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "history.db"
BRAIN_DIR = Path.home() / ".gemini" / "antigravity" / "brain"

USER_REQ_RE = re.compile(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", re.S)


def extract_text(entry: dict):
    t = entry.get("type")
    raw = entry.get("content")
    if not isinstance(raw, str) or not raw.strip():
        return None, None

    if t == "USER_INPUT" and entry.get("source") == "USER_EXPLICIT":
        m = USER_REQ_RE.search(raw)
        text = m.group(1).strip() if m else raw.strip()
        if not text:
            return None, None
        return "USER", text[:8000]

    if t == "PLANNER_RESPONSE":
        return "AI", raw.strip()[:8000]

    if t == "CHECKPOINT":
        return "CHECKPOINT", raw.strip()[:8000]

    return None, None


def init_db(conn: sqlite3.Connection, full: bool = False):
    if full:
        conn.execute("DROP TABLE IF EXISTS messages_fts")
        conn.execute("DROP TABLE IF EXISTS messages")
        conn.execute("DROP TABLE IF EXISTS indexed_files")

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS indexed_files (
            conv_id TEXT PRIMARY KEY,
            path TEXT NOT NULL,
            mtime REAL NOT NULL,
            size INTEGER NOT NULL,
            last_offset INTEGER NOT NULL,
            msg_count INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conv_id TEXT NOT NULL,
            step_index INTEGER,
            role TEXT NOT NULL,
            created_at TEXT,
            content TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conv_id, step_index)"
    )
    conn.execute(
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
            content,
            content='messages',
            content_rowid='id',
            tokenize='trigram'
        )
        """
    )
    conn.execute(
        """
        CREATE TRIGGER IF NOT EXISTS messages_ai AFTER INSERT ON messages BEGIN
            INSERT INTO messages_fts(rowid, content) VALUES (new.id, new.content);
        END
        """
    )
    conn.execute(
        """
        CREATE TRIGGER IF NOT EXISTS messages_ad AFTER DELETE ON messages BEGIN
            INSERT INTO messages_fts(messages_fts, rowid, content) VALUES ('delete', old.id, old.content);
        END
        """
    )


def sync_db(conn: sqlite3.Connection, full: bool = False, quiet: bool = False):
    init_db(conn, full=full)
    if not BRAIN_DIR.exists():
        if not quiet:
            print(f"目录不存在: {BRAIN_DIR}")
        return 0, 0

    existing = {
        row[0]: (row[1], row[2], row[3], row[4], row[5])
        for row in conn.execute(
            "SELECT conv_id, path, mtime, size, last_offset, msg_count FROM indexed_files"
        ).fetchall()
    }

    updated_convs = 0
    added_msgs = 0

    for conv_dir in BRAIN_DIR.iterdir():
        if not conv_dir.is_dir():
            continue
        transcript = conv_dir / ".system_generated" / "logs" / "transcript.jsonl"
        if not transcript.exists():
            continue

        conv_id = conv_dir.name
        try:
            st = transcript.stat()
        except OSError:
            continue

        mtime, size = st.st_mtime, st.st_size
        prev = existing.get(conv_id)

        if prev and not full and prev[1] == mtime and prev[2] == size:
            continue

        start_offset = 0
        prev_count = 0
        if prev and not full and size >= prev[3]:
            start_offset = prev[3]
            prev_count = prev[4]
        else:
            conn.execute("DELETE FROM messages WHERE conv_id = ?", (conv_id,))

        new_msgs = 0
        end_offset = start_offset
        try:
            with open(transcript, "rb") as f:
                f.seek(start_offset)
                while True:
                    line_bytes = f.readline()
                    if not line_bytes:
                        break
                    if not line_bytes.endswith(b"\n"):
                        # Partial line currently being written; stop before it
                        break
                    end_offset = f.tell()
                    try:
                        entry = json.loads(line_bytes.decode("utf-8", errors="ignore"))
                    except json.JSONDecodeError:
                        continue
                    role, text = extract_text(entry)
                    if not role:
                        continue
                    conn.execute(
                        "INSERT INTO messages (conv_id, step_index, role, created_at, content) VALUES (?, ?, ?, ?, ?)",
                        (
                            conv_id,
                            entry.get("step_index"),
                            role,
                            entry.get("created_at") or "",
                            text,
                        ),
                    )
                    new_msgs += 1
        except OSError:
            continue

        conn.execute(
            """
            INSERT INTO indexed_files (conv_id, path, mtime, size, last_offset, msg_count)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(conv_id) DO UPDATE SET
                path=excluded.path,
                mtime=excluded.mtime,
                size=excluded.size,
                last_offset=excluded.last_offset,
                msg_count=excluded.msg_count
            """,
            (conv_id, str(transcript), mtime, size, end_offset, prev_count + new_msgs),
        )
        updated_convs += 1
        added_msgs += new_msgs

    conn.commit()
    if not quiet:
        total_convs = conn.execute("SELECT COUNT(*) FROM indexed_files").fetchone()[0]
        total_msgs = conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
        print(
            f"同步完成：本次更新 {updated_convs} 个会话（新增 {added_msgs} 条消息）；"
            f"库内共 {total_convs} 个会话 / {total_msgs} 条消息 -> {DB_PATH}"
        )
    return updated_convs, added_msgs


def make_snippet(text: str, tokens: list[str], width: int = 180) -> str:
    flat = re.sub(r"\s+", " ", text).strip()
    if len(flat) <= width:
        return flat
    lower = flat.lower()
    pos = -1
    for tok in tokens:
        idx = lower.find(tok.lower())
        if idx != -1:
            pos = idx
            break
    if pos == -1:
        return flat[:width] + "..."
    start = max(0, pos - 40)
    end = min(len(flat), start + width)
    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(flat) else ""
    return f"{prefix}{flat[start:end]}{suffix}"


def run_search_query(
    conn: sqlite3.Connection,
    tokens: list[str],
    limit: int,
    use_or: bool = False,
    relevant: bool = False,
):
    can_fts = all(len(t) >= 3 for t in tokens)
    if can_fts:
        joiner = " OR " if use_or else " AND "
        fts_q = joiner.join(f'"{t.replace(chr(34), "")}"' for t in tokens)
        order_by = "bm25(messages_fts), m.created_at DESC" if relevant else "m.created_at DESC, bm25(messages_fts)"
        sql = f"""
            SELECT m.conv_id, m.step_index, m.role, m.created_at, m.content
            FROM messages_fts f
            JOIN messages m ON m.id = f.rowid
            WHERE messages_fts MATCH ?
            ORDER BY {order_by}
            LIMIT ?
        """
        return conn.execute(sql, (fts_q, limit)).fetchall()
    else:
        joiner = " OR " if use_or else " AND "
        conds = joiner.join("content LIKE ?" for _ in tokens)
        params = [f"%{t}%" for t in tokens] + [limit]
        sql = f"""
            SELECT conv_id, step_index, role, created_at, content
            FROM messages
            WHERE {conds}
            ORDER BY created_at DESC
            LIMIT ?
        """
        return conn.execute(sql, params).fetchall()


def cmd_search(query: str, limit: int = 8, auto_sync: bool = True, relevant: bool = False):
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    if auto_sync:
        sync_db(conn, full=False, quiet=True)

    tokens = [t.strip() for t in re.split(r"\s+", query.strip()) if t.strip()]
    if not tokens:
        print("请提供搜索关键词。")
        conn.close()
        return

    rows = run_search_query(conn, tokens, limit, use_or=False, relevant=relevant)
    if not rows and len(tokens) > 1:
        rows = run_search_query(conn, tokens, limit, use_or=True, relevant=relevant)

    conn.close()
    if not rows:
        print(f"未搜到与 '{query}' 匹配的历史对话。")
        return

    mode_label = "按相关性优先" if relevant else "按时间倒序"
    print(f"=== 匹配到 {len(rows)} 条历史对话（{mode_label}）===\n")
    for idx, (conv_id, step_idx, role, created_at, content) in enumerate(rows, 1):
        ts = (created_at or "")[:19].replace("T", " ")
        snip = make_snippet(content, tokens)
        print(f"{idx}. [{ts}] [{role}] 会话 {conv_id[:8]} (step {step_idx})")
        print(f"   {snip}\n")


def _is_meaningful_user_msg(text: str) -> bool:
    s = re.sub(r"\s+", " ", text).strip()
    if not s:
        return False
    if re.fullmatch(r"/compact(\s+compact)?", s, re.I):
        return False
    return True


def _pick_preview(conn: sqlite3.Connection, conv_id: str) -> str:
    user_msgs = [
        row[0]
        for row in conn.execute(
            "SELECT content FROM messages WHERE conv_id = ? AND role = 'USER' ORDER BY id ASC",
            (conv_id,),
        ).fetchall()
    ]
    if not user_msgs:
        return "(无用户消息)"
    meaningful = [re.sub(r"\s+", " ", m).strip() for m in user_msgs if _is_meaningful_user_msg(m)]
    if not meaningful:
        return re.sub(r"\s+", " ", user_msgs[-1]).strip()[:120]
    first_m, last_m = meaningful[0], meaningful[-1]
    if first_m == last_m:
        return first_m[:120]
    return f"首: {first_m[:55]} | 末: {last_m[:55]}"


def cmd_recent(limit: int = 10, auto_sync: bool = True, include_all: bool = False):
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    if auto_sync:
        sync_db(conn, full=False, quiet=True)

    where_clause = (
        ""
        if include_all
        else "WHERE EXISTS (SELECT 1 FROM messages u WHERE u.conv_id = f.conv_id AND u.role = 'USER')"
    )
    rows = conn.execute(
        f"""
        SELECT f.conv_id, f.msg_count, MAX(m.created_at) AS last_ts
        FROM indexed_files f
        LEFT JOIN messages m ON m.conv_id = f.conv_id
        {where_clause}
        GROUP BY f.conv_id
        ORDER BY last_ts DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()

    print(f"=== 最近活跃的 {len(rows)} 个历史会话 ===\n")
    for idx, (conv_id, msg_count, last_ts) in enumerate(rows, 1):
        preview = _pick_preview(conn, conv_id)
        ts = (last_ts or "")[:19].replace("T", " ")
        print(f"{idx}. [{ts}] {conv_id[:8]} ({msg_count}条) | {preview}")
    conn.close()


def cmd_show(conv_prefix: str, tail: int = 8, auto_sync: bool = True):
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    if auto_sync:
        sync_db(conn, full=False, quiet=True)

    matches = conn.execute(
        "SELECT conv_id FROM indexed_files WHERE conv_id LIKE ?",
        (f"{conv_prefix}%",),
    ).fetchall()
    if not matches:
        print(f"未找到前缀为 '{conv_prefix}' 的会话。")
        conn.close()
        return
    conv_id = matches[0][0]
    rows = conn.execute(
        """
        SELECT step_index, role, created_at, content
        FROM messages
        WHERE conv_id = ?
        ORDER BY id DESC
        LIMIT ?
        """,
        (conv_id, tail),
    ).fetchall()
    conn.close()

    rows.reverse()
    print(f"=== 会话 {conv_id} 最近 {len(rows)} 条消息 ===\n")
    for step_idx, role, created_at, content in rows:
        ts = (created_at or "")[:19].replace("T", " ")
        body = content.strip()
        if len(body) > 500:
            body = body[:500] + "\n...(已截断)"
        print(f"[{ts}] [{role}] (step {step_idx})\n{body}\n" + "-" * 40)


def cmd_around(conv_prefix: str, target_step: int, radius: int = 3, auto_sync: bool = True):
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    if auto_sync:
        sync_db(conn, full=False, quiet=True)

    matches = conn.execute(
        "SELECT conv_id FROM indexed_files WHERE conv_id LIKE ?",
        (f"{conv_prefix}%",),
    ).fetchall()
    if not matches:
        print(f"未找到前缀为 '{conv_prefix}' 的会话。")
        conn.close()
        return
    conv_id = matches[0][0]
    all_rows = conn.execute(
        "SELECT id, step_index, role, created_at, content FROM messages WHERE conv_id = ? ORDER BY id ASC",
        (conv_id,),
    ).fetchall()
    conn.close()

    center_idx = next((i for i, r in enumerate(all_rows) if r[1] == target_step), None)
    if center_idx is None:
        print(f"会话 {conv_id[:8]} 中未找到 step {target_step}。")
        return

    start = max(0, center_idx - radius)
    end = min(len(all_rows), center_idx + radius + 1)
    sliced = all_rows[start:end]
    print(f"=== 会话 {conv_id} step {target_step} 前后上下文（共 {len(sliced)} 条）===\n")
    for _, step_idx, role, created_at, content in sliced:
        ts = (created_at or "")[:19].replace("T", " ")
        marker = " <<< TARGET" if step_idx == target_step else ""
        body = content.strip()
        if len(body) > 1200:
            body = body[:1200] + "\n...(已截断)"
        print(f"[{ts}] [{role}] (step {step_idx}){marker}\n{body}\n" + "-" * 40)


def cmd_export(conv_prefix: str, out_path: str | None = None, auto_sync: bool = True):
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    if auto_sync:
        sync_db(conn, full=False, quiet=True)
    matches = conn.execute(
        "SELECT conv_id FROM indexed_files WHERE conv_id LIKE ?",
        (f"{conv_prefix}%",),
    ).fetchall()
    if not matches:
        print(f"未找到前缀为 '{conv_prefix}' 的会话。")
        conn.close()
        return
    conv_id = matches[0][0]
    rows = conn.execute(
        "SELECT step_index, role, created_at, content FROM messages WHERE conv_id = ? ORDER BY id ASC",
        (conv_id,),
    ).fetchall()
    conn.close()

    target = Path(out_path) if out_path else Path(f"conversation-{conv_id[:8]}.md")
    lines = [f"# Conversation {conv_id}\n", f"> Exported messages: {len(rows)}\n"]
    for step_idx, role, created_at, content in rows:
        ts = (created_at or "")[:19].replace("T", " ")
        lines.append(f"\n## [{role}] {ts} (step {step_idx})\n\n{content.strip()}\n")
    target.write_text("\n".join(lines), encoding="utf-8")
    print(f"已导出 {len(rows)} 条消息 -> {target.resolve()}")


def main():
    if sys.stdout is not None and sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    args = [a for a in sys.argv[1:] if a != "--no-sync"]
    auto_sync = "--no-sync" not in sys.argv[1:]

    if not args:
        print(
            "用法:\n"
            "  python history_search.py sync [--full]\n"
            "  python history_search.py search <关键词> [条数] [--relevant]\n"
            "  python history_search.py recent [条数] [--all]\n"
            "  python history_search.py show <会话ID前缀> [最后N条]\n"
            "  python history_search.py around <会话ID前缀> <step> [前后条数]\n"
            "  python history_search.py export <会话ID前缀> [输出路径.md]"
        )
        sys.exit(1)

    cmd = args[0]
    if cmd in ("sync", "index"):
        full = "--full" in args[1:]
        BASE_DIR.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(DB_PATH)
        sync_db(conn, full=full, quiet=(sys.stdout is None))
        conn.close()
    elif cmd == "search" and len(args) >= 2:
        relevant = "--relevant" in args[1:]
        pos_args = [a for a in args[1:] if not a.startswith("--")]
        limit = int(pos_args[1]) if len(pos_args) >= 2 and pos_args[1].isdigit() else 8
        cmd_search(pos_args[0], limit=limit, auto_sync=auto_sync, relevant=relevant)
    elif cmd == "recent":
        include_all = "--all" in args[1:]
        pos_args = [a for a in args[1:] if not a.startswith("--")]
        limit = int(pos_args[0]) if pos_args and pos_args[0].isdigit() else 10
        cmd_recent(limit=limit, auto_sync=auto_sync, include_all=include_all)
    elif cmd == "show" and len(args) >= 2:
        tail = int(args[2]) if len(args) >= 3 and args[2].isdigit() else 8
        cmd_show(args[1], tail=tail, auto_sync=auto_sync)
    elif cmd == "around" and len(args) >= 3 and args[2].isdigit():
        radius = int(args[3]) if len(args) >= 4 and args[3].isdigit() else 3
        cmd_around(args[1], int(args[2]), radius=radius, auto_sync=auto_sync)
    elif cmd == "export" and len(args) >= 2:
        out_path = args[2] if len(args) >= 3 else None
        cmd_export(args[1], out_path=out_path, auto_sync=auto_sync)
    else:
        print("参数错误。")
        sys.exit(1)


if __name__ == "__main__":
    main()
