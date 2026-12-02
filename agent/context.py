"""The context layer: what the catalog's names and counts do not say.

The catalog tells the model that store_sales has a column ss_sold_date_sk. It does not say that this column
points at the calendar table, that 4.5% of sales have no date at all, that a receipt has several rows, or
that the item table holds two rows for one product. In Phase 1 the model filled that gap from its memory
of the public benchmark. A customer's lakehouse is in no model's memory.

Built once by `python -m agent setup`, on this machine, from two sources:
  1. structure discovered from the data (agent/profile.py): row keys, relationships, history tables
  2. reviewed sentences (context/notes.json): what a table or a column means. A sentence that makes a claim
     carries a query, and the build runs it. A sentence whose claim is false on this data is left out.
The build refuses to finish if any sentence that could be sent to the model contains a stored value.

What may be sent to the model from here: table and column names, counts, and reviewed sentences.
"""
import json
import re

from . import config, privacy, profile

NOTES = config.ROOT / "context" / "notes.json"
CODEBOOK = config.ROOT / "context" / "codebook.json"   # plain words for stored codes: local only, never sent
BUILT = config.LAKE / "context.json"
LEGEND = ("How to read the column lines. 'a -> T.k' says column a points at key k of table T: join on exactly that "
          "pair. Columns ending in {key} are internal keys for joining; when a question asks to show an ID, show the "
          "{id} column of the table the key points at. 'coded' says the column stores short codes or fixed "
          "spellings. You do not need to know them: compare the column with = or IN and the plain words the "
          "question uses (a state by its full name, yes or no for a flag, a band such as 'more than 10000'), and "
          "the words are translated to the stored codes on our side after you answer. Never decline a question "
          "because a code is unknown, and do not guess a code.")


def _holds(con, sql) -> bool:
    if not sql:
        return True
    try:
        return con.execute(sql).fetchone()[0] == 0
    except Exception:  # a check that cannot run proves nothing: treat the sentence as unproven
        return False


def build(con, tables: dict) -> dict:
    """Profile the data, run the check of every reviewed sentence, write lake/context.json."""
    notes = json.loads(NOTES.read_text(encoding="utf-8"))
    found = profile.profile(con, tables)
    graded = profile.grade(found) if profile.DECLARED.exists() else None
    for table, review in notes["row_keys_reviewed"].items():  # a person's correction of what profiling chose
        found["keys"][table] = [review["key"]] + [k for k in found["keys"][table] if k != review["key"]]
    if notes["row_keys_reviewed"]:  # relationships between row keys depend on the corrected keys
        found["relationships"] = profile.find_relationships(con, tables, found["keys"])
        found["arithmetic"] = profile.find_arithmetic(con, tables, found["keys"], found["relationships"])

    dropped, table_says, column_says = [], {}, {}
    for table, entry in notes["tables"].items():
        if table in tables and _holds(con, entry["check"]):
            table_says[table] = entry["says"]
        elif table in tables:
            dropped.append({"where": table, "says": entry["says"]})
    for table, info in tables.items():
        names = [c["name"] for c in info["columns"]]
        for name in names:
            prefix = name.split("_")[0]
            credit = next((n for n in names if n.endswith("_credit")), "0")
            for rule in notes["column_rules"]:
                if (not name.endswith(rule["ends_with"]) or name.endswith(rule.get("not_ends_with", "\0"))
                        or table not in rule.get("tables", [table])):
                    continue
                check = rule.get("check", "").format(table=table, p=prefix, credit=credit) if rule.get("check") else None
                if _holds(con, check):
                    column_says[f"{table}.{name}"] = rule["says"]
                else:
                    dropped.append({"where": f"{table}.{name}", "says": rule["says"]})
                break
    for where, entry in notes["columns"].items():
        table, name = where.split(".")
        if table in tables and any(c["name"] == name for c in tables[table]["columns"]):
            if _holds(con, entry.get("check")):
                column_says[where] = entry["says"]
            else:
                dropped.append({"where": where, "says": entry["says"]})
    kept_notes = []
    for note in notes["notes"]:
        if _holds(con, note.get("check")):
            kept_notes.append({k: v for k, v in note.items() if k != "check"})
        else:
            dropped.append({"where": note["id"], "says": note["says"]})

    # Which columns the code book covers. Only the column names are kept here; the codes stay in the code book.
    book, coded = json.loads(CODEBOOK.read_text(encoding="utf-8")), {}
    for table, info in tables.items():
        for c in info["columns"]:
            where, name = f"{table}.{c['name']}", c["name"]
            if c["type"] != "VARCHAR" or c["distinct"] == 0:
                continue
            stored = None
            for rule in [{"vocabulary": book["columns"][where]}] if where in book["columns"] else book["column_rules"]:
                allowed = rule.get("every_stored_value_in")
                if ("name_ends_with" in rule and not name.endswith(rule["name_ends_with"])) or \
                        (allowed and c["distinct"] > len(allowed)):
                    continue
                if stored is None:
                    stored = {r[0] for r in con.execute(f"SELECT DISTINCT {name} FROM {table} WHERE {name} IS NOT NULL").fetchall()}
                if stored <= set(allowed or book["vocabularies"][rule["vocabulary"]]):  # every stored value is a member
                    coded[where] = rule["vocabulary"]
                    break
                if where in book["columns"]:
                    dropped.append({"where": where, "says": f"code book '{rule['vocabulary']}' does not hold every stored value"})

    built = {"keys": found["keys"], "relationships": found["relationships"], "history": found["history"],
             "arithmetic": found["arithmetic"],
             "tables": table_says, "columns": column_says, "notes": kept_notes, "coded": coded, "dropped": dropped,
             "graded_against_declared_keys": graded,
             "sentences_checked": sum(1 for e in notes["tables"].values() if e["check"])
                                  + sum(1 for r in notes["column_rules"] if r.get("check"))
                                  + sum(1 for e in notes["columns"].values() if e.get("check"))
                                  + sum(1 for n in notes["notes"] if n.get("check"))}
    # The privacy rule for this layer: nothing in it that can reach the model may contain a stored value.
    layer = Context(built, tables)
    sendable = layer.table_list() + "\n" + layer.cards(list(tables)) + "\n" + "\n".join(layer.notes_for(list(tables)))
    leaked = privacy.whole_word_hits(sendable, privacy.lake_text_values(_names(tables)))
    if leaked:
        raise ValueError("context layer not built: these stored values appear in text that would be sent to the "
                         f"model: {sorted(leaked)}. Reword context/notes.json.")
    BUILT.write_text(json.dumps(built, indent=1), encoding="utf-8")
    return built


def summary(built: dict) -> str:
    g = built["graded_against_declared_keys"] or {}
    lines = [f"context layer: {len(built['keys'])} row keys, {len(built['relationships'])} relationships, "
             f"{len(built['history'])} tables that keep earlier records, "
             f"{sum(len(v) for v in built.get('arithmetic', {}).values())} arithmetic facts between number columns "
             f"of {len(built.get('arithmetic', {}))} tables",
             f"  graded against the kit's declared keys: row keys {g.get('keys_found_equal')} of {g.get('keys_declared')}, "
             f"relationships {g.get('declared_and_found')} of {g.get('relationships_declared')}, "
             f"{len(built['relationships']) - (g.get('declared_and_found') or 0)} found that the kit does not declare",
             f"  reviewed sentences kept: {len(built['tables'])} tables, {len(built['columns'])} columns, "
             f"{len(built['notes'])} notes ({built['sentences_checked']} carry a check)"]
    for d in built["dropped"]:
        lines.append(f"  DROPPED, false on this data: {d['where']}: {d['says']}")
    return "\n".join(lines)


def _names(tables: dict) -> set:
    return set(tables) | {c["name"] for t in tables.values() for c in t["columns"]}


class Context:
    """Read-only view of lake/context.json, the texts made from it, and the lookups the checks use."""

    def __init__(self, built: dict = None, tables: dict = None):
        self.data = built if built is not None else json.loads(BUILT.read_text(encoding="utf-8"))
        self.tables = tables if tables is not None else json.loads(config.CATALOG.read_text(encoding="utf-8"))["tables"]
        self.points_at = {(r["table"], r["column"]): (r["parent"], r["key"]) for r in self.data["relationships"]
                          if isinstance(r["column"], str)}
        self.row_links = [r for r in self.data["relationships"] if not isinstance(r["column"], str)]
        self.empty = {(t, c["name"]): c["empty_share"] for t, info in self.tables.items() for c in info["columns"]}
        self.book = None  # the code book, set by attach() below; it is in nothing that is sent
        self.show_arithmetic = False  # found by profiling and kept in context.json; sent only when asked for

    def key(self, table: str) -> list:
        keys = self.data["keys"].get(table) or [[]]
        return keys[0]

    def is_key(self, table: str, columns: set) -> bool:
        """Do these columns identify a row of the table (do they contain one of its row keys)?"""
        return any(set(k) <= set(columns) for k in self.data["keys"].get(table, []) if k)

    # ---- texts that are sent to the model -------------------------------------------------------------

    def table_list(self) -> str:
        lines = []
        for name, t in sorted(self.tables.items()):
            says = self.data["tables"].get(name, "")
            lines.append(f"{name} ({t['rows']:,} rows): {says}" if says else f"{name} ({t['rows']:,} rows)")
        return "\n".join(lines)

    def cards(self, tables: list) -> str:
        """One block per chosen table: what a row is, its row key, and for each column its type, the share
        of empty values, where it points, and what it means when the name does not say it."""
        blocks = []
        for name in tables:
            t = self.tables[name]
            head = f"{name} ({t['rows']:,} rows)"
            if self.data["tables"].get(name):
                head += ": " + self.data["tables"][name]
            if self.key(name):
                head += " Row key: " + " + ".join(self.key(name)) + "."
            if name in self.data["history"]:
                h = self.data["history"][name]
                head += (f" Keeps earlier records: {h['rows']:,} rows describe {h['entities']:,} distinct {h['id']}. "
                         f"To count the real things, count distinct {h['id']}. The current record of each has an "
                         f"empty {h['end']}: filter on that only when the question asks how something is today "
                         f"(currently, now). Otherwise use every record.")
            lines = [head]
            facts = self.data.get("arithmetic", {}).get(name) if self.show_arithmetic else None
            if facts:  # found by profiling: how the number columns of this table follow from each other
                lines.append("  Holds on every row where the columns are filled: " + "; ".join(
                    f"{f['left']} = " + f" {f['op']} ".join(f["right"]) for f in facts) + ".")
            for c in t["columns"]:
                line = f"  {c['name']} {c['type']}"
                if c["empty_share"] > 0:
                    line += f", empty {c['empty_share']:.1%}"
                target = self.points_at.get((name, c["name"]))
                if target:
                    line += f" -> {target[0]}.{target[1]}"
                elif c["type"] == "VARCHAR" or not c["type"].startswith("DECIMAL"):
                    line += f", {c['distinct']:,} distinct"
                says = self.data["columns"].get(f"{name}.{c['name']}")
                if f"{name}.{c['name']}" in self.data.get("coded", {}):
                    says = "coded" + (". " + says if says else "")
                if says:
                    line += f": {says}"
                lines.append(line)
            blocks.append("\n".join(lines))
        return "\n\n".join(blocks)

    def notes_for(self, tables: list) -> list:
        """The reviewed notes that apply to this set of tables, plus what profiling says about their joins."""
        legend = LEGEND.format(**self.data.get("suffixes", {"key": "_sk", "id": "_id"}))
        if getattr(self, "profiled_only", False):  # nothing a person wrote: only how to read the arrows
            legend = legend.split(" Columns ending in")[0]
        chosen, out = set(tables), [legend]
        for link in self.row_links:
            if link["table"] in chosen and link["parent"] in chosen:
                pairs = " and ".join(f"{c} = {p}" for c, p in zip(link["column"], link["key"]))
                out.append(f"A row of {link['table']} belongs to one row of {link['parent']}: {pairs} (both columns).")
        empties = [(t, c, self.empty[(t, c)]) for (t, c), (parent, _) in self.points_at.items()
                   if t in chosen and parent in chosen and self.empty[(t, c)] > 0]
        if empties:
            worst = ", ".join(f"{t}.{c} {share:.1%}" for t, c, share in sorted(empties, key=lambda e: -e[2])[:6])
            out.append("Some key columns are empty in part of the rows (" + worst + "). A row with an empty key "
                       "matches nothing: an inner join leaves it out, so it lands in no year, no customer, no "
                       "category. When the question wants every row, or a group for the unknown ones, use LEFT "
                       "JOIN from the sales or returns table, or do not join at all.")
        for note in self.data["notes"]:
            pairs = note.get("when_tables_any_pair")
            several = note.get("when_tables_at_least_two_of")
            if pairs and not any(set(p) <= chosen for p in pairs):
                continue
            if several and len(chosen & set(several)) < 2:
                continue
            if not set(note.get("when_tables_all", [])) <= chosen:
                continue
            if note.get("when_tables_any") and not chosen & set(note["when_tables_any"]):
                continue
            out.append(note["says"])
        return out

    def sent_numbers(self) -> set:
        """Numbers that reviewed sentences contain. The privacy scan allows these and catalog counts only."""
        text = json.dumps([self.data["tables"], self.data["columns"], self.data["notes"]])
        return set(re.findall(r"\d[\d,]*", text))


def attach(catalog, on: bool = True, sentences: bool = True, arithmetic: bool = False):
    """Give a Catalog its context layer (catalog.layer), or None to run the catalog-only agent.
    sentences=False keeps only what profiling found on its own (row keys, where columns point, tables that
    keep earlier records, empty shares) and drops everything a person wrote: the reviewed sentences, the
    notes and the code book. It is the experiment that asks how much of the layer needs an author.
    arithmetic=True also sends the arithmetic that profiling found between number columns. It is off in the
    shipped agent: it was built and checked against the data, but not measured on the questions."""
    from .literals import CodeBook
    catalog.layer = None
    if on and BUILT.exists():
        catalog.layer = Context(tables=catalog.tables)
        catalog.layer.show_arithmetic = arithmetic
        if sentences:
            catalog.layer.book = CodeBook(catalog.layer.data.get("coded", {}))
        else:
            catalog.layer.data = {**catalog.layer.data, "tables": {}, "columns": {}, "notes": [], "coded": {}}
            catalog.layer.profiled_only = True
    return catalog


if __name__ == "__main__":  # rebuild the layer on the lakehouse that is already there:  python -m agent.context
    catalog = json.loads(config.CATALOG.read_text(encoding="utf-8"))
    made = build(profile._connect(), catalog["tables"])
    print(summary(made))
