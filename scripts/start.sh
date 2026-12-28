#!/bin/sh
# Start the FinSight AI chat page (task 3.9, D034, D044): check the setup, then open the app.
#
#   scripts/start.sh             # the default, Claude Sonnet (DEFAULT_CHOICE in models.py, D050)
#   scripts/start.sh laptop      # the laptop AI: free, no key
#   scripts/start.sh claude      # Claude Haiku (paid per question; needs a key with credit)
#   scripts/start.sh sonnet      # Claude Sonnet: smarter, about 1 cent a question; same key and credit
#   scripts/start.sh gemini      # Gemini free tier
#   scripts/start.sh replay      # saved answers, no AI
#   scripts/start.sh --rebuild   # first rebuild the database from the downloaded SEC data
#
# For the laptop AI it also starts Ollama and loads the model again if needed.
# The page opens at http://localhost:8501. Stop everything with Ctrl+C.
set -e
cd "$(dirname "$0")/.."
PY=.venv/bin/python
MODELS="$HOME/finsight-models"
if [ ! -x "$PY" ]; then
    echo "No .venv yet. Run: python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'"
    exit 1
fi
for arg in "$@"; do
    case "$arg" in
        laptop|claude|sonnet|gemini|replay) FINSIGHT_MODEL="$arg"; export FINSIGHT_MODEL ;;
        --rebuild)
            "$PY" scripts/load_database.py --downloaded --rebuild
            "$PY" scripts/create_reader.py ;;
        *) echo "Unknown option: $arg (use laptop, claude, sonnet, gemini, replay or --rebuild)"; exit 1 ;;
    esac
done

MODEL="${FINSIGHT_MODEL:-$("$PY" -c "from finsight.text_to_sql.models import DEFAULT_CHOICE as d; print(d)")}"
if [ "$MODEL" = laptop ] && command -v ollama >/dev/null; then
    up() { curl -s -m 2 http://localhost:11434/api/tags >/dev/null; }
    if ! up; then
        echo "Starting Ollama..."
        ollama serve >/dev/null 2>&1 &
        tries=0
        until up || [ "$tries" -ge 20 ]; do sleep 1; tries=$((tries + 1)); done
    fi
    if up && ! ollama list | grep -q '^arctic-text2sql' && [ -f "$MODELS/Modelfile.arctic" ]; then
        echo "Loading the laptop AI from $MODELS (about a minute)..."
        (cd "$MODELS" && ollama create arctic-text2sql -f Modelfile.arctic) || echo "Could not load it."
    fi
fi

"$PY" scripts/check_setup.py || { echo; echo "Not ready yet: follow the steps above."; exit 1; }
exec .venv/bin/streamlit run scripts/app.py
