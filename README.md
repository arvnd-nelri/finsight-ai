# FinSight AI

An evidence-grounded financial research agent for public companies.
Ask a plain-English question about a company's financial performance and get
an answer backed by SEC data: the figures, their reporting periods and units,
and citations to the filings they came from.

Master's-level AI Engineering capstone.

> **Status:** Milestone 2 (data collection and database) is done: a
> PostgreSQL database of checked SEC figures for 15 companies, each linked to
> its source filing. Milestone 3 (Text-to-SQL) is next. No
> question-answering features yet.
> See [`docs/PROGRESS.md`](docs/PROGRESS.md).

## Planned Capabilities

- SEC EDGAR data ingestion into a financial database
- Text-to-SQL for numerical questions
- RAG over 10-K / 10-Q filings for explanations
- A tool-using agent with evidence checks
- Evaluation of accuracy, grounding, latency, and cost

## Repository Layout

```text
finsight-ai/
├── src/finsight/   application code (Python package)
├── tests/          automated tests
├── data/           local data, mostly not committed (see data/README.md)
├── scripts/        helper scripts
├── docs/           project documentation
└── pyproject.toml  package metadata, dependencies, test settings
```

## Documentation

| File | Contents |
| --- | --- |
| [`docs/PROJECT.md`](docs/PROJECT.md) | Vision, design, and 8-milestone roadmap |
| [`docs/PROGRESS.md`](docs/PROGRESS.md) | Current milestone and next steps |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Components and repository layout |
| [`docs/DECISIONS.md`](docs/DECISIONS.md) | Technical decisions and trade-offs |
| [`docs/AUDIT.md`](docs/AUDIT.md) | Data consistency audit: verified results and open issues |

## Setup

Requires Python 3.12 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"   # installs finsight in editable mode, plus pytest
pytest                    # runs the test suite
```

### Database (PostgreSQL, decision D015)

On macOS with [Homebrew](https://brew.sh):

```bash
brew install postgresql@18
brew services start postgresql@18      # runs in the background, also after login
/opt/homebrew/opt/postgresql@18/bin/createdb finsight
```

Tell FinSight where the database is, in a file outside the repository:

```bash
mkdir -p ~/.config/finsight-ai
echo "DATABASE_URL=postgresql:///finsight" > ~/.config/finsight-ai/db.env
```

`postgresql:///finsight` means: this computer, your own user, no password
(Homebrew's local default). A cloud database only needs a different URL.

Create the tables and load a downloaded company (it must pass the checks):

```bash
python scripts/load_database.py 789019        # Microsoft
```

Create the read-only user that runs AI-written SQL (safe to run again):

```bash
python scripts/create_reader.py
```

Optional: the free local model (D035), kept outside the repo in
`~/finsight-models/`. Start Ollama, then load the model once from the saved
file:

```bash
brew install ollama
```

```bash
ollama serve
```

```bash
cd ~/finsight-models && ollama create arctic-text2sql -f Modelfile.arctic
```

Start the chat page (checks the database and the laptop AI first; opens at
http://localhost:8501, on this computer only):

```bash
scripts/start.sh
```

Add `--rebuild` to rebuild the database from the downloaded SEC data first.

Optional: the Gemini API free tier (D036). Create a key at
https://aistudio.google.com/apikey, then save it outside the repo (the key
is typed, not shown):

```bash
read -s "k?Gemini key: " && printf 'GEMINI_API_KEY=%s\n' "$k" > ~/.config/finsight-ai/gemini.env && chmod 600 ~/.config/finsight-ai/gemini.env && unset k
```

Ask a question (the local model by default; `--model gemini` uses Gemini,
`--model replay` uses saved answers only, `--record` saves the reply for
replay):

```bash
python scripts/ask.py "What was Costco's net income in fiscal 2019?"
```

Check the test questions' answers against the database (after any data change):

```bash
python scripts/answer_key.py            # compare with eval/answer_key.json
```
