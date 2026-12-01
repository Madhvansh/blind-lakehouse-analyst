"""The facts about the data that shaped the design, recomputed.    python -m analysis.data_facts

1. Empty values: how much of the sales table is empty, keys included.
2. One question, two right-looking numbers: total store revenue with and without a join to the calendar.
3. Stored codes: a natural word matches nothing, and the engine reports no error.
"""
from agent.engine import Sandbox
from agent.lake import Catalog


def main(_batches=None) -> None:
    catalog, sandbox = Catalog(), Sandbox()

    def one(sql: str):
        return sandbox.run(sql)["rows"][0][0]

    sales = catalog.tables["store_sales"]
    shares = sorted(c["empty_share"] for c in sales["columns"] if c["empty_share"] > 0)
    print(f"store_sales: {sales['rows']:,} rows; {len(shares)} of {len(sales['columns'])} columns have empty values, "
          f"between {shares[0]:.2%} and {shares[-1]:.2%} of rows each (keys such as ss_sold_date_sk included)")
    alone = one("SELECT sum(ss_ext_sales_price) FROM store_sales")
    joined = one("SELECT sum(ss_ext_sales_price) FROM store_sales JOIN date_dim ON ss_sold_date_sk = d_date_sk")
    undated = one("SELECT count(*) FROM store_sales WHERE ss_sold_date_sk IS NULL")
    print(f"total store revenue from the sales table alone:      {alone}")
    print(f"the same total after a join to the calendar table:   {joined}")
    print(f"sales rows with no date, lost by that join:          {undated:,}")
    married = one("SELECT count(*) FROM customer_demographics WHERE cd_marital_status = 'Married'")
    coded = one("SELECT count(*) FROM customer_demographics WHERE cd_marital_status = 'M'")
    print(f"rows where marital status = 'Married': {married}   where it = 'M': {coded:,}   (no error either way)")
    # Found in the second round, by the checks of the context layer (two sentences I wrote were false).
    products = one("SELECT count(DISTINCT i_item_id) FROM item")
    print(f"item: {catalog.tables['item']['rows']:,} rows are records of {products:,} products (earlier records are kept)")
    off = one("SELECT count(*) FROM date_dim WHERE d_qoy <> CAST((d_moy + 2) / 3 AS BIGINT)")
    first = one("SELECT count(*) FROM date_dim WHERE d_qoy <> CAST((d_moy + 2) / 3 AS BIGINT) AND d_dom = 1 AND d_moy IN (4, 7, 10)")
    print(f"calendar days whose quarter column differs from the quarter of their month: {off} "
          f"({first} of them are the 1st of April, July or October)")
    days = sandbox.run("SELECT DISTINCT d_day_name FROM date_dim WHERE d_weekend = 'Y' ORDER BY 1")["rows"]
    print(f"the calendar's weekend flag is set on: {', '.join(r[0] for r in days)}")
    sandbox.close()


if __name__ == "__main__":
    main()
