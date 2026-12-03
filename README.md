# An analyst that never sees the data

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
| 1 pick tables | model | Reads the question and one sentence per table. Picks tables, or says the data cannot answer |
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

| Questions | Phase 1 | After round 1 | This code | This code, context layer off |
|---|---|---|---|---|
| The first 36 | 82 of 108 | 93 of 108 | 94 of 108 | not run |
| 40 more, used to develop this code | 71 of 120 | 80 of 120 | 101 of 120 | 84 of 120 |
| 30 held back, not read while the agent was changed | 51 of 90 | 57 of 90 | 72 of 90 | 63 of 90 |
| 24 by a second writer, run after everything was fixed | 52 of 72 | 53 of 72 | 63 of 72 | 55 of 72 |

- All four sets were written by assistant sessions that could not see the agent. The 40 were developed
  against, so that row flatters this code.
- On the 30, question by question, the layer is better on 9 and worse on 5 (section 28): too few questions
  to call it settled.
- With every table and column renamed (`evals/twin.py`), catalog only falls from 84 to 64 of 120 and the
  layer from 101 to 98: without the layer the model leans on having read this public benchmark.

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

The effect is the last two columns of the results table, for 9% more input tokens on the 40.

## What I found next (not in this code)

After this code was measured, its logs were read again, counting refusals instead of totals
(`python -m analysis.refusals`). It said "cannot answer" on 13 runs that have an answer, and all 13 were
refused at step 1, which has seen no column. The versions without the layer refused needlessly 15 times,
never at step 1. One case: `python -m analysis.round2 trail set1_round2_r1 q07` against
`... trail final_r1 q07`. The one-sentence table descriptions are read as complete.

A fix was built and measured the same way, on all 130 questions, three runs each. It is not shipped.

- **The fix.** A refusal at step 1 stands only after the model was shown every column name. Its first
  version made 6 runs answer questions that have no answer: 3 through the wording of the check, 3 through
  a hint added to the table prompt. Its own logs showed that; the check was reworded and the hint removed.
- **What it does.** All 13 needless refusals are gone, and 50 of the 51 runs of questions that have no
  answer are still refused. It scores 101, 110, 72 and 61 on the four sets, against 94, 101, 72 and 63.
- **Why it is not shipped.** The gain is on the first two sets, where the fix was developed. On the
  held-back 30 and the second writer's 24 the refusals it removed became wrong answers: 21 wrong answers
  on those two sets before, 29 with the fix. The outcome says "correct, or say it cannot", so a refusal is
  the cheaper miss.

The fix, its logs and its numbers (section 37b of that branch's `RESULTS.md`) are on branch `round3`.
Every number in the results table above belongs to the code in this branch.

## Privacy

- Sent to the model: the prompt files, the question, table and column names and types, counts worked out
  from the data, the reviewed sentences, its own earlier output, and complaints written by code.
- Never sent: rows, results, stored values, the raw text of run-time errors. Code formats the answer.
- The logs keep everything and would stay on the machine that holds real data. They are committed here
  because the data is a public synthetic benchmark.
- Checks: `analysis.egress` finds nothing in the 608 requests it scanned and does find the leaks in a batch
  that sends values on purpose. `setup` refuses a sentence that contains a stored value.
- Limits: the question goes to the model. The scan reads the text built at run time, not the fixed prompt
  files. The assistant read query results while building; with customer data it should not.

## Concurrency

- In parallel: the runs of a batch, each with its own log file and its own engine process.
- Not in parallel: the steps of one run, two writers on one log, the data build, and two runs spending the
  same rate-limit tokens. That last one was wrong at first: on one free key 14 of 36 Phase 1 runs failed.
  Now a request reserves its tokens from one budget behind one lock (`Budget` in `agent/llm.py`): 0 failed.
- The budget is per process, and so is the spend ledger file: run one batch per key.

## Tests

`python -m pytest` runs 45 tests: the scorer against reference answers changed by one cent; the token
budget under eight threads; the guard and the privacy boundary against the real data with planted leaks.

## What is not built

- A fix for the needless refusals that holds on questions it was not built from (above).
- A sentence of the layer picks one reading of a phrase: one "fourth quarter" question is wrong in every
  run, with the layer on or off.
- A person still has to review what profiling finds. It was not run on the e6data engine.

## Working with a coding assistant

I used Claude Code throughout. It wrote most of the code, ran the batches and wrote the log queries.
Separate assistant sessions that could not see the agent wrote the questions and their reference SQL, and
others reviewed the finished work. "What I found next" was also the assistant's work, on my instruction to
read the shipped logs again with fresh eyes.

My part was the direction. The calls that changed the result:

- "Reproducible is not correct": the outcome says correct, and reference answers were fixed before any run.
- No value to the model, checked on the real requests and not on a flag in the log.
- A rate-limit crash is not a finding worth leading with; get questions the agent has never seen.
- An audit of the guard that I asked for named its defect; the new questions then showed it in the log.
- Meaning may reach the model, data may not: the context layer.

What the assistant got wrong, each caught by a measurement, a log line or a test: its first outcome sentence
could not fail; its first privacy claim rested on its own log flag; it led with the rate-limit crash; its
guard turned a right query wrong; two of its reviewed sentences were false on the data; it called a question set "sealed" that had been
started once before; its context layer
made the agent refuse questions it had answered before; and its fix for that turned refusals into wrong
answers on questions it was not built from.

The longer record is in [HISTORY.md](HISTORY.md): the first round, a second fault of the guard's kind,
what was measured and not shipped, which commit each batch ran on, and the repository map.
