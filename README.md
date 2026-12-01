# An analyst that never sees the data

An agent that answers business questions about a 24-table retail lakehouse: the TPC-DS benchmark stored as
Parquet and queried with Apache DataFusion. Built for e6data's intern assessment "build an agent, then
improve it from its logs".

**Outcome, written down before the first run** (it is in `agent/config.py` in the first commit):

> Given a plain-English question about a 24-table retail lakehouse, return the correct answer and the single
> read-only SQL query that produced it, or say the lakehouse cannot answer it, while the model is sent only
> the catalog (table names, column names, types and counts) and never a row or a query result.

Each part of that sentence has its own check:

| Claim | How to check it |
|---|---|
| The answer came from the query shown | `python -m agent verify <log>` re-runs the logged SQL on the local data and compares a fingerprint of the result |
| The answer is correct | `python -m evals.run --name mine` scores 36 questions against reference answers committed before the agent first ran. 10 references are official TPC-DS queries. All are computed by DuckDB, a different engine from the agent's |
| No row or result reached the model | `python -m analysis.egress <batch>` reads every request body saved in the logs and looks for data values |

## Run it in three commands

Python 3.11 or newer, and a network connection.

```
pip install -r requirements.txt
python -m agent setup
python -m agent demo
```

`setup` builds the lakehouse: 24 tables, 1.2 million rows, about 8 seconds. It downloads DuckDB's TPC-DS
generator extension the first time. `demo` needs no API key. It replays a recorded run, with the model's
replies taken from the recording and the SQL and checks run for real, prints the whole log, and checks that
the logged query still gives the logged result.

To ask your own question, put a free Groq key in `.env` (copy `.env.example`), then:

```
python -m agent ask "How many customers currently live in Tennessee?"
```

## What happens in a run

| Step | Who | What |
|---|---|---|
| 1 pick tables | model | Reads the question and the 24 table names. Picks tables, or says the lakehouse cannot answer |
| 2 look up | code | Fetches those tables' column names, types and counts from the catalog |
| 3 plan + SQL | model | With those columns in view, states a plan and writes one SELECT |
| 4 check | code | The engine plans the query in read-only mode. Then the text-value guard checks that every text value in the query exists in the data. A failure goes back to step 3 as a complaint, at most twice |
| 5 run | code | Runs the query in a separate process (20 second limit), then runs it again and compares |
| 6 answer | code | Formats the result. No model call: the model never sees a row or a result |

Every run writes one file, `runs/<batch>/<run id>.jsonl`, one JSON object per line: the input, the plan,
every model call with exactly what was sent and what came back, every tool call with its input and output,
every check, the final output, and the time and tokens. `python -m agent show <log>` prints it as text.

## Results

`python -m analysis.report` recomputes every number below from the logs (saved SQL in `analysis/`, run by
DataFusion) and writes `RESULTS.md`.

The same command, `python -m evals.run`, on one free Groq key with 4 parallel runs:

| Version | Reached the outcome | Wrong or needless refusal | Failed | Provider refusals (HTTP 429) |
|---|---|---|---|---|
| Phase 1 (tag `phase1`) | 19 of 36 | 3 | 14 | 135 |
| After the rate-limit fix (tag `fix-rate-limit`) | 26 of 36 | 10 | 0 | 0 |
| Final (tag `final`) | 30 of 36 | 6 | 0 | 0 |

One run is not enough to judge a change: the same question at temperature 0 was wrong in one batch and
right in the next. So each version was also run three times on a paid route to the same Groq-hosted model
(108 runs per version; the three runs are listed so the spread is visible):

| Version | Reached, three runs | Total | Model calls per question | Input tokens per question |
|---|---|---|---|---|
| Phase 1 steps | 27, 27, 28 | 82 of 108 | 1.87 | 2,063 |
| Bug 2 fixed: plan after the column lookup | 28, 26, 30 | 84 of 108 | 1.83 | 2,000 |
| Feature added: text-value guard (shipped) | 30, 32, 31 | 93 of 108 | 1.91 | 2,205 |
| For comparison: one model picking tools in a free loop, no guard | 17, 25, 22 | 64 of 108 | 4.35 | 4,533 |
| Experiment: stored values shown to the model (breaks the outcome sentence) | 31, 32, 32 | 95 of 108 | 1.89 | 2,276 |
| Shipped agent on the smaller gpt-oss-20b | 26, 23, 25 | 74 of 108 | 1.85 | 2,069 |

The loop has no guard and is told the row count of each query it tries, so its fair comparison is the row
above the guard: 64 against 84.

Shipped agent by kind of question, three runs: 18 of 18 correct refusals, 53 of 60 on questions written for
this project, 22 of 30 on official TPC-DS queries. The official queries are public and the model partly
recalls them, which is why the two kinds are reported apart.

The scorer is strict on purpose. Of the 15 misses of the shipped agent, 4 have the right numbers under
another label (q20 calls the empty category "No Category"; q30 once wrote "Store" for "store") and 3 come from
an ambiguous question in the set (q28, "by return date"). They are counted as misses; the scorer was not
loosened after seeing answers.

## Phase 2: what the logs showed

Bug 1, a crash. 14 of 36 Phase 1 runs failed, each on the sixth refusal of one model call. The first
hypothesis, that the retry did not wait as long as the provider asked, was killed by the logs
(`analysis/06`). The cause (`analysis/07`, and line by line for one run in `analysis/15`): in 94 of 135
waits another parallel run was let in during the wait and spent the refilled tokens. The control run, the
same Phase 1 code with one worker, was refused 79 times and failed 0 of 36. Fix: one shared token budget per key (`Budget` in
`agent/llm.py`); a request reserves its tokens before it is sent.

Bug 2, a retrieval that used what it had not retrieved. Phase 1 wrote the plan before any column was looked
up. Across the two Phase 1 batches, 30 of 59 plans named real columns they had never been sent, recited from
the public benchmark, and 59 names did not exist. The query writer followed those plans: a store's manager
where the item's was meant, rows counted where receipts were asked for. Fix: the plan is made after the
lookup, in the same step as the SQL. It fixed those questions and broke two date questions, because the
recited plan had been naming the right column; the total barely moved (82 to 84).

The feature the logs argued for, a guard the data needs. The model cannot see stored values, so it guesses
them: `'Married'` where the data stores `'M'`, `'Q4'` where it stores `'2000Q4'`. The engine reports no
error; the answer is an empty result that looks like a result. Across the two Phase 1 batches, 5 of 42
answered runs did this and 4 were wrong; after bug 2 was fixed it was 11 of 90, with 9 wrong. The guard
(`agent/literals.py`) checks each text value against the data locally. A difference in letter case it fixes
itself. Otherwise it tells the model only that its own value is absent, and if the model cannot fix it, it
shows the stored values to the user, never to the model.

A review of the finished code found two faults, both fixed before the final batches: the guard's first
repair rules could silently turn "Separated" into the stored `S` (single), and the error cleaner kept any
quoted text that was a substring of the query.

Each change is a git tag with its batches in `runs/`: `phase1`, `fix-rate-limit`, `fix-plan-order`,
`feature-text-value-guard`, `phase2`, `final`.

### Code versions quoted in the logs

Every run records the commit it ran on (`code` in its first line). Before publishing, the history was
rewritten once to mask the provider's account ids in old log lines. Dates and content are otherwise
unchanged, but five commit ids changed, so the ids in the logs map to today's history like this:

| In the logs | Now | Tag |
|---|---|---|
| `37e8bba` | `37e8bba` | `phase1` |
| `256b9e8` | `bfe1dd7` | `fix-rate-limit` |
| `5fd9d50` | `d3c02b2` | `fix-plan-order` |
| `87bba3d` | `6f102cb` | `feature-text-value-guard` |
| `8b05bad` | `8b205df` | `phase2` |
| `8d0a586` | `4f48605` | (the smaller-model batches) |
| `582127b` | `d163dec` | `final` |

A `+dirty` suffix means tracked files had uncommitted edits when the run started. In Phase 1 it is on every
run for the wrong reason (the stamp counted the run's own log file; fixed in `fix-rate-limit`).

## Privacy

- The model is sent: the prompt files in `agent/prompts`, the question as typed, catalog text, its own earlier
  output, and complaints written by code. `analysis/04` breaks the sent text down by origin.
- The logs keep everything, including SQL and results. With real data they would stay on the machine that
  holds the data. They are committed here because the data is a public synthetic benchmark and a reviewer
  should be able to read them. Provider organization ids were masked, in every commit.
- Never sent: rows, results, stored values, raw engine errors. In one Phase 1 run the engine quoted a store
  manager's name in an error; the log has it, the model was sent `'<hidden>'`.
- `python -m analysis.egress` finds nothing in any request of the shipped agent and does find the leaks in the
  batch that sends values on purpose (`RESULTS.md`, sections 13 and 14). `tests/test_privacy.py` plants leaks
  to prove the scan sees them.
- Limits: the question itself goes to the model. The paid route saw the same requests as Groq. The guard
  tells the model whether its own guess exists, at most twice per question. The scan matches exact values of
  3 characters or more.

## Tests

`python -m pytest` runs 25 tests: the scorer is checked by changing every reference answer by one cent, a row,
a column and the order; the token budget by eight threads asking at once; the guard and the privacy boundary
against the real data.

## Repository map

```
agent/workflow.py    the six steps (start here)
agent/llm.py         the one place a model is called; the shared token budget
agent/engine.py      read-only SQL in a separate process, result fingerprint
agent/literals.py    the text-value guard
agent/lake.py        builds the data and the catalog
agent/runlog.py      the run log and its text view
agent/loop.py        the free tool-picking loop, kept only for the comparison
evals/               36 questions, reference answers, scorer, batch runner
analysis/            SQL over the logs, privacy scan, RESULTS.md generator
runs/                the logs of every batch quoted above
```

## What is not built

- Column descriptions. The remaining wrong answers on official queries are misreadings no guard catches.
  A described catalog is the next step.
- Speed on a free key is set by the provider. The final batch used 107,293 tokens; at 8,000 a minute that
  needs about 12.4 minutes whatever the code does, and it took 12.6. Runs now wait in an orderly queue
  instead of failing, but they still wait. Only smaller requests would change that.
- The provider's automatic prompt cache gave no cache hits in a direct test, so nothing relies on it.
- I could not run on the e6data engine. As a weaker check, `python -m analysis.e6_dialect` converts the
  agent's queries with e6data's public sqlglot fork: 89 of 89 answered queries of the final batches convert.

## Coding assistant

I used Claude Code for most of the code and for running the experiments, a separate assistant session, which
never saw the agent, to write the questions and reference SQL, and another to review the finished work. What
it got wrong is listed in the design document.
