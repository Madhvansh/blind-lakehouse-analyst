"""EXPERIMENT, not the shipped agent: the same lakehouse under names no benchmark uses.

    python -m evals.twin                      builds lake_twin/ from lake/ (same rows, other names)
    AGENT_LAKE=lake_twin python -m evals.run --name set2_twin --set set2

Why: the data is TPC-DS, a public benchmark every large model has read. The Phase 1 logs showed the model
reciting 90 column names it had never been sent. So how much of a "blind" agent's accuracy is retrieval and
reasoning, and how much is memory of the benchmark? A customer's lakehouse is in no model's memory.
The twin answers it: every table and column is renamed, the rows are untouched, the questions and the
reference answers are the same ones. The catalog-only agent on the twin can no longer recite; what it loses
is what memory was giving it. The context layer is carried over by renaming the names inside it.

What is renamed: all 24 table names, every column's table prefix, and the benchmark's abbreviations and key
suffixes (sk -> key, id -> code, moy -> month_of_year, cdemo -> person_profile, ...). Ordinary words that
the questions also use (sales, price, net, paid, quantity) stay, so that a question still reads onto the
columns. The new names are, if anything, easier to read than the originals. What they are not is recitable.
"""
import json
import re
import shutil

from agent import config

TWIN = config.ROOT / "lake_twin"
SOURCE = config.ROOT / "lake"

TABLES = {
    "store_sales": ("pos_lines", "pl"), "store_returns": ("pos_refunds", "pr"),
    "catalog_sales": ("mail_order_lines", "mol"), "catalog_returns": ("mail_order_refunds", "mor"),
    "web_sales": ("online_lines", "ol"), "web_returns": ("online_refunds", "onr"),
    "inventory": ("stock_levels", "sl"), "date_dim": ("calendar", "cal"), "time_dim": ("clock", "clk"),
    "item": ("products", "pd"), "customer": ("buyers", "by"), "customer_address": ("addresses", "ad"),
    "customer_demographics": ("person_profiles", "pp"), "household_demographics": ("household_profiles", "hp"),
    "income_band": ("income_ranges", "ir"), "store": ("shops", "sh"), "call_center": ("phone_desks", "pk"),
    "catalog_page": ("mail_order_pages", "mop"), "web_site": ("sites", "st"), "web_page": ("site_pages", "sp"),
    "warehouse": ("depots", "dp"), "ship_mode": ("delivery_modes", "dm"), "reason": ("refund_reasons", "rr"),
    "promotion": ("campaigns", "cm"),
}
TOKENS = {
    "sk": "key", "id": "code", "cdemo": "person_profile", "hdemo": "household_profile", "demo": "profile",
    "addr": "address", "promo": "campaign", "moy": "month_of_year", "qoy": "quarter_of_year",
    "dom": "day_of_month", "dow": "day_of_week", "mkt": "market", "manufact": "maker", "cust": "customer",
    "desc": "description", "amt": "amount", "inc": "incl", "ext": "extended", "rec": "record",
    "seq": "sequence", "sq": "square", "ft": "feet", "gmt": "utc", "fy": "fiscal", "ly": "last_year",
    "lq": "last_quarter", "dep": "dependent", "dmail": "direct_mail", "shipto": "ship_to",
    "autogen": "auto_generated", "char": "character", "ad": "advert",
}


def _words(words: list) -> str:
    return "_".join(TOKENS.get(w, w) for w in words)


def rename_map(tables: dict) -> dict:
    """old name -> new name, for every table and every column."""
    names = {}
    for table, info in tables.items():
        new_table, prefix = TABLES[table]
        names[table] = new_table
        new_columns = [prefix + "_" + _words(c["name"].split("_")[1:]) for c in info["columns"]]
        assert len(set(new_columns)) == len(new_columns), table
        names.update({c["name"]: n for c, n in zip(info["columns"], new_columns)})
    assert len(set(names.values())) == len(names)
    return names


def translate(text: str, names: dict) -> str:
    """Rename the names inside a reviewed sentence: every name with an underscore (all columns, most tables),
    the name patterns the sentences use (*_date_sk, c_current_*), and a one-word table name where the
    sentence points at the table ("on customer."). A one-word table name used as an English word
    ("one row per customer") is left alone."""
    old_prefix = {info_prefix: TABLES[table][1] for table, info_prefix in _prefixes().items()}

    def pattern(match):  # a wildcard such as *_date_sk, c_current_*, bill_*
        words = match.group(0).strip("*").strip("_").split("_")
        if match.group(0).endswith("*") and words[0] in old_prefix and len(words) > 1:
            words[0] = old_prefix[words[0]]
        return ("*_" if match.group(0).startswith("*") else "") + _words(words) + ("_*" if match.group(0).endswith("*") else "")

    text = re.sub(r"\*_[a-z_]+|\b[a-z]+(?:_[a-z]+)*_\*", pattern, text)
    long_names = sorted((n for n in names if "_" in n), key=len, reverse=True)
    text = re.sub(r"\b(" + "|".join(map(re.escape, long_names)) + r")\b", lambda m: names[m.group(1)], text)
    one_word = "|".join(n for n in names if "_" not in n)
    return re.sub(r"\b(on|in) (" + one_word + r")(?=[.,;:)])", lambda m: f"{m.group(1)} {names[m.group(2)]}", text)


def translate_context(built: dict, names: dict) -> dict:
    """The context layer of the original lakehouse with every name replaced. The rows are the same rows, so
    what profiling found and what the checks proved holds for the twin as it stands; only names change."""
    name = lambda old: names.get(old, old)
    both = lambda where: ".".join(name(part) for part in where.split("."))
    cols = lambda c: [name(x) for x in c] if isinstance(c, list) else name(c)
    out = dict(built)
    out["keys"] = {name(t): [cols(k) for k in keys] for t, keys in built["keys"].items()}
    out["relationships"] = [{**r, "table": name(r["table"]), "column": cols(r["column"]), "parent": name(r["parent"]),
                             "key": cols(r["key"])} for r in built["relationships"]]
    out["history"] = {name(t): {**h, "id": name(h["id"]), "start": name(h["start"]), "end": name(h["end"])}
                      for t, h in built["history"].items()}
    out["tables"] = {name(t): translate(says, names) for t, says in built["tables"].items()}
    out["columns"] = {both(where): translate(says, names) for where, says in built["columns"].items()}
    out["coded"] = {both(where): vocabulary for where, vocabulary in built["coded"].items()}
    out["notes"] = [{k: (translate(v, names) if k == "says" else [cols(x) for x in v] if k.startswith("when_tables_any_pair")
                         else cols(v) if k.startswith("when_") else v) for k, v in note.items()}
                    for note in built["notes"]]
    out["suffixes"] = {"key": "_key", "id": "_code"}  # how the legend names internal keys and ids in the twin
    return out


def _prefixes() -> dict:
    """table -> the prefix its columns carry in the original (store_sales -> ss)."""
    tables = json.loads((SOURCE / "catalog.json").read_text(encoding="utf-8"))["tables"]
    return {t: info["columns"][0]["name"].split("_")[0] for t, info in tables.items()}


def build() -> dict:
    import duckdb
    catalog = json.loads((SOURCE / "catalog.json").read_text(encoding="utf-8"))
    names = rename_map(catalog["tables"])
    if TWIN.exists():
        shutil.rmtree(TWIN)
    TWIN.mkdir()
    con = duckdb.connect()
    for table, info in catalog["tables"].items():
        columns = ", ".join(f'"{c["name"]}" AS "{names[c["name"]]}"' for c in info["columns"])
        source, target = (SOURCE / f"{table}.parquet").as_posix(), (TWIN / f"{names[table]}.parquet").as_posix()
        con.execute(f"COPY (SELECT {columns} FROM read_parquet('{source}')) TO '{target}' (FORMAT parquet)")
    twin_catalog = {"scale": catalog["scale"], "snapshot": catalog["snapshot"] + "-twin", "tables": {
        names[t]: {"rows": info["rows"], "columns": [{**c, "name": names[c["name"]]} for c in info["columns"]]}
        for t, info in catalog["tables"].items()}}
    (TWIN / "catalog.json").write_text(json.dumps(twin_catalog, indent=1), encoding="utf-8")
    context = translate_context(json.loads((SOURCE / "context.json").read_text(encoding="utf-8")), names)
    (TWIN / "context.json").write_text(json.dumps(context, indent=1), encoding="utf-8")
    (TWIN / "names.json").write_text(json.dumps(names, indent=1), encoding="utf-8")
    return names


if __name__ == "__main__":
    made = build()
    print(f"twin built in {TWIN}: {len(TABLES)} tables and {len(made) - len(TABLES)} columns renamed")
    for old in ("store_sales", "ss_sold_date_sk", "ss_ext_sales_price", "ss_cdemo_sk", "d_moy", "cd_demo_sk", "i_item_id"):
        print(f"  {old} -> {made[old]}")
