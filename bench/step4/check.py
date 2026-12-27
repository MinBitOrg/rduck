"""Compares PostgreSQL with itself and with the lake. Every number except `saved` must be 0."""

import json
import time

import psycopg
from common import POSTGRES, attach_app, lake

app = psycopg.connect(f"{POSTGRES} dbname=app", autocommit=True)


def one(sql: str) -> int:
    row = app.execute(sql).fetchone()
    assert row
    return int(row[0])


conn = lake()
attach_app(conn)
saved = one("select count(*) from target_history")
for _ in range(60):  # the last edits need one more flush
    if conn.execute("select count(*) from lake.target_history").fetchall()[0][0] >= saved:
        break
    time.sleep(1)

in_lake, distinct = conn.execute(
    "select count(*), count(distinct id) from lake.target_history"
).fetchall()[0]
print(
    json.dumps(
        {
            "saved": one(
                "select count(*) from target_history where version > 1 and store_id < 200"
            ),
            "broken_history": one(
                "select count(*) from (select old_amount, version,"
                " lag(new_amount) over w as amount, lag(version) over w as before"
                " from target_history"
                " window w as (partition by store_id, category_id, month order by version)) h"
                " where before is not null and (amount <> old_amount or version <> before + 1)"
            ),
            "wrong_targets": one(
                "select count(*) from target t join (select distinct on"
                " (store_id, category_id, month) * from target_history"
                " order by store_id, category_id, month, version desc) h"
                " using (store_id, category_id, month)"
                " where h.new_amount <> t.amount or h.version <> t.version"
            ),
            "missing_in_lake": saved - in_lake,
            "twice_in_lake": in_lake - distinct,
            "wrong_in_lake": conn.execute(
                "select count(*) from pg.target p full join lake.targets l"
                " using (store_id, category_id, month) where l.version is distinct from p.version"
                " or l.amount is distinct from p.amount"
            ).fetchall()[0][0],
        }
    )
)
