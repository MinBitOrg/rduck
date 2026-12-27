"""Creates the databases, the generated sales in the lake and the app's tables. Runs once."""

import hashlib
import os
from pathlib import Path

import psycopg
from common import POSTGRES, SESSION, lake

ROWS = int(os.environ["SALES_ROWS"])

with psycopg.connect(f"{POSTGRES} dbname=postgres", autocommit=True) as server:
    existing = {row[0] for row in server.execute("select datname from pg_database")}
    for name in ("app", "qod", "retail_lake"):
        if name not in existing:
            server.execute(f"create database {name}")

with psycopg.connect(f"{POSTGRES} dbname=app") as app:
    if app.execute("select to_regclass('session')").fetchone() != (None,):
        print("Already prepared")
        raise SystemExit
    app.execute(Path("schema.sql").read_bytes())
    # The load may save in every store, so it is an editor. The other sessions make the lookup real.
    app.execute(
        "insert into app_user select i, 'user' || i || '@example.com', 'editor'"
        " from generate_series(1, 1000) i"
    )
    app.execute(
        "insert into session select sha256(convert_to('other' || i, 'UTF8')), 1 + i % 1000,"
        " now() + interval '1 day' from generate_series(1, 5000) i"
    )
    app.execute(
        "insert into session values (%s, 1, now() + interval '1 day')",
        [hashlib.sha256(SESSION.encode()).digest()],
    )

    conn = lake()
    conn.execute(
        f"""create or replace table lake.sales as
        select i as sale_id, (hash(i) % 200)::int as store_id,
          (hash(i + 7) % 30)::int as category_id,
          date '2024-01-01' + ((i * 1096) // {ROWS})::int as sale_date,
          1 + (hash(i + 3) % 5)::int as qty,
          (((hash(i + 5) % 9000) + 500) / 100.0)::decimal(10, 2) as amount
        from range({ROWS}) r(i)"""
    )
    conn.execute(
        "create or replace table lake.actuals_monthly as select store_id, category_id,"
        " date_trunc('month', sale_date)::date as month, sum(amount)::decimal(14, 2) as actual"
        " from lake.sales group by all"
    )
    with app.cursor() as cursor, cursor.copy("copy actuals_monthly from stdin") as copy:
        for row in conn.execute("select * from lake.actuals_monthly").fetchall():
            copy.write_row(row)
    conn.execute(
        "create or replace table lake.targets (store_id int, category_id int, month date,"
        " amount decimal(14, 2), version bigint)"
    )
    conn.execute(
        "create or replace table lake.target_history (id bigint, store_id int, category_id int,"
        " month date, old_amount decimal(14, 2), new_amount decimal(14, 2), version bigint,"
        " user_id int, changed_at timestamptz)"
    )
    conn.execute("create or replace table lake.flush_state (stream varchar, watermark bigint)")
    conn.execute("insert into lake.flush_state values ('target', 0)")

with psycopg.connect(f"{POSTGRES} dbname=app", autocommit=True) as app:
    app.execute("vacuum analyze")
print(f"Prepared {ROWS} sales")
