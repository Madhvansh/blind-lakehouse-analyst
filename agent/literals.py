"""A guard the data needs: check the text values in a query against the data, locally.

The model never sees a stored value, so it has to guess them: 'Married' where the data stores 'M',
'Q4' where it stores '2000Q4'. A wrong guess is not an error to the engine. The query runs, matches no
row, and the answer is "no rows" or an empty total that looks like a result.

Second version. The first one treated every value it could not find as a mistake and sent the model back
to change it. The second question set showed what that does when the value is right (runs/set2_final_r1):
  s35  "stores in California": the model wrote s_state = 'CA'. No store is in California, so the true answer
       is 0. The guard rejected 'CA'; the model then dropped the condition and answered 275,460.
  s10  p_channel_email = 'Y' was rejected the same way and the rewrite was wrong.
A value that is not in the data is not always a spelling mistake. Sometimes the thing asked about is not
there, and saying so is the answer. So now each compared value goes through these steps, in this order:
  1 it is stored as written                         nothing to do
  2 only letter case or spacing differs             the stored spelling is used
  3 the code book knows the word                    the stored code is used ('Married' is M). If that code
    (context/codebook.json, reviewed, local)        has no row here ('CA' for a store), the query still runs
  4 it sits in an exclusion (<>, NOT IN)            the query runs as written
  5 the question itself contains the value          the query runs as written: the user named it
  6 none of the above, first time in this run       the model is told its value is absent, and that it must
                                                    not drop the condition
  7 none of the above, again                        the query runs as written
Whenever a query runs with a value no row has, the answer says so and shows the user the stored values.
The model is never shown a stored value at any step.

Fixing a value now replaces that one piece of the query text. The first version replaced every occurrence
of the quoted word, which would also have changed an output label spelled the same way (found in review).
"""
import json
import re

import sqlglot
from sqlglot import exp
from sqlglot.tokens import TokenType

from . import config

MAX_VALUES_SHOWN = 60  # a column with more distinct values than this is described by its count instead
ORDERING = (TokenType.GT, TokenType.GTE, TokenType.LT, TokenType.LTE, TokenType.LIKE, TokenType.ILIKE)
WRAPPERS = ("lower", "upper", "trim", "btrim", "ltrim", "rtrim")  # functions a column may sit inside in a comparison
CODEBOOK = config.ROOT / "context" / "codebook.json"


def _plain(text: str) -> str:
    """How a word is compared with the code book: lower case, no $ or thousands commas, hyphens as spaces."""
    text = re.sub(r"(?<=\d),(?=\d)", "", text.lower().replace("$", ""))
    return " ".join(text.replace("-", " ").replace("_", " ").split())


class CodeBook:
    """Reviewed plain words for stored codes. Local only: nothing in it is ever sent to the model."""

    def __init__(self, coded: dict = None, path=CODEBOOK):
        data = json.loads(path.read_text(encoding="utf-8"))
        self.coded = coded or {}                      # "table.column" -> vocabulary name (from the context layer)
        self.words = {}                               # vocabulary -> {plain word: member}
        for name, members in data["vocabularies"].items():
            words = {}
            for member, aliases in members.items():
                for word in [member] + aliases:
                    assert words.setdefault(_plain(word), member) == member, f"{name}: '{word}' means two members"
            self.words[name] = words

    def member(self, table: str, column: str, value: str):
        vocabulary = self.coded.get(f"{table}.{column}")
        return self.words[vocabulary].get(_plain(value)) if vocabulary else None


def comparisons(sql: str, catalog) -> list:
    """Every place where a text column is compared with a quoted value: col = 'x', col <> 'x', col IN ('x', 'y'),
    'x' = col, lower(col) = 'x'. Each entry says which table and column, the value, where the quoted value sits
    in the query text, whether the comparison excludes rows (<>, NOT IN, NOT col = ...), and the function the
    column is wrapped in, if any.

    Names are matched in any letter case, the operands in either order, and a column inside lower(), upper() or
    trim(). The first version of this function saw none of the three: S.S_STATE = 'California',
    'M' = cd_marital_status and lower(cd_marital_status) = 'married' all slipped past the guard and returned
    no rows without a word (found by an independent review of the finished code, in no log)."""
    tree = sqlglot.parse_one(sql, read="postgres")
    aliases = {t.alias_or_name.lower(): t.name.lower() for t in tree.find_all(exp.Table)
               if t.name.lower() in catalog.tables}
    text_columns = {(name, c["name"]) for name, info in catalog.tables.items()
                    for c in info["columns"] if c["type"] == "VARCHAR"}
    tokens, found = sqlglot.tokenize(sql, read="postgres"), []
    names = (TokenType.VAR, TokenType.IDENTIFIER)

    def owner(qualifier, column):
        if qualifier is not None:
            owners = [aliases[qualifier]] if qualifier in aliases else []
        else:  # no alias on the column: it must belong to exactly one of the query's tables
            owners = [t for t in set(aliases.values()) if (t, column) in text_columns]
        return owners[0] if len(owners) == 1 and (owners[0], column) in text_columns else None

    def column_ending_at(k):
        """(table, column, index of its first token) for a column name whose last token is tokens[k]."""
        if k < 0 or tokens[k].token_type not in names:
            return None
        qualified = k >= 2 and tokens[k - 1].token_type == TokenType.DOT and tokens[k - 2].token_type in names
        table = owner(tokens[k - 2].text.lower() if qualified else None, tokens[k].text.lower())
        return (table, tokens[k].text.lower(), k - (2 if qualified else 0)) if table else None

    for i, token in enumerate(tokens):
        if token.token_type != TokenType.STRING:
            continue
        j = i - 1
        while j >= 0 and tokens[j].token_type in (TokenType.COMMA, TokenType.STRING):  # earlier members of IN (...)
            j -= 1
        column = wrapped = None
        if j >= 1 and tokens[j].token_type == TokenType.L_PAREN and tokens[j - 1].token_type == TokenType.IN:
            operator, excludes = j - 1, False
        elif j == i - 1 and tokens[j].token_type in (TokenType.EQ, TokenType.NEQ):
            operator, excludes = j, tokens[j].token_type == TokenType.NEQ
        elif j == i - 1 and tokens[j].token_type in ORDERING:  # col > 'x', col LIKE 'x': not an equality
            operator, excludes = j, None
        else:
            operator = None
            after = tokens[i + 1].token_type if i + 1 < len(tokens) else None
            if after in (TokenType.EQ, TokenType.NEQ):  # 'x' = col: the column is on the right
                last = i + 4 if i + 4 < len(tokens) and tokens[i + 3].token_type == TokenType.DOT else i + 2
                column, excludes = column_ending_at(last) if last < len(tokens) else None, after == TokenType.NEQ
        if operator is not None:
            k = operator - 1
            if k >= 0 and tokens[k].token_type == TokenType.NOT:  # col NOT IN (...)
                excludes, k = not excludes, k - 1
            if k >= 3 and tokens[k].token_type == TokenType.R_PAREN:  # lower(col) = 'x'
                inner = column_ending_at(k - 1)
                opening = inner[2] - 1 if inner else -1
                if (inner and opening >= 1 and tokens[opening].token_type == TokenType.L_PAREN
                        and tokens[opening - 1].text.lower() in WRAPPERS):
                    column, wrapped = inner, tokens[opening - 1].text.lower()
            else:
                column = column_ending_at(k)
                before = column[2] - 1 if column else -1
                if before >= 0 and tokens[before].token_type == TokenType.NOT and excludes is not None:  # NOT col = 'x'
                    excludes = not excludes
        if column:
            found.append({"table": column[0], "column": column[1], "value": token.text, "start": token.start,
                          "end": token.end, "excludes": excludes, "wrapped": wrapped})
    return found


def text_comparisons(sql: str, catalog) -> list:
    """Every (table, column, value) where a text column is compared with a quoted value. This is the first
    version's finder, kept unchanged because analysis/guessed_values.py counts the Phase 1 evidence with it."""
    tree = sqlglot.parse_one(sql, read="postgres")
    tables = {t.alias_or_name: t.name for t in tree.find_all(exp.Table) if t.name in catalog.tables}
    text_columns = {(name, c["name"]) for name, info in catalog.tables.items()
                    for c in info["columns"] if c["type"] == "VARCHAR"}
    found = []
    for node in tree.find_all(exp.EQ, exp.NEQ, exp.In):
        sides = [node.this] if isinstance(node, exp.In) else [node.this, node.expression]
        column = next((s for s in sides if isinstance(s, exp.Column)), None)
        values = node.expressions if isinstance(node, exp.In) else [s for s in sides if isinstance(s, exp.Literal)]
        if column is None:
            continue
        if column.table:
            owners = [tables[column.table]] if column.table in tables else []
        else:
            owners = [t for t in set(tables.values()) if (t, column.name) in text_columns]
        if len(owners) != 1 or (owners[0], column.name) not in text_columns:
            continue
        for value in values:
            if isinstance(value, exp.Literal) and value.is_string:
                found.append((owners[0], column.name, value.this))
    return sorted(set(found))


def _quote(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def _named_in(question: str, value: str) -> bool:
    return len(value) >= 3 and re.search(r"(?<![A-Za-z0-9])" + re.escape(value.lower()) + r"(?![A-Za-z0-9])",
                                         question.lower()) is not None


def check(sql: str, catalog, sandbox, codebook: CodeBook = None, question: str = "") -> dict:
    """Returns {"ok", "sql", "repairs", "absent", "missing", "queries"}.
    repairs  values rewritten to a stored spelling or code
    absent   values no row has, which the query keeps: the answer must say so
    missing  values no row has, about which the model should be asked once (step 6)
    queries  every lookup this guard ran on the engine, so the log shows them"""
    try:
        found = comparisons(sql, catalog)
    except sqlglot.errors.SqlglotError as error:  # the engine accepted it, this parser did not: skip the guard
        return {"ok": True, "sql": sql, "repairs": [], "absent": [], "missing": [], "misused": [], "queries": [],
                "skipped": str(error)[:120]}
    repairs, absent, missing, misused, queries, edits, decided = [], [], [], [], [], [], {}

    def stored_values(table, column, value):
        lookup = f"SELECT DISTINCT {column} FROM {table} WHERE lower(trim({column})) = lower(trim({_quote(value)}))"
        queries.append(lookup)
        out = sandbox.run(lookup)
        return [row[0] for row in out.get("rows", [])] if out["ok"] else [value]

    def listing(table, column, distinct):
        if distinct > MAX_VALUES_SHOWN:  # only ever shown to the user, see explain_absent
            return None
        query = f"SELECT DISTINCT {column} FROM {table} WHERE {column} IS NOT NULL ORDER BY 1"
        queries.append(query)
        return [row[0] for row in sandbox.run(query).get("rows", [])]

    for c in found:
        table, column, value = c["table"], c["column"], c["value"]
        if c["excludes"] is None:  # col > 'x' or col LIKE 'x'. On a coded column that compares letters (set2 s29:
            if codebook and f"{table}.{column}" in codebook.coded:  # a spend band tested with > '10000')
                misused.append({"table": table, "column": column, "value": value})
            continue
        if c["wrapped"]:  # lower(col) = 'x': left alone if it matches a row; if it matches none, the model is asked
            probe = f"SELECT 1 FROM {table} WHERE {c['wrapped']}({column}) = {_quote(value)} LIMIT 1"
            queries.append(probe)
            matched = sandbox.run(probe)
            if matched["ok"] and not matched.get("rows") and not c["excludes"]:
                misused.append({"table": table, "column": column, "value": value, "wrapped": c["wrapped"]})
            continue
        key = (table, column, value, c["excludes"])
        if key not in decided:
            distinct = next(x for x in catalog.tables[table]["columns"] if x["name"] == column)["distinct"]
            entry = {"table": table, "column": column, "value": value, "distinct": distinct}
            stored = stored_values(table, column, value)
            code = codebook.member(table, column, value) if codebook and value not in stored else None
            if value in stored:
                decided[key] = None
            elif len(stored) == 1:
                decided[key] = stored[0]
                repairs.append({**entry, "stored": stored[0], "how": "letter case"})
            elif code is not None:
                decided[key] = code if code != value else None
                if code != value:
                    repairs.append({**entry, "stored": code, "how": "code book"})
                if code not in stored_values(table, column, code):
                    absent.append({**entry, "value": code, "why": "a known code that no row has here",
                                   "stored_values": listing(table, column, distinct)})
            else:
                decided[key] = None
                # A coded column has a closed vocabulary, so a word the code book does not know is more likely
                # a different wording than a new member: there the model is asked (set 1, q06: 'Four-Year').
                coded = codebook is not None and f"{table}.{column}" in codebook.coded
                why = ("it only excludes rows" if c["excludes"] else
                       "the question names it" if _named_in(question, value) and not coded else None)
                target = absent if why else missing
                target.append({**entry, "why": why, "stored_values": listing(table, column, distinct)})
        if decided[key] is not None:
            edits.append((c["start"], c["end"], _quote(decided[key])))
    fixed = sql
    for start, end, text in sorted(edits, reverse=True):  # from the end, so earlier positions stay valid
        fixed = fixed[:start] + text + fixed[end + 1:]
    return {"ok": not missing and not misused, "sql": fixed, "repairs": repairs, "absent": absent,
            "missing": missing, "misused": misused, "queries": queries}


def complaint(missing: list, misused: list = ()) -> str:
    """What the model is told, once. Only its own values, the column names and the catalog's distinct counts."""
    said = []
    wrapped = [m for m in misused if m.get("wrapped")]
    misused = [m for m in misused if not m.get("wrapped")]
    if wrapped:
        said.append("; ".join(f"{m['wrapped']}({m['table']}.{m['column']}) = '{m['value']}' matches no row" for m in wrapped) +
                    ". Compare the column itself with = or IN and the plain word: letter case and coded words are "
                    "handled on our side.")
    if misused:
        said.append("; ".join(f"{m['table']}.{m['column']} is coded text, so comparing it with >, < or LIKE compares "
                              "letters, not amounts" for m in misused) +
                    ". Use = or IN with the plain words the question uses for that band or group.")
    if missing:
        lines = [f"{m['table']}.{m['column']} has no value '{m['value']}' (the column holds {m['distinct']:,} distinct values)"
                 for m in missing]
        said.append("These text values are not in the data: " + "; ".join(lines) + ". You cannot see the stored "
                    "values. If a value is your own guess at how something is stored, write it the way the question "
                    "says it, or use a different column. If the question really asks about that value, keep the "
                    "query as it is: a value with no rows is then the answer. Do not remove a condition to get past "
                    "this check.")
    return " ".join(said)


def explain_absent(absent: list) -> list:
    """What the user is told when the query ran with a value no row has. The user may see their own data."""
    lines = []
    for m in absent:
        shown = ("Stored values: " + ", ".join(map(str, m["stored_values"])) + "."
                 if m.get("stored_values") else f"The column holds {m['distinct']:,} distinct values.")
        lines.append(f"Note: no row has {m['table']}.{m['column']} = '{m['value']}'. {shown}")
    return lines
