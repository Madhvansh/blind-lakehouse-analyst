# The longer record

This is the README as it stood before the final code was measured, kept whole as the record of all three
rounds: what was tried, what was measured and not shipped, which commit each batch ran on, and the
repository map. One thing in it is out of date. Where it says the final code was run on 19 or 21 of the
130 questions, that has changed: the final code has since been run on all 130, three runs each
(`RESULTS.md` section 37b, and the results table in [README.md](README.md)). Those places are marked
"[since measured]". Nothing else was changed.

---

# An analyst that never sees the data

An agent that answers business questions about a 24-table retail dataset: the TPC-DS benchmark stored as
Parquet files and queried in place with Apache DataFusion, a small stand-in for a lakehouse. Built for
e6data's intern assessment "build an agent, then improve it from its logs".

**Outcome, written down before the first run** (it is in `agent/config.py` in the first commit):

> Given a plain-English question about a 24-table retail lakehouse, return the correct answer and the single
> read-only SQL query that produced it, or say the lakehouse cannot answer it, while the model is sent only
> the catalog (table names, column names, types and counts) and never a row or a query result.

Phase 2 changed one clause of that sentence, on evidence from the logs: the model may also be sent a
**context layer** (reviewed sentences on what tables and columns mean, and structure worked out from the
data), and it may never be sent a stored value, which the build now enforces. Both sentences are in
`agent/config.py`. The agent of the first sentence still runs: `python -m evals.run --context off`.

Each part of the sentence has its own check:

| Claim | How to check it |
|---|---|
| The answer came from the query shown | `python -m agent verify <log>` re-runs the logged SQL on the local data and compares a fingerprint of the result |
| The answer is correct | `python -m evals.run --name mine` scores questions against reference answers committed before the agent first ran on them. Four sets: the first 36, 40 more (`--set set2`), 30 held back (`--set sealed`) and 24 by a second writer (`--set writer2`). All were written by assistant sessions that could not see the agent, and all are computed by DuckDB, a different engine from the agent's |
| No row, stored value or result reached the model | `python -m analysis.egress <batch>` reads every request body saved in the logs and looks for data values. `python -m agent setup` refuses to build a context layer or a memory that contains one |

## Run it in three commands

Python 3.11 or newer, and a network connection.

```
pip install -r requirements.txt
python -m agent setup
python -m agent demo
```

`setup` builds the data (24 tables, 1.2 million rows), then the context layer (it profiles the data, runs
the check of every reviewed sentence and prints what it found), then a memory of accepted queries from the
logs in `runs/` (an experiment that is off by default, see Results). It downloads DuckDB's TPC-DS generator extension the first time. `demo` needs no API key.
It replays a recorded run, with the model's replies taken from the recording and the SQL and checks run for
real, prints the whole log, and checks that the logged query still gives the logged result. The recorded
question is the one the first Phase 2 bug was about: sale lines at stores in California, where there is no
store.

To ask your own question, put a free Groq key in `.env` (copy `.env.example`), then:

```
python -m agent ask "In November 1999, which brands of items managed by manager number 28 sold most in our stores?"
```

The log of that run shows the round 3 check at work: the model first says no table can answer, is shown every
column name, and then finds `item.i_manager_id`.

## What happens in a run

| Step | Who | What |
|---|---|---|
| 1 pick tables | model | Reads the question and the 24 tables, each with one sentence on what a row of it is. Picks tables, or says the data cannot answer. That refusal stands only after the model has been shown every column name (third round, below) |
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
DataFusion, and small scripts) and writes `RESULTS.md`. Runs that reached the outcome, three runs per
version. The model is gpt-oss-120b hosted by Groq; the default is the free tier, and the three-run batches
used a paid route to the same hosted model (OpenRouter pinned to Groq), because free keys allow about three
batches a day.

| Questions | Phase 1 | Phase 2, round 1 | Round 2 | Round 3, first fix (not the code here) | Round 2 with the context layer off |
|---|---|---|---|---|---|
| The first 36 | 82 of 108 | 93 | 94 | 97 | not run |
| 40 more, used to develop rounds 2 and 3 | 71 of 120 | 80 | 101 | 107 | 84 |
| 30 held back, never read | 51 of 90 | 57 | 72 | 76 | 63 |
| 24 by a second writer | 52 of 72 | 53 | 63 | 62 | 55 |

How to read the table, and what it does not show:

- Round 3's column is the first version of its fix (commit `df4aa04`, tag `round3-first-fix`). It is NOT the
  code in this repository. The first fix went in together with a hint in the table prompt and two rules for
  the writer, and the three were not measured apart. Its own logs showed a cost, the hint was removed and
  the check reworded, and that final code had been run on 19 of the 130 questions only [since measured on all 130] (21 with a later
  batch of 6): my paid budget had ended. See "Third round" below.
- On the two sets round 3 was not developed on, its gain is inside the noise: 76 against 74 and 62 against
  63 for the round 2 code run the same day (`RESULTS.md` section 35). What it changed is the kind of miss:
  needless refusals went from 13 to 0, two of them into wrong answers. Its price: input tokens per
  question rose by 11 to 38% and model calls per question from about 1.9 to 2.1.
- Run again on 3 Dec with no change, the round 2 code scored 100, 74 and 63 on the last three sets. So a
  difference of two or three runs between versions is noise.
- "Context layer off" is the round 2 code with `--context off`. It has both round 2 bug fixes, the one
  extra lookup and two rules in the writer's prompt, so its difference to round 2 is the context layer alone.
- The first set stopped separating versions after round 1: of that round's 15 misses on it, 6 were right
  numbers under a label the agent had invented and 6 were questions that can be read two ways
  (`analysis/failure_labels.csv`). That is why the other sets were written.
- The 40 were developed against in rounds 2 and 3, so that row flatters the agent. In round 3 I also read
  the misses of the second writer's 24. The 30 held-back questions I have never read.
- The 30 were first run when the agent was frozen at commit `8f24c2c`. That attempt died on a fault in my
  own tooling after 17 of its 90 runs had answered (`runs/ledger_fault_r1..r3`). The only code that changed
  before the rerun is the spend ledger (`git diff 8f24c2c e94f4df`).
- One of the second writer's questions no version since round 1 gets right: that writer meant October to
  December by "fourth quarter", and the model uses the calendar's own quarter column, which differs on
  1 October. My sentence on that column tells it to; with the sentence removed it does the same.
- The scorer changed once, after the second set's first runs: a number the agent's engine cut off after 6
  decimals (0.269342 against 0.2693425179) had been scored wrong. `python -m evals.rescore` scored every
  saved batch again by the same rule; three verdicts changed, all on that one question.

**Does the model lean on having read this benchmark?** `evals/twin.py` renames all 24 tables and 425
columns and keeps the rows, the questions and the reference answers. Round 2 code, the 40 questions:

| | The benchmark's names | Renamed twin |
|---|---|---|
| Catalog only | 84 of 120 | 64 of 120 |
| With the context layer | 101 of 120 | 98 of 120 |

**How much of the context layer needs an author?** e6data's public AI Engineer job posting (the full-time role, not the intern notice) asks for services
that "collect, profile, describe and index customer data sources without human prompting". My layer is two
things: structure that profiling finds on its own, and about 80 sentences and rules that I wrote. `--context profile` removes every sentence, every
note and the code book, and keeps two row keys a person corrected (`RESULTS.md` section 38):

| | Catalog only | Profiling only, nothing a person wrote | The full layer (round 2, run on 3 Dec) |
|---|---|---|---|
| The 40 | 84 of 120 | 90 | 100 |
| 30 held back | 63 of 90 | 67 | 74 |
| 24 by a second writer | 55 of 72 | 60 | 63 |

Of the 35 runs the full layer gains on these three sets, 15 come without an author. In round 3 the profiler
also learned to find arithmetic between number columns (`profile.find_arithmetic`): one column equals
another, or the product or the sum of two others, on every row where the columns are filled. It finds 33
such facts in 7 tables, among them all 11 arithmetic sentences I had written by hand, each looked up as a
formula on every table it is about (section 41), and that one column name means two things: in store sales
the discount column equals the coupon, in catalog and web sales it is list price minus charged price. Its
first version found 26 and missed five true sums; a review of the finished work found why (below). It is
built and checked on the data, not yet measured on the questions, so it is off by default:
`python -m evals.run --arithmetic on`.

**The same question twice (built, tested, off by default).** `python -m agent learn` (part of `setup`) reads
the logs and keeps one query per question whose answer the scorer accepted: 59 from 228 runs. With
`--memory on`, such a question asked again, character for character, runs its accepted query on today's
data with no model call. The 40 asked again: 33 answered that way in a median of 90 milliseconds; the whole
pass made 14 model calls where a normal pass makes about 77 (section 42). Those 33 are right by
construction: they are the queries the scorer had accepted. It is off because the brief asks for one
feature the logs argue for, and no log argued for this one: questions repeat in my batches only because I
ran each three times. `python -m agent accept <log>` adds a run of your own.

Measured and not shipped:

| Idea | Result |
|---|---|
| Accepted queries from the agent's own logs sent as examples for new questions (`--memory examples`), found by the tables a question touches | 95, 74, 60 against 100, 74, 63 on the same day. No gain; the three runs of a question agree more, right or wrong (section 39) |
| The same on the profiling-only agent, with examples from its own accepted runs | 93, 65, 62 against 90, 67, 60. No gain |
| A vote over three answers, compared by value on this machine | 36 of 40 on the batches of 2 Dec, 33 of 40 on the same code on 3 Dec, against 33.7 and 33.3 for one answer. The gain did not repeat (section 40) |
| Three differently informed writers voting (layer on, layer off, with examples) | No better than one writer three times (section 40b) |
| One model picking tools in a free loop | 64 of 108 against 84 |
| Stored values shown to the model | 95 of 108 against 93, at the cost of the rule |
| The smaller gpt-oss-20b | 74 of 108 |

## Phase 2: what the logs showed

Phase 2 was done three times. Each round starts from the logs of the version before it.

### Third round (the round 2 agent's own logs)

**The bug: my context layer made the agent refuse questions it could answer.** For this round the round 2
logs were read again with fresh eyes, counting refusals instead of totals. The round 2 agent refused 13 runs
it could have answered, and all 13 refusals
were made at step 1, which picks tables and has seen no column. No version before the context layer ever
refused needlessly there: 0 of 15 (`RESULTS.md` section 33). Question q07 asks for the brands of items
whose manager is number 28. Before the layer the model wrote `i.i_manager_id = 28` and was right in 3 of 3
runs. After it: "No table in the list contains a manager identifier", 3 of 3 runs
(`python -m analysis.round2 trail set1_round2_r1 q07`). The item line of my table list reads "Products,
each with its brand, manufacturer, category, class, color, size, units and price". A true sentence had been
read as a complete one. The gains of the layer were larger than this cost, so no total showed it.

The fix: a refusal at step 1 stands only after the model has been shown every column name
(`Catalog.column_index`, the check `refusal_made_with_every_column_in_view` in `agent/workflow.py`). Three
runs on all four sets, together with the hint and the two rules named above: needless refusals 13 to 0 (two
of them became wrong answers), and the totals of the table above.

**The logs of the fix showed its price.** 6 runs now answered a question the lakehouse
cannot answer. "How many people visited our website" was refused, correctly; shown the column names, the
model counted rows of the page table as visits and answered 0 (`trail set1_r3_r1 q31`). "How many days until
an order reached the customer's door" was answered with the ship date (`trail set2_r3_r1 s39`). The first
came from my check, which said "if some column could hold what the question asks for"; the second from a
hint I had added to the table prompt. In round 2 I had written the lesson down in a code comment: a check
that pushes the model can turn right into wrong. It was repeated. The hint is removed, and the check now asks
for the very thing that was said to be missing. That code was run on 19 questions where the check is most
likely to act (14 that must be refused, 5 that used to be refused needlessly), three passes on the free tier: 54 of 57. All 42 runs of the 14 unanswerable questions are refused; four of the five others are right in 12 of 12 runs, and the fifth is now answered, wrongly, for another reason (a join that drops sales with no store). After one more word was changed (see Privacy), one more pass: 18 of 19, with all 14 unanswerable questions refused (sections 37 and 37a).
On the other 111 questions the final code had not been run [since measured: section 37b].

Fixes I rejected. Adding "manager" to the item sentence: the next unmentioned column fails the same way.
Showing every column name on every question: about 2,000 more tokens each time; the check spends them only
when the model refuses, about one question in seven. Taking the right to refuse away from step 1: the
writer is the step that invents stand-ins.

Two rules for the writer also came from counted misses on the 40: this engine drops the fraction when it
divides two whole numbers (a return rate of 0 where 5.05 was right, s21), and a conditional count needs
ELSE 0 (s06, s11). On the 40, where these rules came from, the questions whose three runs disagree fell from
8 to 2 (section 40).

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
functions. Errors from running a query are still cleaned.

Neither fix moves the total of the 40 beyond run-to-run noise (80, 78 and 81 of 120). What changes is which
runs fail: runs that end with no answer fall from 10 to 3.

**The feature the logs argued for: a context layer**, reviewed sentences on what tables and columns mean,
sent to the model with the columns. The other misses were about meaning: 1,800 item records counted as 900
products, a return matched to its sale by order number alone so that rows multiplied, a spend band the
model could not spell.
- `agent/profile.py` finds row keys, relationships and history tables from the data. Graded against the
  benchmark kit's own list: 102 of 102 declared relationships, 5 more that are real and undeclared, 22 of
  24 row keys (a reviewed entry corrects the two).
- `context/notes.json` holds the sentences. 29 carry a query that setup runs; a sentence that is false on
  the data is left out. Two of mine were: the weekend flag is set on Friday and Saturday, and on 450
  calendar days the quarter column still shows the earlier quarter.
- `context/codebook.json` turns the user's word into the stored code inside the guard. It never leaves
  the machine.
- `agent/checks.py` tells the user what the query did to rows.

**Two faults in my own tooling, found while measuring.** Two batches started in one folder rewrote the spend
ledger in the same instant and every later run died (`runs/ledger_fault_r1..r3`). The lock was a thread
lock; these were two processes. Each process now writes a ledger file of its own. And in a fresh clone
three tests failed where all passed on my machine: the parser library there was the published one. It is
now pinned in `requirements.txt`. A third fault of this kind in round 3: the spend ledger lived inside the
checkout, I measured in two checkouts at once, each stayed under the cap, and together they went 0.27 USD
over it. The ledger now lives in one folder per machine (`spend_dir` in `agent/llm.py`), with a test. And
the token budget let any request in that fitted: the log of one free-tier run (`runs/set2_check_r1`, s12)
shows a request of 4,989 tokens waiting 3.5 minutes while the other worker's smaller requests took each
refill. Requests are now let in in the order they arrived; the test for it fails on the old code, and in a
live batch of six questions on one key 9 requests waited their turn (section 45; not a controlled
comparison). A request refused by the provider still goes to the back of the line.

### First round (the first 36 questions)

A crash: 14 of 36 Phase 1 runs failed on one free key because parallel runs spent each other's rate-limit
refill (94 of 135 waits). Fix: one shared token budget (`Budget` in `agent/llm.py`). A retrieval fault: the
plan was written before any column was looked up, and 30 of 59 plans named columns recited from the public
benchmark. Fix: plan after the lookup. And the first text-value guard, whose defect is the round 2 bug.

### Which code each batch ran on

Each change is a git tag with its batches in `runs/`: `phase1`, `fix-rate-limit`, `fix-plan-order`,
`feature-text-value-guard`, `phase2`, `final`, then `fix-blinded-errors`, `fix-guard-absent`,
`feature-context-layer`, `round2`, `round2-shipped` and `shipped`, then `round3-first-fix` and `round3`.
Every run records the commit it ran on in its first line; `RESULTS.md` sections 30 and 44 list it for every
batch of rounds 2 and 3. The 318 measured runs of round 2 replayed to the same query and result on the
round 2 code (tag `shipped`); the writer's prompt has two more rules since, so that replay is made at that
tag. The runs of the final wording replay on the final code (section 31). The demo recording was made at
commit `66f85e7`; nothing that is sent to the model has changed since.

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
- The memory of accepted queries is off in the shipped agent. In the examples experiment every quoted value
  became `'?'`, every long number `?`, and every stored value in a question `<value>` before a query was
  sent again; the scan still found years inside names the model had made up (`total_2001`), and they are
  masked now.
- Two checks. `python -m analysis.egress` reads every saved request and searches the text my code builds at
  run time (catalog text, context text, complaints, memory text) for stored values. It finds nothing in
  the requests of rounds 1 and 2 and does find the leaks in the batch that sends values on purpose
  (`RESULTS.md`, sections 13, 14 and 25). It matches words, not meaning. In round 3 it flagged the
  instruction of the new refusal check in 84 requests: it said "reply with the tables to look up", and
  "tables" is a stored value in this data (section 43). The word is mine and not a cell. The prompt files
  in `agent/prompts` contain it too (and "business", "First", "Read", which are stored values as well):
  they are fixed text of this repository and the scan leaves them out. I reworded the instruction so that
  the count stays at zero for everything outside the prompt files, and a test now reads the fixed texts
  that `agent/workflow.py`, the guard and the memory can send. The second check: setup refuses a context
  layer in which a sentence contains a stored value; it refused five of mine. The header I wrote for the
  examples experiment held two more ("tables", "Each") and was sent in that experiment's first batches
  before a test caught it (section 43b); the memory build refuses such a header now.
- Limits: the question itself goes to the model. The scan matches exact values of 3 characters or more, so
  one- and two-letter codes are below it; those live in the code book, which is read only inside the guard.

## Tests

`python -m pytest` runs 57 tests. The scorer is checked by changing every reference answer by one cent, a
row, a column and the order. The token budget by eight threads asking at once and by a small request that arrives after a large one,
the spend ledger by four processes writing at once. The guard and the privacy boundary against the real data, with planted leaks.
The context layer by planting a false sentence, which setup must drop, and a sentence with a stored value,
which setup must refuse. The memory by an empty recording that makes any model call fail the run (the same
question again must be answered without one), by hiding a question's own accepted query when it is
measured, by planting a query with a stored value, which the build must leave out, and by two questions that
differ by one sign, which must not count as the same. The arithmetic search by a made-up table with two true
facts and two look-alikes. The fixed texts that the workflow, the guard and the memory can send are read for
stored values (the prompt files are not: see Privacy).

## Repository map

```
agent/workflow.py    the steps (start here)
agent/llm.py         the one place a model is called; the shared token budget; the spend ledger
agent/engine.py      read-only SQL in a separate process, result fingerprint
agent/literals.py    the text-value guard and the code book
agent/context.py     builds and serves the context layer
agent/profile.py     finds keys, relationships, history tables and arithmetic from the data
agent/memory.py      accepted queries from the agent's own logs
agent/checks.py      what a query did to rows, told to the user
agent/privacy.py     which words are stored values
agent/lake.py        builds the data and the catalog
agent/runlog.py      the run log and its text view
agent/loop.py        the free tool-picking loop, kept only for the comparison
context/             reviewed sentences, the local code book, the kit's declared keys (for grading)
memory/              which batches count as accepted answers
evals/               four question sets, reference answers, scorer, batch runner, replay, the renamed twin
analysis/            SQL over the logs, privacy scan, RESULTS.md generator, the misses I named
runs/                the logs of every batch quoted above
```

## What is not built

- The code in this repository had been run on 21 of the 130 questions [since measured on all 130]. The three-run numbers of round 3
  belong to its first fix.
- The arithmetic that profiling finds is not measured on the questions and is off by default. So is the
  memory.
- Two questions that end "by return date" or "by sale date" are answered per date in every run. A prompt
  rule did not change that, so the rule was removed and they are counted as misses.
- A sentence of the context layer can mislead, and it can encode one reading of a phrase where another is
  meant ("current price", "fourth quarter"). The choice belongs to whoever owns the data; here it was mine.
- A person still has to review what profiling finds: with one warehouse in this snapshot two columns
  already identify an inventory row, and the declared key has three.
- The token budget is shared by the threads of one process. Two batches on one free key would bring the
  Phase 1 failure back; run one batch per key. Free keys also have a daily token cap.
- I could not run on the e6data engine.

## How I worked with a coding assistant

I used Claude Code for most of the code and for running the experiments. I did not let one session judge
its own work. Separate assistant sessions, which never saw the agent, wrote the questions and the reference
SQL; other sessions reviewed the finished work as a skeptical grader; and for round 3 a fresh session was
told to distrust the summary of round 2 and read the logs again.

Round 3 itself, in the night before the deadline, was the assistant's work under my instructions: it read
the logs, found the refusal bug, fixed it twice and ran about 1,750 runs in two hours. A second assistant
session then reviewed that work as a grader and found eight faults. Among them: the headline column was not
the code in the repository; the gain on unseen questions was inside the noise; the memory took two
questions that differ by a sign for one; the profiler never tested five true sums; and the privacy
paragraph claimed more than the test covered. Each is corrected or stated plainly above. My part in round
3 was the direction, and checking the three log trails it rests on, line by line, before submitting:
`python -m analysis.round2 trail set1_round2_r1 q07`, `... trail set1_r3_r1 q31` and `... trail set2_r3_r1 s39`.

The calls that changed the result were mine:

| My call | What came of it |
|---|---|
| "Reproducible is not correct." A query that repeats its own answer proves nothing | The outcome sentence says correct, and reference answers were fixed before any run |
| No value to the model, and the claim checked on the real requests, not on a log flag | `analysis/egress.py`; it later caught the assistant's own text twice |
| The rate-limit crash is not a story worth telling. Get questions the agent has never seen | Rounds 2 and 3: the California bug, and every result on held-back questions |
| Meaning may reach the model. Data may not | The context layer, with a build that refuses a stored value |
| Do not drop an idea because it is hard to defend. Measure it | The loop, the vote, the examples, the profiling-only agent: each has a number above |
| Round 3: stop trusting the earlier summary; red-team the shipped agent with fresh eyes | The refusal bug, which the shipped feature had caused and its own gains had hidden |
| Round 3: read e6data's AI Engineer job posting again and build from what it asks for | Its first line asks for a context layer made "without human prompting": the profiling-only measurement, and the arithmetic the profiler now finds |
| Write down everything that did not work | The table "Measured and not shipped" |

What the assistant got wrong, each caught by a measurement, a log line or a test: its first outcome sentence
could not fail; its first privacy claim was "proven" by its own log; it called the rate-limit crash the main
finding; its guard turned a right query wrong and its error cleaner hid the engine's hints; two of its
"reviewed" sentences were false on the data; its first ledger fix failed its own test; it called a question
set "sealed" that had been started once before; its context layer made the agent refuse questions it had
answered before; its first fix for that made the agent answer questions it should refuse; it reported a
vote gain that did not repeat the next day; its own fixed text contained stored values; its memory treated
two different questions as the same; its profiler missed five true sums; it wrote up a check on 19
questions as if it covered every question the change could touch; and it overspent the budget I had set.
