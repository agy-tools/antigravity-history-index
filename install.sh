#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="$HOME/.gemini/antigravity-history-index"
RULES_DIR="$HOME/.gemini/config/rules"
SCRIPT_DST="$INSTALL_DIR/history_search.py"
DB_PATH="$INSTALL_DIR/history.db"
RULE_DST="$RULES_DIR/history-index.md"

echo "[1/4] Installing script to $INSTALL_DIR ..."
mkdir -p "$INSTALL_DIR" "$RULES_DIR"
cp "$SCRIPT_DIR/history_search.py" "$SCRIPT_DST"

echo "[2/4] Installing global Antigravity rule to $RULE_DST ..."
sed -e "s|{{SCRIPT_PATH}}|$SCRIPT_DST|g" -e "s|{{DB_PATH}}|$DB_PATH|g" \
    "$SCRIPT_DIR/rules/history-index.md" > "$RULE_DST"

echo "[3/4] Running initial full index sync ..."
python3 "$SCRIPT_DST" sync --full

echo "[4/4] Setting up 10-minute cron job (optional) ..."
CRON_LINE="*/10 * * * * python3 \"$SCRIPT_DST\" sync >/dev/null 2>&1"
if command -v crontab >/dev/null 2>&1; then
    (crontab -l 2>/dev/null | grep -v "antigravity-history-index/history_search.py" || true; echo "$CRON_LINE") | crontab -
    echo "Cron job registered (runs every 10 minutes silently)."
else
    echo "crontab not found; skipped background sync setup (queries still auto-sync on demand)."
fi

echo ""
echo "Done! Open any Antigravity window and ask about your past conversations."
