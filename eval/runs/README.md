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
| `answers_first_10.jsonl`, `.md` | First answers from the reports by Claude Haiku, Dec 30 (task 4.4, step 2); the `.md` is for reading | 4 good, 5 with something missing or confusing, 1 wrong |
| `answers_12_cards.jsonl`, `.md` | All 75 open questions and 13 rewordings, answered from 12 cards, Dec 30 (task 4.4, step 3, D063); the `.md` is for reading, wrong answers first | 31 of 61 right, 14 of 14 "not in the report"; rewordings 5 of 13 |
| `answers_8_cards.jsonl` | The 75 with 8 cards | 24 of 61; 14 of 14 |
| `answers_second_look.jsonl`, `.md` | The 75 again, with search words by the AI and a second search, Dec 30 (step 3b, D064) | 44 of 61 right, 14 of 14 "not in the report" |
| `answers_grades.json` | The grade of every answer above, with the reason | |
| `search_keywords.json` | Report search with keywords, Dec 29 (task 4.3): found or not, per open question | top 5: 42 of 61; top 8: 49 |
| `search_meaning.json` | The same with meaning search, `qwen3-embedding:0.6b` (D058) | top 5: 44 of 61; top 8: 51 |
| `search_both.json` | The two joined by place (D059) | top 5: 48 of 61; top 8: 51 |
| `search_reranked.json` | With a reranking model on top; dropped, its code is removed (D060) | top 5: 42 of 61; top 8: 47 |

Never read the locked half of the `-real` files question by question (D042).
