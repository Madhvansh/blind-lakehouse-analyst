# The longer record

This is the README as it stood at commit `282c44f`, kept whole so that nothing is lost by the shorter
[README.md](README.md). The code is the same. Two sentences were corrected against the logs when the
README was shortened, and both are marked below with "(corrected)".

An agent that answers business questions about a 24-table retail dataset: the TPC-DS benchmark stored as
Parquet files and queried in place with Apache DataFusion, a small stand-in for a lakehouse. Built for
e6data's intern assessment "build an agent, then improve it from its logs".

**Outcome, written down before the first run** (it is in `agent/config.py` in the first commit):

> Given a plain-English question about a 24-table retail lakehouse, return the correct answer and the single
> read-only SQL query that produced it, or say the lakehouse cannot answer it, while the model is sent only
> the catalog (table names, column names, types and counts) and never a row or a query result.

The second round of Phase 2 changed one clause of that sentence, on evidence from the logs: the model may
also be sent a **context layer** (reviewed sentences on what tables and columns mean, and structure worked
out from the data), and it may never be sent a stored value, which the build now enforces. Both sentences
are in `agent/config.py`. The agent of the first sentence still runs: `python -m evals.run --context off`.

Each part of the sentence has its own check:

| Claim | How to check it |
|---|---|
| The answer came from the query shown | `python -m agent verify <log>` re-runs the logged SQL on the local data and compares a fingerprint of the result |
| The answer is correct | `python -m evals.run --name mine` scores questions against reference answers committed before the agent first ran on them. Four sets: the first 36, 40 more (`--set set2`), 30 held back (`--set sealed`) and 24 by a second writer (`--set writer2`). All were written by assistant sessions that could not see the agent, and all are computed by DuckDB, a different engine from the agent's |
| No row, stored value or result reached the model | `python -m analysis.egress <batch>` reads every request body saved in the logs and looks for data values. `python -m agent setup` refuses to build a context layer that contains one |

## Run it in three commands

Python 3.11 or newer, and a network connection.

```
pip install -r requirements.txt
python -m agent setup
python -m agent demo
```

`setup` builds the data (24 tables, 1.2 million rows) and then the context layer: it profiles the data, runs
the check of every reviewed sentence, and prints what it found. It downloads DuckDB's TPC-DS generator
extension the first time. `demo` needs no API key. It replays a recorded run, with the model's replies taken
from the recording and the SQL and checks run for real, prints the whole log, and checks that the logged
query still gives the logged result. The recorded question is the one the main bug was about: sale lines at
stores in California, where there is no store.

To ask your own question, put a free Groq key in `.env` (copy `.env.example`), then:

```
python -m agent ask "How many different products have we ever sold in our stores?"
```

## What happens in a run

| Step | Who | What |
|---|---|---|
| 1 pick tables | model | Reads the question and the 24 tables, each with one sentence on what a row of it is. Picks tables, or says the data cannot answer |
| 2 look up | code | Fetches those tables' columns from the context layer: type, share of empty values, where each column points, what it means, and the notes that apply to this set of tables |
| 3 plan + SQL | model | States a plan and writes one SELECT. If it names a table it was not given, that table is looked up and it is asked once more |
| 4 check | code | The engine plans the query in read-only mode. Then the guard looks up every text value of the query in the data and translates plain words to stored codes with a local code book. A failure goes back to step 3 as a complaint, at most twice |
| 5 run | code | Runs the query in a separate process (20 second limit), then runs it again and compares |
| 6 answer | code | Formats the result and adds notes for the user: a value no row has, rows left out by an empty join key, rows multiplied by a join, records counted as things. No model call |

Every run writes one file, `runs/<batch>/<run id>.jsonl`, one JSON object per line: the input, the plan,
every model call with exactly what was sent and what came back, every tool call with its input and output,
every check, the final output, and the time and tokens. `python -m agent show <log>` prints it as text.

## Results

`python -m analysis.report` recomputes every number below from the logs (saved SQL in `analysis/`, run by
DataFusion) and writes `RESULTS.md`. Runs that reached the outcome, three runs per version. The model is
gpt-oss-120b hosted by Groq; the default is the free tier, and the three-run batches used a paid route to
the same hosted model (OpenRouter pinned to Groq), because free keys allow about three batches a day.

| Questions | Phase 1 | Phase 2, first round | Phase 2, shipped | Shipped, context layer off |
|---|---|---|---|---|
| The first 36 | 82 of 108 | 93 of 108 | 94 of 108 | not run |
| 40 more, used to develop the second round | 71 of 120 | 80 of 120 | 101 of 120 | 84 of 120 |
| 30 held back, not read while the agent was changed | 51 of 90 | 57 of 90 | 72 of 90 | 63 of 90 |
| 24 by a second writer, run after everything was fixed | 52 of 72 | 53 of 72 | 63 of 72 | 55 of 72 |

How to read the table, and what it does not show:

- "Context layer off" is the same code with `--context off`. It has both bug fixes, the one extra lookup and
  the two rules in the writer's prompt (use AVG for an average; leave an empty value empty), so the
  difference to "shipped" is the context layer alone.
- The first set stopped separating versions: of the first round's 15 misses on it, 6 were right numbers
  under a label the agent had invented and 6 were questions that can be read two ways
  (`analysis/failure_labels.csv`). That is why the other sets were written.
- The 40 were developed against, so that row flatters the shipped agent.
- The 30 held-back questions were first run when the agent was frozen at commit `8f24c2c`. That attempt died
  on a fault in my own tooling after 17 of its 90 runs had answered (`runs/ledger_fault_r1..r3`, below).
  The only code that changed before the rerun is the spend ledger (`git diff 8f24c2c e94f4df`); I did not
  read the questions or those answers. Question by question, the context layer does better on 9 of the 30
  and worse on 5 (`RESULTS.md` section 28): a real gain, and a small one.
- The 30 share a writer with the 40, and some sentences of the context layer encode that writer's reading
  of a phrase. So a second writer (a different assistant model, shown the data and nothing else) wrote 24
  more, after the agent and its tests were final. One of them the shipped agent gets wrong in all three
  runs: the second writer meant October to December by "fourth quarter", and the model uses the calendar's
  own quarter column, which differs on 1 October. (corrected: this blamed a sentence of the context layer,
  but the same code with the layer off is also wrong in all three runs, `runs/writer2_ctxoff_r1..r3`)
- The scorer changed once, after the second set's first runs: a number the agent's engine cut off after 6
  decimals (0.269342 against 0.2693425179) had been scored wrong. `python -m evals.rescore` scored every
  saved batch again by the same rule; three verdicts changed, all on that one question. The label misses of
  the first set were not loosened.

What the context layer costs: on the 40, the shipped agent sends 3,603 input tokens per question against
3,311 with the layer off (9% more) and makes 1.93 model calls against 2.22 (13% fewer); on the held-back
30, 3,474 against 2,835 tokens and 1.98 against 2.06 calls. And it had to be written: about 80 sentences
and rules, and a code book of 7 vocabularies, for this schema.

**Does the model lean on having read this benchmark?** `evals/twin.py` renames all 24 tables and 425
columns and keeps the rows, the questions and the reference answers. Same code, the 40 questions, three
runs:

| | The benchmark's names | Renamed twin |
|---|---|---|
| Catalog only | 84 of 120 | 64 of 120 |
| With the context layer | 101 of 120 | 98 of 120 |

With names it has never read, the catalog-only agent loses 20 of its 84 runs; with the context layer it
loses 3 of 101. The layer says in words what the model otherwise recalls. The twin does not show what the
layer would cost to write for a schema nobody has documented.

Measured and not shipped: a vote over three answers compared by result fingerprint (33.7 to 35 of 40 for
three times the model calls), one model picking tools in a free loop (64 of 108 against 84), stored values
shown to the model (95 of 108 against 93, at the cost of the rule), the smaller gpt-oss-20b (74 of 108).

## Phase 2: what the logs showed

### Second round (the 40 new questions)

**The bug: a guard I built turned a right query into a wrong answer.** "How many sale lines at our stores in
California?" was answered 275,460. The right answer is 0: the only store is in Tennessee. The log
(`python -m analysis.round2 trail set2_final_r1 s35`) shows the model's first query was right
(`s_state = 'CA'`), the text-value guard rejected `'CA'` as "not in the data, use a different column", and
the model then removed the condition. The guard took every value that is not in the data for a spelling
mistake. Now a value is looked up, matched by letter case, translated by a reviewed code book, or let
through when the question itself names it; only a value that looks like the model's own guess is asked
about, once; and a query that runs with a value no row has says so in the answer (`agent/literals.py`).
With this fix alone (tag `fix-guard-absent`) the question is right in 3 of 3 runs, from 0 of 3.

**A second fault of the same kind: the privacy cleaner hid the engine's own words.** The engine said
`Invalid function 'date_diff'. Did you mean 'date_bin'?`. The model was sent `Did you mean '<hidden>'?`, so
it sent the same function again and the run failed after three tries. An error from planning a query has
read no data and cannot quote a cell: it now goes through whole, with the engine's own list of similar
functions. Errors from running a query are still cleaned. With this fix alone (tag `fix-blinded-errors`)
its two questions pass 5 of 6 runs, from 0 of 6.

Neither fix moves the total of the 40 beyond run-to-run noise (80, 78 and 81 of 120). What changes is which
runs fail: runs that end with no answer fall from 10 to 3.

**The feature the logs argued for: a context layer**, reviewed sentences on what tables and columns mean,
sent to the model with the columns. The other misses were about meaning: 1,800 item records counted as 900
products, a return matched to its sale by order number alone so that rows multiplied, a spend band the
model could not spell. The catalog has names and counts, and in Phase 1 the model filled the rest from
memory of the public benchmark.
- `agent/profile.py` finds row keys, relationships and history tables from the data. Graded against the
  benchmark kit's own list: 102 of 102 declared relationships, 5 more that are real and undeclared, 22 of
  24 row keys (a reviewed entry corrects the two).
- `context/notes.json` holds the sentences. 29 carry a query that setup runs; a sentence that is false on
  the data is left out. Two of mine were: the weekend flag is set on Friday and Saturday, and on 450
  calendar days, each the first of April, July or October, the quarter column still shows the earlier
  quarter.
- `context/codebook.json` turns the user's word into the stored code inside the guard. It never leaves
  the machine.
- `agent/checks.py` tells the user what the query did to rows. The two "check this" notes fire on 22
  answers of the earlier versions, all 22 wrong (`RESULTS.md` section 21: 6 and 16); those are the failures
  they were built from. On answers they were not built from (the earlier versions on the held-back
  questions) they fire 6 times, all 6 wrong. (corrected: this said 15)

**Two faults in my own tooling, found while measuring.** Two batches started in one folder rewrote the spend
ledger in the same instant and every later run died (`runs/ledger_fault_r1..r3`). The lock was a thread
lock; these were two processes. Each process now writes a ledger file of its own; a first fix failed its
own test. And in a fresh clone three tests failed where all passed on my machine: the parser library there
was the published one, a field has another name, and the notes about rows had silently vanished. Fixed, and
the library is now pinned in `requirements.txt`.

**After an independent review of the finished work** (a separate assistant session acting as a grader): the
guard only read `column = 'text'` with lower-case names. Upper-case names, operands in reverse order and a
column inside `lower()` passed unchecked. All three are closed. They are in no log, and every measured run
of the shipped agent replays to the same query and result on the final code
(`python -m evals.replay_batch`, 318 of 318).

### First round (the first 36 questions)

A crash: 14 of 36 Phase 1 runs failed on one free key because parallel runs spent each other's rate-limit
refill (94 of 135 waits). Fix: one shared token budget (`Budget` in `agent/llm.py`). A retrieval fault: the
plan was written before any column was looked up, and 30 of 59 plans named columns recited from the public
benchmark. Fix: plan after the lookup. And the first text-value guard, whose defect is the bug above.

### Which code each batch ran on

Each change is a git tag with its batches in `runs/`: `phase1`, `fix-rate-limit`, `fix-plan-order`,
`feature-text-value-guard`, `phase2`, `final`, then `fix-blinded-errors`, `fix-guard-absent`,
`feature-context-layer`, `round2`, `round2-shipped` and `shipped`. Every run records the commit it ran on
in its first line; `RESULTS.md` section 30 lists it for every batch of the second round. In short: the
first two question sets at `round2`; the held-back set and two of three twin runs at `round2-shipped`
(the first twin runs two commits earlier, one of them while a note's wording was being edited); the second
writer's set at the head. Between those commits nothing that is sent to the model changes except the
guard's three late gaps, which the replay above covers.

Before the first publication the history was rewritten once to mask the provider's account ids in old log
lines, so five commit ids of the first round changed:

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
`evals/other_checkout.py` is how an older tag was measured on a newer question set.

## Privacy

- The model is sent: the prompt files in `agent/prompts`; the question as typed; table and column names and
  types; counts worked out from the data (rows, share of empty values, distinct values, how many records
  describe how many things); which column points at which table; reviewed sentences, a few of which state a
  fact learned from the data; its own earlier output; and complaints written by code. A complaint can carry
  a cleaned error from running a query and, once per question, the fact that a value the model wrote is not
  in a column. `analysis/04` breaks the sent text down by origin.
- The logs keep everything, including SQL and results. With real data they would stay on the machine that
  holds the data. They are committed here because the data is a public synthetic benchmark and a reviewer
  should be able to read them.
- Never sent: rows, results, stored values, the raw text of run-time errors.
- Two checks. `python -m analysis.egress` finds nothing in any request of the shipped agent and does find
  the leaks in the batch that sends values on purpose (`RESULTS.md`, sections 13, 14 and 25). And setup
  refuses a context layer in which a sentence contains a stored value; it refused five of mine ("business",
  "personal", "second", "tables" and "country" are stored values here).
- Limits: the question itself goes to the model. The scan matches exact values of 3 characters or more, so
  one- and two-letter codes are below it; those live in the code book, which is read only inside the guard.

## Tests

`python -m pytest` runs 45 tests. The scorer is checked by changing every reference answer by one cent, a
row, a column and the order. The token budget by eight threads asking at once, the spend ledger by four
processes writing at once. The guard and the privacy boundary against the real data, with planted leaks.
The context layer by planting a false sentence, which setup must drop, and a sentence with a stored value,
which setup must refuse. `RESULTS.md` regenerates byte for byte in a fresh clone.

## Repository map

```
agent/workflow.py    the steps (start here)
agent/llm.py         the one place a model is called; the shared token budget; the spend ledger
agent/engine.py      read-only SQL in a separate process, result fingerprint
agent/literals.py    the text-value guard and the code book
agent/context.py     builds and serves the context layer
agent/profile.py     finds keys, relationships and history tables from the data
agent/checks.py      what a query did to rows, told to the user
agent/privacy.py     which words are stored values
agent/lake.py        builds the data and the catalog
agent/runlog.py      the run log and its text view
agent/loop.py        the free tool-picking loop, kept only for the comparison
context/             reviewed sentences, the local code book, the kit's declared keys (for grading)
evals/               four question sets, reference answers, scorer, batch runner, replay, the renamed twin
analysis/            SQL over the logs, privacy scan, RESULTS.md generator, the misses I named
runs/                the logs of every batch quoted above
```

## What is not built

- Two questions that end "by return date" or "by sale date" are answered per date in every run. A prompt
  rule did not change that, so the rule was removed and they are counted as misses.
- A sentence of the context layer can mislead, and it can encode one reading of a phrase where another is
  meant ("current price", "fourth quarter"). The choice belongs to whoever owns the data; here it was mine.
- A person still has to review what profiling finds: with one warehouse in this snapshot two columns
  already identify an inventory row, and the declared key has three.
- The token budget is shared by the threads of one process. Two batches on one free key would bring the
  Phase 1 failure back; run one batch per key. Free keys also have a daily token cap.
- I could not run on the e6data engine.

## Coding assistant

I used Claude Code for most of the code and for running the experiments, separate assistant sessions, which
never saw the agent, to write the questions and reference SQL, and other sessions to audit and review the
result. What it got wrong is listed in the design document.
