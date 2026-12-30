<!-- GAPS.md — every known drawback, and when to fix it. Read the matching section when a milestone starts and before it closes. -->

# Known Gaps, and When to Fix Them

How to use it:
- **Starting a milestone:** read its section and put its gaps in the task list.
- **Closing a milestone:** each of its gaps is fixed, or moved to a later
  section with the reason.
- **New drawback found:** add it here the same day, with a real example.
- **Fixed:** move it to "Fixed" at the end, with the date.

Written December 28, 2026. "Seen" = seen in a real answer or measured that day,
unless a date is given.

## Now, or before the next demo

| # | Gap | Example | Fixed when |
| --- | --- | --- | --- |
| G2 | The company data is from Nov 24-25, 2026 (Exxon's new file: Dec 28) | Probably out of date for companies that report in December, such as Oracle, Nike and Costco (not checked at the SEC) | All 15 downloaded and loaded again, `answer_key.py` and `record_demo.py --check` pass |
| G3 | Nothing warns when a company stops filing or gets a new SEC number | Exxon, July 2026 (D049) | The refresh lists companies with no report for about 5 months |

## Milestone 4: answers from the report text (RAG)

| # | Gap | Example | Fixed when |
| --- | --- | --- | --- |
| G4 | "Why" questions get no reason | "Why did NVIDIA's revenue grow so much in fiscal 2024?" | The answer gives management's reasons with the passage |
| G5 | Some numbers are in the report but not in our database | Deere long-term borrowings 2024 ($43,229M), AT&T R&D 2024 ($955M), Microsoft acquisitions 2024 | They are found in the text, labelled "from the report, not checked" |
| G27 | Pictures in a report are not read, so a number shown only in a chart is missing | Nike's five-year stock return graph (fiscal 2024, page 28) has no table. Nike's gross margin chart is fine: the text gives the same parts | The answer says the report shows it in a chart, with the link (4.4); each new report is checked for charts with no table (4.7) |
| G29 | The check on written answers does not see everything (Dec 30) | It cannot judge a sentence without a figure ("because of higher prices"), and it missed 4 of 20 wrong years and 7 of 118 wrong digits put in on purpose (D061) | Answers are read by hand in 4.4; the sources support 90% of them |
| G30 | The 10 mixed questions were written by the assistant that builds the app (Dec 30) | All 9 that need a card find it in the top 5; for the 61 open questions it was 79% then, so these are easier | Real people type their own in 4.6 (G15) |
| G32 | Reasons in the report are missed or not told (Dec 30) | 13 of 16 "why" questions right since step 3b. Still: "Why did Nike cut jobs?" leaves out cost savings | At least 45 of the 61 answers right (Dec 30, step 3b: 44) |
| G33 | Two figures for the same thing stand side by side without a reason (Dec 30) | NVIDIA's dividend: $0.0160 from our database and $0.16 from the report, before the 10-for-1 split | The answer gives one figure, or says why there are two |
| G35 | The same question in other words can get a worse answer (Dec 30) | 5 of 13 rewordings right, against 8 in their first wording. "who nvidia says its rivals are" finds no competitors | Same answer for 90% of the rewordings (not run again after step 3b: do it in step 4 of 4.4) |
| G36 | The figure check stops right answers about amounts due in later years (Dec 30) | "How much debt does NVIDIA have to pay back in each of the next five years?" gets no answer: $1,250 million, due in fiscal 2025, stands in a 2024 column. 2 of 61 answers | Both answers pass, and the planted wrong years are still caught |
| G37 | The AI sometimes talks about "the lines" it was given (Dec 30) | "The lines give only a total for all endorsers": 4 of 75 answers | No answer names them |
| G38 | The AI leaves out an important point although it read the card (Dec 30) | "What does Nvidia say about export restrictions?" leaves out that its competitive position was harmed. 6 of 61 answers | Decided in 4.6, together with real people's questions; a stronger model is one option |
| G39 | One needed card is still not found (Dec 30) | "Why did Nike cut jobs?" misses the card with cost savings. 4 of 61 answers | Decided in 4.6: at most 2 of 61, or a stated reason |

## Milestone 5: the agent and its checks (judgement)

| # | Gap | Example | Fixed when |
| --- | --- | --- | --- |
| G6 | A corrected (restated) figure is given without saying so | J&J revenue 2022: says $79,990M, not that $94,943M was reported first. 757 yearly figures differ by more than 1% from the first report | A note names both when they differ clearly, and "did X change?" answers first reported vs now (from task 3.12) |
| G7 | Quarters and the year can be on a different basis after a restatement | J&J 2022: our four quarters add up to $87,381M, our year is $79,990M (AUDIT I5, I16) | The answer says so, or uses one basis |
| G8 | A refusal does not offer what we do have | "How many shares did Apple buy back?" refused; we have the dollars ($94,949M). "Last month" refused; we have the latest quarter | The nearest thing we have is offered |
| G9 | Vague questions are not asked back | "whats revenue" lists 15 companies | One short question back, or the reading is stated ("growth" = revenue, "turns into profit" = net margin; from task 3.12) |
| G10 | A ratio's definition is not always stated | Costco days payable: 30.21 by our formula, 30.02 by another common one | The answer names the formula it used |
| G11 | An empty ratio has no reason | Oracle debt-to-equity 2022 is blank; equity was negative | The answer says why |
| G12 | Numbers that seem not to add up are not explained | AT&T 2024: assets minus liabilities is $13,873M more than the equity shown | One line explains it |
| G25 | No company overview written by code (from task 3.12) | "Is Nike doing well?" depends on what the AI picks to show | A fixed set of figures with years and sources |

## Milestone 6: testing and improving

| # | Gap | Example | Fixed when |
| --- | --- | --- | --- |
| G13 | The score is 71-72 of 83 on two runs; chance moves it | Three misses fixed, two new ones, with the same instructions | Several runs, reported as a range; misses grouped by cause |
| G14 | The short answer on top is not part of the exam | Code checks its numbers, nobody grades its meaning | It is graded too |
| G15 | No real people have tested it; the pretend users' chats were not judged again after the fixes | 28 good, 31 ok, 9 bad of 68, before the fixes | A second round, and a few people using the app. Partly helped Dec 29: 53 report questions start from what real people asked online (D055) |
| G16 | 1,624 missing values have no checked reason | "not yet checked against the filing". One known cause: Microsoft's short-term investments 2009-2017 sit under an older tag (AUDIT I7) | The ones users ask for are checked |
| G17 | Extra rows, and small display faults | "Which companies grew above 10%?" also lists those that did not; "$-0.0030 per share"; 0.247 instead of 24.7%; "3.043 cents"; a wrong "earlier version (rejected)" note on Costco's gross profit (seen Dec 27) | Each has a test |
| G24 | EBITDA and EBITDA margin are not in our figures (from task 3.12) | Test questions R11, R12 | Calculated by one stated formula, with its parts shown |
| G26 | A ranking does not keep each share it ranked by (from task 3.12) | "Which company keeps the most of its sales?" | The ranked share is a column, with a test |
| G18 | Cleaning rules were made for large companies | Fixed dollar limits, four places that choose the default version (AUDIT I15, I17-I19) | Reviewed before any new or small company is added |

## Milestone 7: comparing models (optional)

| # | Gap | Example | Fixed when |
| --- | --- | --- | --- |
| G19 | Claude Haiku was never scored; it costs about 20 times less per token | Only Sonnet passed 80% | Same questions, same grader |
| G20 | The free laptop AI is weak | 58 of 83; no corrections in the chat, no short answer, weak on EBITDA | Fine-tuned or replaced, or kept as a backup with its score stated |

## Milestone 8: putting it online

| # | Gap | Example | Fixed when |
| --- | --- | --- | --- |
| G21 | It runs only on this laptop, and even the free demo needs the database | Nobody can open it from a link. Library versions are not pinned either, so a fresh install could behave differently. A full rebuild (`scripts/start.sh --rebuild`) has not been run since the read-only user was added (Dec 20) | Hosted, or one command on a clean computer, with pinned versions |
| G22 | A public page would let anyone spend the Claude credit | No login, no limit per user | A limit per user and per day, or demo mode for visitors |
| G23 | The page looks plain | Streamlit's standard look | The custom front end |

## Limits we chose (not faults)

- 15 large US companies, no banks or insurers (D009, D030).
- No stock prices, forecasts or investment advice.
- Demo mode answers only its 11 saved questions (D051).

## Fixed

- G1 (Dec 28): work since Dec 25 was only on this laptop; committed and pushed.
- G31 (Dec 30): the check stopped right numbers written another way ("$7.5 billion" for
  7,545 in millions). Code now rounds the source figure itself and compares (D062).
- G28 (Dec 30): the search missed its target by one question (48 of 61). With search words by the
  AI: 55 of 61 (90%), number questions 9 of 12 (75%) (D064). Without the paid AI it stays at 48.
- G34 (Dec 30): the app said "the report doesn't say" about things the report does say, in 15 of 61
  answers. Now 0: it searches twice and says "I didn't find it" (D064).

Earlier fixes are in `HISTORY.md` and `AUDIT.md`.
