<!-- PROGRESS.md — the current milestone only: tasks, status, next step. Closed milestones move to HISTORY.md -->

# FinSight AI — Progress Tracker

## At a Glance

| | |
| --- | --- |
| **Current milestone** | 4 of 8 — RAG over SEC filings (questions answered from the report text) |
| **Status** | Tasks 4.1 and 4.2 done; 4.3 done: right piece in the top 5 for 55 of 61 (90%, target 80%) since step 3b. Task 4.4, step 3b run Dec 30 (D064): search in the report's words, and a second time for what is missing. **44 of 61 right (31 before); the pass mark is 45: missed by one.** All 14 "not in the report" right |
| **Next step** | Plan with the user first. Proposed: step 3c, fix the figure check (G36, free); then step 4, the chat page (about $0.13, ask before paying). Answers to read: `eval/runs/answers_second_look.md` |
| **Gaps due** | In this milestone: G4, G5. Before the next demo: G2 (`GAPS.md`) |
| **Blockers** | None. About $0.50 of Claude credit left (the user saw $0.52 before the last 6 questions) |
| **Last updated** | December 30, 2026 |

## Milestone 4 — RAG over SEC Filings

RAG = find the right pieces of a report, then let the AI answer only from them.

**Goals (agreed Dec 29):**
1. Answer any question about the text of the reports, not only "why" and risks.
   *"Who are NVIDIA's competitors?"*
2. Find numbers that are in a report but not in our database, with a disclaimer.
   *"What was AT&T's R&D spending in 2024?"*
3. Calculate with those numbers, with the same disclaimer. The AI finds the
   number; our code does the math. *"What share of AT&T's revenue went to R&D?"*
4. Explain the "why" behind any database number or calculation, also as a
   follow-up. *"How much did NVIDIA's revenue grow?" then "Why?"*
5. Compare reports, between years or companies.
   *"How did NVIDIA's risks change from fiscal 2023 to 2024?"*

**Definition of done:** all five kinds of question work on the chat page, every
answer shows its passage, missing answers get "I don't know", and the scorecard
is measured on locked questions.

### Tasks (planned)

| # | Task | Status | Done when |
| --- | --- | --- | --- |
| | **Part A: NVIDIA and Nike, fiscal 2024** | | |
| 4.1 | Test questions first: 113 on NVIDIA and Nike (38 locked), built from what our target users ask (mix below). Check the two doubtful Pfizer answers | **Done** (Dec 29) | Every kind and every user group covered; each answer's sentence or table row is found in the report; Pfizer: one answer proven wrong, the other set aside (needs a 10-Q we do not have) |
| 4.2 | Read the whole reports, tables included, cut them into pieces and store them (D056) | **Done** (Dec 29): NVIDIA 314 pieces, Nike 337 (size changed in 4.3); all 334 answer quotes are inside one piece | Every expected sentence or table row is inside one piece; each piece knows its report, section and link; table numbers keep their year and unit |
| 4.3 | Search, one step at a time: keywords, then meaning, then both, then reranking. Also compare piece sizes (about 200, 450, 800 words), and let the search read each piece's company, year and section titles (agreed Dec 29) | **Done** (Dec 30): keywords 69% (D057), meaning 72% (D058), both together 79% (D059). Reranking tested and dropped: 42 of 61 (D060). With search words by the AI (step 3b of 4.4, D064): **90%** (55 of 61), number questions 75% (9 of 12), no kind under 70%. Those words need the paid AI (under $0.0001 a question); without it, 79% | A score for each step; right piece in the top 5 for at least 80% of open questions; only steps that help are kept |
| 4.4 | One short, natural answer on the chat page, from the database, the report or both, with quiet source numbers; or a plain sentence that the report does not say it | In progress (D061-D064): steps 1 to 3b run, below; the pass mark for right answers is missed by one (44, needs 45). Not on the chat page yet | Every shown quote is the report's own text, and every figure is in a source. The source opens to the exact sentence and page. For a number shown only in a chart, the answer says so and gives the link (G27) |
| 4.5 | Numbers from the report, and math on them by code, with the disclaimer. Must fix the 6 open questions that lack a calculation: NK29, NK50, NK60, NK61, NV41, NV62 | Not started | Year, unit and passage shown each time; never replaces a number we have; those 6 are right |
| 4.6 | "Why?" as a follow-up to an earlier answer (both in one question is in 4.4) | Not started | The company, metric and year carry over; if only the parts are explained, the answer says so. Then the user, and 2-3 other people if possible, type their own questions (G15). With those, decide what to do about points the AI leaves out (G38, 6 answers) and cards not found (G39, 4 answers): clearer instructions, a stronger AI, or a better search |
| | **Part B: all companies** | | |
| 4.7 | The other companies, 80 more questions (36 locked), including AT&T R&D and Deere borrowings (G5), and at least 8 lender questions. Pfizer's Q2 2023 10-Q for the last doubtful answer (ask before downloading) | Not started | All 15 in, or a stated reason; results by kind of question and by user group |
| 4.8 | Compare reports, the last 10 questions (4 locked) | Not started | Each side of the comparison has its own passage |
| 4.9 | Scorecard, safety test, AI-off and demo modes | Not started | Locked questions run once; a planted fake instruction is not obeyed; old tests pass |

If time runs short, Part A alone is a complete demo.

Choices and their alternatives: D053 in `DECISIONS.md`.

### Task 4.4 in steps (D061)

| Step | What | Expected cost |
| --- | --- | --- |
| 1 | **Done** (Dec 30). The answer writer and its checks, tests first, with scripted replies instead of an AI. 10 mixed questions (`eval/mixed_questions.json`); the search has the right card in the top 5 for all 9 that need one | $0 |
| 2 | **Done** (Dec 30). 10 questions drawn by chance, answered by Claude Haiku: 4 good, 5 with something missing or confusing, 1 wrong; no wrong number. About $0.0011 and 5 seconds each | $0.0109 (paid) |
| 3 | **Run** (Dec 30). All 75 open questions with 12 and with 8 cards, and the 13 rewordings: 31 of 61 right with 12 cards, 24 with 8; rewordings 5 of 13 | $0.2055 (paid) |
| 3b | **Run** (Dec 30, D064): the AI also writes search words in the report's language, the code searches a second time for what is missing, and an answer says "I didn't find it". All 75: 44 of 61 right, 15 partly, 2 wrong; 14 of 14 "not in the report" | $0.1751 (paid) |
| 3c | Proposed: fix the figure check that stops right amounts due in later years (G36), tests first; then ask its 2 questions again (NV22, NV62). Also keep "the lines" out of answers (G37) | under $0.01 |
| 4 | Sorting (database, report or both), the chat page, a sentence for a single database figure, and the 10 mixed questions from start to finish with Sonnet and Haiku. Also run the 13 rewordings again (G35, about $0.03) | about $0.13 |

Paid so far $0.39; about $0.53 in all (first plan: $0.32). Pass marks: right for at
least 45 of the 61 questions the report answers; says it does not know for all 14 it does
not; the source supports the answer in 90%; at least 8 of the 10 mixed questions right.

### Rules for numbers from a report

- The database is always first. The report is used only for a number we do not
  have, and not when we know the company does not report it.
- Disclaimer: "Read from the report by AI, not in our checked database. Please
  check the passage below."

### The test set: about 200 questions, chosen from what our users need

| Kind | Made (NVIDIA, Nike) | Still to make (Part B) | Example |
| --- | --- | --- | --- |
| "Why" and explain, also as a follow-up | 23 | 25 | "Why did Nike's gross margin change?" |
| Facts about the business | 22 | 17 | "Who are NVIDIA's competitors?" |
| Numbers not in our database | 18 | 14 | "How much revenue came from China?" |
| Math on those numbers | 9 | 10 | "What share of revenue is that?" |
| Risks, debt terms, lawsuits | 18 | 8 | "When does Nike's debt come due?" |
| Not in the report | 23 | 6 | the right answer is "I don't know" |
| Compare reports | 0 | 10 | "How did the risks change?" |
| **Total** (locked) | **113** (38) | **90** (40) | |

- **Where they come from:** 60 were written by AI playing our four kinds of user
  (D054). 53 start from questions real people asked online, each with its link (D055).
- **Users:** everyday investors and students, analysts, lenders, and people who
  study a company. At least 25 questions each. Lenders have only 17 so far, so
  Part B needs at least 8 more.
- **Real questions are harder:** the report fully answers 12 of the 53, partly 24,
  and not at all 17. Of the 60 AI-written ones it fully answers 48. So a good
  "partly" answer, which says what is missing, matters as much as a full one.
- **Rewordings:** 30 open questions are asked again with typos, casual or vague
  wording (13 made). The answer must stay the same.
- **Locked:** not run and not read until 4.9.
- **Part B** starts from the 99 real needs left in `eval/real_people_needs.json`
  (not to be read either). Files so far: `eval/report_questions_open.json`,
  `eval/report_questions_locked.json`.
- Every mistake found later becomes a new test question.

### Checks taken from real users' complaints about similar apps

1. The period in the answer is the one asked for.
2. Every passage belongs to the company asked about.
3. After a change of topic, the latest question is the one answered.
4. Refusing a question the report does answer is counted separately.
5. A "why" answer explains what really happened, also when the user has it wrong.

### The scorecard

| Measure | Target |
| --- | --- |
| Right piece in the top 5 | 80% overall, no kind under 70% |
| Quotes found word for word in the report (checked by code) | 100% |
| Passage supports the answer (read by hand) | 90% |
| Report numbers right (value, year, unit) | 90% |
| "I don't know" when the report has no answer | all |
| Says what is missing when the report answers only partly | 90% (proposed) |
| Same answer after rewording | 90% |
| Speed and cost per question | measured, no target yet |

Milestone 3's 719 tests keep passing after every task. Three old questions had
to be refused because we had no report text (AWS growth, iPhone sales, Costco's
competitors); their expected answers change when the reports are in.

### Money and approvals

- Paid so far in this milestone: $0.39. About $0.50 is left (Dec 30); the real
  balance is only on the Claude Console. Search tests are free, so most testing
  costs nothing. We measure 10 questions before any full paid run.
- To save money, database figures in these tests come from our own checked SQL;
  only about 10 questions run through Claude Sonnet from start to finish.
- Ask first: each paid run; each download, such as more 10-Ks from the SEC (free).

## All Milestones

| # | Milestone | Status |
| --- | --- | --- |
| 1 | Project Setup | Done |
| 2 | Financial Data Collection & Database | Done (Dec 19): 15 companies, all pass the validation gate |
| 3 | Text-to-SQL | Done (Dec 28): 72 of 83, 7 of 7 refusals, 45 of 48 real-user questions |
| 4 | RAG over SEC Filings | In progress (4.1 to 4.3 done; 4.4: 44 of 61 answers right, pass mark 45) |
| 5 | AI Agent & Evidence Verification | Not started |
| 6 | Evaluation & Improvement | Not started |
| 7 | Fine-Tuning & Model Comparison (optional) | Not started |
| 8 | Deployment & Presentation | Not started |

Task tables of closed milestones and the daily log: `HISTORY.md`.
