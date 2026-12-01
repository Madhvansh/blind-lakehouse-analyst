"""Privacy check on what was actually sent to the model.    python -m analysis.egress phase1

The claim: the model is sent the question, prompt files from this repository, and catalog text (names,
types, counts). It is never sent a row or a query result.

The check does not trust any "nothing leaked" flag. It reads the request bodies saved in the run logs and
looks at every part that my code built at run time (origin = catalog or validator). It reports:
  1. any text cell value from the lakehouse (3 or more characters with at least one letter, whole word,
     not itself a catalog name);
  2. any cell of that run's own query result (4 or more characters);
  3. in validator text: any number with a decimal point or 5 or more digits;
  4. in catalog text: any number that is not a count stored in catalog.json (rows, columns, distinct
     values), a percentage, or part of a type such as DECIMAL(7,2).
Rule 1 skips all-digit text cells ("192", a street number) because they collide with row counts; rule 4
covers numbers in catalog text instead. The first version of this scan had no such rule and reported 358
false findings, every one a street number matching part of a row count.
A value is not counted when the same request also carries it in text the user typed or the model itself
wrote earlier: repeating a value back to whoever supplied it reveals nothing. Parts with origin = user or
model are not scanned on their own for the same reason. The model can only repeat what it was sent, and
everything it is sent that the user did not type is scanned here.

Limits, stated plainly: this is an exact-match scan. It does not catch a value that was transformed
(rounded, split, translated), and cell values shorter than 3 characters are ignored because they
match everything ("M", "Y", "1").
"""
import re
import sys

import duckdb

from agent import config, runlog
from agent.lake import Catalog


def lake_text_values() -> set:
    catalog, con, values = Catalog(), duckdb.connect(), set()
    names = {n.lower() for n in catalog.names()}
    for table, info in catalog.tables.items():
        path = (config.LAKE / f"{table}.parquet").as_posix()
        for column in info["columns"]:
            if column["type"] == "VARCHAR":
                found = con.execute(f'SELECT DISTINCT "{column["name"]}" FROM read_parquet(\'{path}\')').fetchall()
                values.update(v.strip() for (v,) in found if v and len(v.strip()) >= 3)
    return {v for v in values if v.lower() not in names and any(ch.isalpha() for ch in v)}


def catalog_counts() -> set:
    """Every count the catalog file holds. Catalog text sent to the model may contain no other number."""
    counts = set()
    for info in Catalog().tables.values():
        counts.update({str(info["rows"]), str(len(info["columns"]))})
        counts.update(str(c["distinct"]) for c in info["columns"])
    return counts


def stray_numbers(catalog_text: str, counts: set) -> list:
    text = re.sub(r"\(\d+,\s*\d+\)|\d+(\.\d+)?%", " ", catalog_text)  # drop DECIMAL(7,2) and percentages
    return [n for n in re.findall(r"\d[\d,]*", text) if n.replace(",", "") not in counts]


def whole_word_hits(text: str, values) -> list:
    hits = []
    for value in values:
        start = text.find(value)
        while start != -1:
            before = text[start - 1] if start else " "
            after = text[start + len(value)] if start + len(value) < len(text) else " "
            if not (before.isalnum() or before == "_") and not (after.isalnum() or after == "_"):
                hits.append(value)
                break
            start = text.find(value, start + 1)
    return hits


def scan(batches: list) -> list:
    values, counts = lake_text_values(), catalog_counts()
    findings, seen = [], {}
    for batch in batches:
        for path in sorted((config.RUNS / batch).glob("*.jsonl")):
            if path.name == "results.jsonl":
                continue
            events = runlog.read(path)
            result_cells = {str(v) for e in events if e["kind"] == "final" for row in e.get("rows", []) for v in row
                            if v is not None and len(str(v)) >= 4}
            for e in events:
                if e["kind"] not in ("model_call", "model_error") or "request" not in e:
                    continue  # Phase 1 did not log the request of a failed call; later code does
                # What the user typed and what the model itself wrote earlier. Repeating those back is not a leak.
                known = " ".join(p["text"] for p in e["request"] if p["origin"] in ("user", "model")).lower()
                for part in e["request"]:
                    text, origin = part["text"], part["origin"]
                    where = f"{batch}/{path.name} seq {e['seq']} ({origin})"
                    if origin not in ("catalog", "validator"):
                        continue
                    if text not in seen:  # the same catalog text is sent in many runs: scan it once
                        seen[text] = whole_word_hits(text, values)
                    found = [("lakehouse text value", v) for v in seen[text]]
                    found += [("cell of this run's result", c) for c in whole_word_hits(text, result_cells)]
                    if origin == "validator":
                        found += [("number in validator text", n) for n in re.findall(r"\d+\.\d+|\d{5,}", text)]
                    else:
                        found += [("number in catalog text that is not a catalog count", n)
                                  for n in stray_numbers(text, counts)]
                    findings += [(where, kind, value) for kind, value in found if value.lower() not in known]
    return findings


if __name__ == "__main__":
    batches = sys.argv[1:]
    found = scan(batches)
    calls = sum(1 for b in batches for p in (config.RUNS / b).glob("*.jsonl") if p.name != "results.jsonl"
                for e in runlog.read(p) if e["kind"] == "model_call")
    print(f"scanned {calls} model requests in {batches}")
    for where, kind, value in found:
        print(f"  FOUND {kind}: {value!r} at {where}")
    print("CLEAN: no row or result value was sent" if not found else f"{len(found)} findings")
    sys.exit(1 if found else 0)
