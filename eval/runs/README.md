# eval/runs/

Saved test results. Each `.jsonl` line is one question with the AI's reply, the
SQL and the time. They are kept as evidence for the scores in the docs; grade
one again with `python scripts/bake_off.py grade <file>`. Files ending in `-real` are the
48 real-user questions; the others are the 83 exam questions plus 7 to refuse.

| File | What it is | Score |
| --- | --- | --- |
| `claude-claude-sonnet-5-6` | **Final run**, Dec 28: Sonnet writes the SQL | 72 of 83; real 45 of 48 |
| `claude-claude-sonnet-5-6-run1` | First run of the same design, Dec 27 | 71; real 44 |
| `claude-claude-sonnet-5-6-form` | Sonnet fills in the form (D045: not used) | 59; real 39 |
| `ollama-arctic-text2sql-form` | Laptop AI fills in the form (used today) | 58; real 36 |
| `ollama-arctic-text2sql-form-before-conditions-real` | The same, before conditions were read (D043) | real 30 |
| `ollama-arctic-text2sql` | Laptop AI writes the SQL (first design) | 35 |
| `gemini-gemini-3.8-flash` | Gemini free tier, stopped Dec 28, unfinished: 20 of 83 unanswered (daily limit) | 46 so far |
| `pretend-users-1`, `-verdicts` | 68 chats by AI helpers, and their verdicts (D048) | 28 good, 31 ok, 9 bad |

Never read the locked half of the `-real` files question by question (D042).
