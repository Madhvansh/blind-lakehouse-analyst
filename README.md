# An analyst that never sees the data

An agent that answers business questions about a 24-table retail lakehouse: the TPC-DS benchmark stored as
Parquet and queried with Apache DataFusion. Built for e6data's intern assessment "build an agent, then
improve it from its logs".

**Outcome, stated before the first run** (it is in `agent/config.py` in the first commit):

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

Python 3.11 or newer.

```
pip install -r requirements.txt
python -m agent setup
python -m agent demo
```

`setup` builds the lakehouse (24 tables, 1.2 million rows, about 8 seconds). `demo` needs no API key: it
replays a recorded run, with the model's replies taken from the recording and the SQL run for real, prints the
whole log and verifies the answer.

To ask your own question, put a free Groq key in `.env` (copy `.env.example`), then:

```
python -m agent ask "How many customers currently live in Tennessee?"
```

## What happens in a run

| Step | Who | What |
|---|---|---|
| 1 pick tables | model | Reads the question and the 24 table names. Picks tables, or says the lakehouse cannot answer |
| 2 look up | code | Fetches the column cards of those tables from the catalog: name, type, share empty, distinct count |
| 3 plan + SQL | model | With those columns in view, states a plan and writes one SELECT |
| 4 check | code | The engine plans the query in read-only mode. Then the text-value guard checks that every text value in the query exists in the data. A failure goes back to step 3 as a complaint, at most twice |
| 5 run | code | Runs the query in a separate process (20 second limit), then runs it again and compares |
| 6 answer | code | Formats the result. No model call: the model never sees a row or a result |

Every run writes one file, `runs/<run id>.jsonl`, one JSON object per line: the input, the plan, every model
call with exactly what was sent and what came back, every tool call with its input and output, every check,
the final output, and the time and tokens. `python -m agent show <log>` prints it as text.

## Results

Every number below is produced by `python -m analysis.report`, which runs saved SQL over the logs with
DataFusion and writes `RESULTS.md`.

The same command, `python -m evals.run`, on one free Groq key with 4 parallel runs:

| Version | Reached the outcome | Wrong or needless refusal | Failed | Provider refusals (HTTP 429) |
|---|---|---|---|---|
| Phase 1 (tag `phase1`) | 19 of 36 | 3 | 14 | 135 |
| After the rate-limit fix (tag `fix-rate-limit`) | 26 of 36 | 10 | 0 | 0 |
| Phase 2 (tag `phase2`) | 31 of 36 | 5 | 0 | 0 |

One run is not enough to judge a change: the same question at temperature 0 was wrong in one batch and
right in the next. So each version was also run three times on a paid route to the same Groq-hosted model
(108 runs per version):

| Version | Reached | Model calls per question | Input tokens per question |
|---|---|---|---|
| Phase 1 steps | 82 of 108 | 1.87 | 2,063 |
| Bug 2 fixed: plan after the column lookup | 84 of 108 | 1.83 | 2,000 |
| Feature added: text-value guard (shipped) | 90 of 108 | 1.92 | 2,161 |
| For comparison: one model picking tools in a free loop | 64 of 108 | 4.35 | 4,533 |
| Experiment: stored values shown to the model (breaks the outcome sentence) | 95 of 108 | 1.89 | 2,276 |

Shipped agent by kind of question, three runs: 18 of 18 correct refusals, 52 of 60 on questions written for
this project, 20 of 30 on official TPC-DS queries.

The scorer is strict on purpose. Of the 18 misses of the shipped agent, 5 have the right numbers in another
shape (q20 labels the empty category "No Category", q30 answers in one wide row or labels a channel "stores")
and 3 are my own ambiguous wording (q28, "by return date"). I report them as misses and did not loosen the
scorer after seeing the answers.

## Phase 2: what the logs showed

Bug 1, a crash. 14 of 36 Phase 1 runs failed after six refusals from the provider. The first hypothesis, that
the retry ignored the provider's wait hint, was killed by the logs (`analysis/06`): 47 of 50 first retries
waited longer than the 2 seconds the code waits without a hint. The cause (`analysis/07`): in 94 of 135 waits,
another parallel run was let in during the wait and spent the refilled tokens. Fix: one shared token budget
per key (`Budget` in `agent/llm.py`); a request reserves its tokens before it is sent.

Bug 2, a retrieval that used what it had not retrieved. Phase 1 wrote the plan before any column was looked
up. 30 of 59 plans named real columns they had never been sent, recited from the public benchmark, and 59
names did not exist. The query writer followed those plans: a store's manager where the item's was meant,
rows counted where receipts were asked for. Fix: the plan is made after the lookup, in the same step as the SQL.

The feature the logs argued for, a guard the data needs. The model cannot see stored values, so it guesses
them: `'Married'` where the data stores `'M'`, `'Q4'` where it stores `'2000Q4'`. The engine reports no
error; the answer is an empty result that looks like a result. In Phase 1, 5 of 42 answered runs did this and
4 were wrong; after bug 2 was fixed it was 11 of 90, with 9 wrong. The guard (`agent/literals.py`) checks each
text value against the data locally. It repairs the value when exactly one stored value fits, otherwise tells
the model only that its own value is absent, and if that fails shows the stored values to the user, never to
the model.

To see each change on its own: `git checkout phase1`, `fix-rate-limit`, `fix-plan-order`,
`feature-text-value-guard`, `phase2`. The batches of each are in `runs/`.

## Privacy

- The model is sent: the prompt files in `agent/prompts`, the question as typed, catalog text, its own earlier
  output, and complaints written by code. `analysis/04` breaks the sent text down by origin.
- The logs keep everything, including SQL and results. They stay on the machine that holds the data.
- Never sent: rows, results, stored values, raw engine errors. In one Phase 1 run the engine quoted a store
  manager's name in an error; the log has it, the model was sent `'<hidden>'`.
- `python -m analysis.egress` found nothing in any request of the shipped agent, and it does find the leaks in
  the batch that sends values on purpose (`RESULTS.md`, sections 13 and 14). `tests/test_privacy.py` plants
  leaks to prove the scan sees them.
- Limits: the question itself goes to the model. The guard tells the model whether its own guess exists, at
  most twice per question. The scan matches exact values only.

## Tests

`python -m pytest` runs 23 tests: the scorer is checked by changing every reference answer by one cent, a row,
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

- Column descriptions. The remaining wrong answers on official queries are misreadings no guard catches
  (dividing a unit price by quantity, q06). A described catalog is the next step.
- Speed on a free key is set by the provider. The final batch used 105,459 tokens; at 8,000 a minute that
  cannot take less than 12.2 minutes, and it took 12.4. Runs now wait in an orderly queue instead of failing,
  but they still wait. Only smaller requests would change that.
- The provider's automatic prompt cache gave no cache hits in a direct test, so nothing relies on it.

## Coding assistant

I used Claude Code for most of the code and for running the experiments, and a separate assistant session,
which never saw the agent, to write the questions and reference SQL. What it got wrong is listed in the
design document.
