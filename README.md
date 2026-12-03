# An analyst that never sees the data

> **This branch is not the submission.** It holds a fix that was measured on every question and not
> shipped. `main` is the submitted code, and its README says why. Everything below describes this branch.

An agent that answers business questions about a 24-table retail dataset: the TPC-DS benchmark stored as
Parquet files and queried in place with Apache DataFusion, a small stand-in for a lakehouse. Built for
e6data's intern assessment "build an agent, then improve it from its logs". A coding assistant was used
throughout; the last section says who did what.

**Outcome, written down before the first run** (`agent/config.py`, first commit):

> Given a plain-English question about a 24-table retail lakehouse, return the correct answer and the single
> read-only SQL query that produced it, or say the lakehouse cannot answer it, while the model is sent only
> the catalog (table names, column names, types and counts) and never a row or a query result.

Phase 2 changed one clause, on evidence from the logs: the model may also be sent a context layer (reviewed
sentences on what tables and columns mean), and never a stored value.

| Claim | How to check it |
|---|---|
| The answer came from the query shown | `python -m agent verify <log>` runs the logged SQL again |
| The answer is correct | `python -m evals.run --name mine`: reference answers committed before the agent ran, computed by DuckDB, a different engine |
| No row, stored value or result reached the model | `python -m analysis.egress <batch>` searches every saved request |

## Run it in three commands

Python 3.11 or newer, and a network connection.

```
pip install -r requirements.txt
python -m agent setup
python -m agent demo
```

`setup` builds the data and the context layer. `demo` needs no API key: it replays a recorded run with the
model's replies taken from the recording, runs the SQL and the checks for real, and prints the whole log.
For your own question, put a free Groq key in `.env` and run `python -m agent ask "..."`.

## What happens in a run

| Step | Who | What |
|---|---|---|
| 1 pick tables | model | Reads the question and one sentence per table. Picks tables, or says the data cannot answer. A refusal stands only after the model was shown every column name |
| 2 look up | code | Fetches those tables' columns: type, empty share, where each points, what it means |
| 3 plan + SQL | model | States a plan and writes one SELECT |
| 4 check | code | The engine plans the query read-only; a guard looks up its text values in the data. A failure goes back to step 3, at most twice |
| 5 run | code | Runs the query in a separate process, twice, and compares |
| 6 answer | code | Formats the result and adds notes for the user. No model call |

Every run writes one file, `runs/<batch>/<run id>.jsonl`: the input, the plan, every model call and tool
call with its input and output, every check, the final output, the time and the tokens
(`python -m agent show <log>`).

## Results

`python -m analysis.report` recomputes every number from the logs into `RESULTS.md`. Runs that reached the
outcome, three runs per version, same model (gpt-oss-120b hosted by Groq).

| Questions | Phase 1 | After round 1 | After round 2 | This code |
|---|---|---|---|---|
| The first 36 | 82 of 108 | 93 | 94 | 101 |
| 40 more, used to develop this code | 71 of 120 | 80 | 101 | 110 |
| 30 held back, never read | 51 of 90 | 57 | 72 | 72 |
| 24 by a second writer | 52 of 72 | 53 | 63 | 61 |

- Round 1 fixed a rate-limit crash and added a guard. Round 2 is the bug and the feature below. This code
  adds the fix of "What the logs showed next". Every number in the last column was measured on this code.
- All four sets were written by assistant sessions that could not see the agent. The 40 were developed
  against, so that row flatters this code.
- The round 2 code run again a day later, unchanged, scored 100, 74 and 63 on the last three sets. A
  difference of two or three runs between versions is noise.
- With every table and column renamed (`evals/twin.py`), the round 2 code with catalog only falls from 84
  to 64 of 120, and with the layer from 101 to 98: without the layer the model leans on having read this
  public benchmark.

## The bug: the agent's own guard turned a right query into a wrong answer

`python -m analysis.round2 trail set2_final_r1 s35` prints the lines quoted here.

- **Symptom.** "How many store sales line items were rung up at our stores located in California?" was
  answered 275,460. The right answer is 0: the only store is in Tennessee. Right in 0 of 3 runs.
- **Hypothesis 1: the model misread the question.** Killed by line 7: its first query ends
  `WHERE s.s_state = 'CA'`, which is right.
- **Hypothesis 2: the guard made it change a right query.** Confirmed. Line 10, the guard's complaint:
  "store.s_state has no value 'CA' ... use a different column". Line 12, the next plan: "the single store
  row must be the California location". Line 13: the same query without the condition. Line 20: 275,460.
- **Cause.** The guard took every value that is not in the data for a spelling mistake. Sometimes the thing
  asked about is not there, and saying so is the answer.
- **Fix** (`agent/literals.py`, tag `fix-guard-absent`). A value the question itself names runs as written;
  only the model's own guess is asked about, once; an answer built on a value no row has says so. Right in
  3 of 3 runs.
- **Rejected.** Removing the guard: it was worth 9 runs of 108 (93 against 84). Showing stored values to
  the model: 95 against 93, and it gives up the outcome sentence.

The fix does not move the total of the 40 beyond run-to-run noise (80, 78 and 81 of 120); runs that end
with no answer fall from 10 to 3.

## The feature the logs argued for: a context layer

The remaining misses were about meaning, and the catalog has only names and counts. In
`runs/set2_final_r1`, s18 plans "Count distinct ss_item_sk in store_sales, which represents each product
sold" and answers 1,800 where 900 is right, because the item table keeps earlier records. In s22 a return
is matched to its sale by order number alone, rows multiply, and 26.4M comes out where 60.3M is right.

- `agent/profile.py` finds row keys, relationships and history tables from the data: 102 of 102 of the
  benchmark kit's declared relationships, and 22 of 24 row keys.
- `context/notes.json` holds the reviewed sentences. 29 carry a query that `setup` runs; a sentence that is
  false on the data is left out. While the layer was written, that check caught two (HISTORY.md).

Its effect, on the round 2 code: 101, 72 and 63 on the last three sets with the layer, 84, 63 and 55 with
it switched off, for 9% more input tokens on the 40. On the 30, question by question, the layer is better
on 9 and worse on 5 (section 28): too few questions to call it settled.

How much of the layer needs an author? With every reviewed sentence removed and only what profiling finds
kept (`--context profile`), the same three sets score 90, 67 and 60 (section 38). Against the full layer
run the same day (100, 74 and 63), 15 of the layer's 35 gained runs need nobody to write anything.

## What the logs showed next: the feature made the agent refuse

After round 2 was measured, its logs were read again, counting refusals instead of totals.
`python -m analysis.refusals` prints the counts below.

- **Symptom.** The agent said "cannot answer" on 13 runs that have an answer. q07 asks for the brands of
  items whose manager is number 28: right in 3 of 3 runs before the layer, refused in 3 of 3 with it.
- **Where.** All 13 were refused at step 1, which has seen no column. The versions without the layer
  refused needlessly 15 times, never at step 1. `python -m analysis.round2 trail set1_round2_r1 q07`,
  line 3: "No table in the list contains a manager identifier".
- **Cause.** The item line of the table list reads "Products, each with its brand, manufacturer, category,
  class, color, size, units and price". A true sentence was read as a complete one. The layer gained more
  than this cost, so no total showed it.
- **Fix** (`refusal_made_with_every_column_in_view` in `agent/workflow.py`). A refusal at step 1 stands
  only after the model was shown every column name.
- **The first wording was wrong, and its own logs showed it.** It asked whether "some column could hold
  what the question asks for". The first version then made 6 runs answer questions that have no
  answer, 3 through this wording and 3 through a hint added to the table prompt: "how many people visited
  our website" came back as 0 (`trail set1_r3_r1 q31`). The hint is removed, and the check now asks for the
  very thing that was said to be missing.
- **Measured on all 130 questions, three runs each.** Needless refusals: 13 before, 0 now. Of the 51 runs of
  questions that have no answer, 50 are still refused. On the first two sets, where the fix was developed,
  the total rises by 7 and by 9 runs. On the other two it does not: 72 against 72 on the held-back 30 and
  61 against 63 on the second writer's 24. There the refusals it removed became wrong answers: 21 wrong
  answers on those two sets before, 29 now. Price: 14 to 30% more input tokens per question, by set.
- **Rejected.** Adding "manager" to the sentence: the next unmentioned column fails the same way. Showing
  every column name on every question: about 2,000 more tokens each time; the check spends them only when
  the model refuses.

This code also carries two rules for the SQL writer that came from counted misses on the 40 (this engine
drops the fraction when it divides two whole numbers; a conditional count needs ELSE 0). They were not
measured apart from the fix.

## Privacy

- Sent to the model: the prompt files, the question, table and column names and types, counts worked out
  from the data, the reviewed sentences, its own earlier output, and complaints written by code.
- Never sent: rows, results, stored values, the raw text of run-time errors. Code formats the answer.
- The logs keep everything and would stay on the machine that holds real data. They are committed here
  because the data is a public synthetic benchmark.
- Checks: `analysis.egress` searches every saved request for stored values. It finds nothing in the 821 requests
  that the 12 measured batches of this code sent (section 43). It does find the leaks
  in a batch that sends values on purpose. `setup` refuses a sentence that contains a stored value.
- The scan caught the fix's own text. Its first instruction said "reply with the tables to look up", and
  "tables" is a stored value in this data: 84 requests (section 43). Reworded; a test now reads the fixed
  texts the code can send.
- Limits: the question goes to the model. The scan reads the text built at run time, not the fixed prompt
  files, which contain such words too. The assistant read query results while building; with customer
  data it should not.

## Concurrency

- In parallel: the runs of a batch, each with its own log file and its own engine process.
- Not in parallel: the steps of one run, two writers on one log, the data build, and two runs spending the
  same rate-limit tokens. That last one was wrong at first: on one free key 14 of 36 Phase 1 runs failed.
  Now a request reserves its tokens from one budget behind one lock (`Budget` in `agent/llm.py`): 0 failed.
- The budget is per process: run one batch per key. For paid runs each process writes its own spend file
  into one folder per machine, and the cap is checked on their sum.

## Tests

`python -m pytest` runs 57 tests: the scorer against reference answers changed by one cent; the token
budget under eight threads; the spend ledger under four processes; the guard and the privacy boundary
against the real data with planted leaks; the fixed texts the code can send, read for stored values.

## Built and switched off, measured and not shipped

- Off by default, because no log argued for them: arithmetic between number columns that profiling finds
  (33 facts, `--arithmetic on`), and reuse of an accepted query when the same question is asked again
  (`--memory on`). Neither is measured on the questions.
- Measured and not shipped: accepted queries sent as examples, a vote over three answers, one model picking
  tools in a free loop, a smaller model. None gained; the numbers are in [HISTORY.md](HISTORY.md).

## What is not built

- A sentence of the layer picks one reading of a phrase: one "fourth quarter" question is wrong in every
  run, with the layer on or off.
- Two questions that end "by return date" or "by sale date" are answered per date in every run.
- A person still has to review what profiling finds. It was not run on the e6data engine.

## Working with a coding assistant

I used Claude Code throughout. It wrote most of the code, ran the batches and wrote the log queries.
Separate assistant sessions that could not see the agent wrote the questions and their reference SQL, and
others reviewed the finished work. "What the logs showed next", its fix and its measurement were the
assistant's work in the last night, on my instruction to read the shipped logs again with fresh eyes. A
second session then reviewed that work and found eight faults; each is corrected, or stated in HISTORY.md.

My part was the direction. The calls that changed the result:

- "Reproducible is not correct": the outcome says correct, and reference answers were fixed before any run.
- No value to the model, checked on the real requests and not on a flag in the log.
- A rate-limit crash is not a finding worth leading with; get questions the agent has never seen.
- An audit of the guard that I asked for named its defect; the new questions then showed it in the log.
- Meaning may reach the model, data may not: the context layer.
- Do not trust the summary of the round before: read the shipped agent's logs again.

What the assistant got wrong, each caught by a measurement, a log line or a test: its first outcome sentence
could not fail; its first privacy claim rested on its own log flag; it led with the rate-limit crash; its
guard turned a right query wrong; two of its reviewed sentences were false on the data; it called a question set "sealed" that had been
started once before; its context layer
made the agent refuse questions it had answered before; and its first fix for that made the agent answer
questions that have no answer.

The longer record is in [HISTORY.md](HISTORY.md): the first round, a second fault of the guard's kind,
everything measured and not shipped, which commit each batch ran on, and the repository map.
