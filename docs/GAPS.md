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

## Milestone 5: the agent and its checks (judgement)

| # | Gap | Example | Fixed when |
| --- | --- | --- | --- |
| G6 | A corrected (restated) figure is given without saying so | J&J revenue 2022: says $79,990M, not that $94,943M was reported first. 757 yearly figures differ by more than 1% from the first report | A note names both when they differ clearly |
| G7 | Quarters and the year can be on a different basis after a restatement | J&J 2022: our four quarters add up to $87,381M, our year is $79,990M (AUDIT I5, I16) | The answer says so, or uses one basis |
| G8 | A refusal does not offer what we do have | "How many shares did Apple buy back?" refused; we have the dollars ($94,949M). "Last month" refused; we have the latest quarter | The nearest thing we have is offered |
| G9 | Vague questions are not asked back | "whats revenue" lists 15 companies | One short question back |
| G10 | A ratio's definition is not always stated | Costco days payable: 30.21 by our formula, 30.02 by another common one | The answer names the formula it used |
| G11 | An empty ratio has no reason | Oracle debt-to-equity 2022 is blank; equity was negative | The answer says why |
| G12 | Numbers that seem not to add up are not explained | AT&T 2024: assets minus liabilities is $13,873M more than the equity shown | One line explains it |

## Milestone 6: testing and improving

| # | Gap | Example | Fixed when |
| --- | --- | --- | --- |
| G13 | The score is 71-72 of 83 on two runs; chance moves it | Three misses fixed, two new ones, with the same instructions | Several runs, reported as a range; misses grouped by cause |
| G14 | The short answer on top is not part of the exam | Code checks its numbers, nobody grades its meaning | It is graded too |
| G15 | No real people have tested it; the pretend users' chats were not judged again after the fixes | 28 good, 31 ok, 9 bad of 68, before the fixes | A second round, and a few classmates |
| G16 | 1,624 missing values have no checked reason | "not yet checked against the filing". One known cause: Microsoft's short-term investments 2009-2017 sit under an older tag (AUDIT I7) | The ones users ask for are checked |
| G17 | Extra rows, and small display faults | "Which companies grew above 10%?" also lists those that did not; "$-0.0030 per share"; 0.247 instead of 24.7%; "3.043 cents"; a wrong "earlier version (rejected)" note on Costco's gross profit (seen Dec 27) | Each has a test |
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

Earlier fixes are in `HISTORY.md` and `AUDIT.md`.
