# FinSight AI

An evidence-grounded financial research agent for public companies.
Ask a plain-English question about a company's financial performance and get
an answer backed by SEC data: the figures, their reporting periods and units,
and citations to the filings they came from.

Master's-level AI Engineering capstone.

> **Status:** Milestone 2 (data collection and database) is done: a
> PostgreSQL database of verified figures for 15 companies, each linked to
> its source filing. Milestone 3 (Text-to-SQL) is in progress: a chat page
> answers number questions in plain English with sources (72 of 83 test
> questions right with Claude Sonnet, Dec 28, 2026). Filing search (RAG) and
> the agent are not built yet. Known weak spots: [`docs/GAPS.md`](docs/GAPS.md).
> See [`docs/PROGRESS.md`](docs/PROGRESS.md).

## Capabilities

Working now:

- SEC EDGAR data ingestion into a financial database
- Text-to-SQL for numerical questions, with a chat page

Planned:

- RAG over 10-K / 10-Q filings for explanations
- A tool-using agent with evidence checks
- Evaluation of accuracy, grounding, latency, and cost

## Repository Layout

```text
finsight-ai/
├── src/finsight/   application code (Python package)
├── tests/          automated tests
├── eval/           test questions, answer keys and test results
├── demo/           saved AI replies for the demo with no AI
├── data/           local data, mostly not committed (see data/README.md)
├── scripts/        commands: download, load, ask, test, start the page
├── docs/           project documentation
└── pyproject.toml  package metadata, dependencies, test settings
```

## Documentation

| File | Contents |
| --- | --- |
| [`docs/PROJECT.md`](docs/PROJECT.md) | Vision, design, and 8-milestone roadmap |
| [`docs/PROGRESS.md`](docs/PROGRESS.md) | Current milestone and next steps |
| [`docs/HISTORY.md`](docs/HISTORY.md) | What was done, day by day |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Components and repository layout |
| [`docs/DECISIONS.md`](docs/DECISIONS.md) | Technical decisions and trade-offs |
| [`docs/AUDIT.md`](docs/AUDIT.md) | Data consistency audit: verified results and open issues |
| [`docs/GAPS.md`](docs/GAPS.md) | Known drawbacks, and the milestone that should fix each |
| [`docs/QUESTIONS.md`](docs/QUESTIONS.md) | The test questions and where they come from |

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

Download a company's SEC data (needs `SEC_USER_AGENT="Name email"` in
`~/.config/finsight-ai/sec.env`), then create the tables and load it (it must
pass the checks). `--downloaded` loads every downloaded company:

```bash
python scripts/download_sec_data.py 789019    # Microsoft
```

```bash
python scripts/load_database.py 789019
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

Start the chat page (checks the setup first; opens at http://localhost:8501,
on this computer only):

```bash
scripts/start.sh
```

This uses Claude Sonnet (paid, about 1-2 cents a question; it needs a key with
credit, see below). For the free laptop AI use `scripts/start.sh laptop`: it
starts Ollama and loads the model again from `~/finsight-models/` if needed. Add
`claude`, `gemini` or `replay` to start with another model, or switch in the page's sidebar. Add `--rebuild` to rebuild the
database from the downloaded SEC data first.

### Switching the AI model on or off (D044)

See what is ready and what is missing (free):

```bash
.venv/bin/python scripts/check_setup.py
```

**Claude, the first time:** install its package, create a key at
https://platform.claude.com/keys/api-keys, and save it outside the repo (the key
is typed, not shown):

```bash
.venv/bin/pip install -e '.[claude]'
```

```bash
read -s "k?Claude key: " && printf 'ANTHROPIC_API_KEY=%s\n' "$k" > ~/.config/finsight-ai/claude.env && chmod 600 ~/.config/finsight-ai/claude.env && unset k
```

**Stop paying:** let the credit run out with automatic top-up off, and start with
`scripts/start.sh laptop`. To make the laptop AI the default again, set
`DEFAULT_CHOICE = "laptop"` in `src/finsight/text_to_sql/models.py`.

**Demo day:** add credit in the Claude Console (the same key works), then ask one
test question and start the page:

```bash
.venv/bin/python scripts/check_setup.py --test sonnet
```

```bash
scripts/start.sh sonnet
```

**Demo with no AI (D051):** 11 saved questions, free, no key. PostgreSQL must be
running; the figures come live from it.

```bash
scripts/start.sh replay
```

After a data change, check the saved answers (free), and save them again if
needed (about 15 cents):

```bash
.venv/bin/python scripts/record_demo.py --check
```

```bash
.venv/bin/python scripts/record_demo.py
```

Keep the 4.4 GB file in `~/finsight-models/`: without it, the laptop AI has to be
downloaded and converted again (D035).

Optional: the Gemini API free tier (D036). Create a key at
https://aistudio.google.com/apikey, then save it outside the repo (the key
is typed, not shown):

```bash
read -s "k?Gemini key: " && printf 'GEMINI_API_KEY=%s\n' "$k" > ~/.config/finsight-ai/gemini.env && chmod 600 ~/.config/finsight-ai/gemini.env && unset k
```

Ask a question (Claude Sonnet by default; `--model laptop` or `--model gemini`
uses another; `--model replay` uses saved answers only):

```bash
python scripts/ask.py "What was Costco's net income in fiscal 2019?"
```

Check the test questions' answers against the database (after any data change):

```bash
python scripts/answer_key.py            # compare with eval/answer_key.json
```
