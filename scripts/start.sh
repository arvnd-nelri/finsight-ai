#!/bin/sh
# Start the FinSight AI chat page (task 3.9, D034): check the setup, then open the app.
#
#   scripts/start.sh             # check the database and the AI, then start the page
#   scripts/start.sh --rebuild   # first rebuild the database from the downloaded SEC data
#
# The page opens at http://localhost:8501. Stop it with Ctrl+C.
set -e
cd "$(dirname "$0")/.."
PY=.venv/bin/python
if [ ! -x "$PY" ]; then
    echo "No .venv yet. Run: python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'"
    exit 1
fi
if [ "$1" = "--rebuild" ]; then
    "$PY" scripts/load_database.py --downloaded --rebuild
    "$PY" scripts/create_reader.py
fi
"$PY" - <<'PYEOF'
import sys
import httpx, psycopg
from finsight.config import ConfigError
from finsight.text_to_sql.runner import reader_conninfo
try:
    with psycopg.connect(reader_conninfo()) as conn:
        n = conn.execute("SELECT count(*) FROM companies").fetchone()[0]
except (ConfigError, psycopg.Error) as err:
    sys.exit(f"Database not ready: {err}\nStart PostgreSQL (brew services start postgresql@18), "
             "or rebuild it: scripts/start.sh --rebuild")
print(f"Database: {n} companies, read-only user OK")
try:
    httpx.get("http://localhost:11434/api/tags", timeout=2)
    print("Laptop AI: Ollama is running")
except httpx.HTTPError:
    print("Laptop AI: Ollama is not running. Start it with `ollama serve`, or pick Gemini or Replay in the page.")
PYEOF
exec .venv/bin/streamlit run scripts/app.py
