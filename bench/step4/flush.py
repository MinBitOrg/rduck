"""Copies saved targets to the lake every 10 seconds, each exactly once.

The position reached so far is stored in the lake, in the same commit as the data.
"""

import contextlib
import time

import duckdb
import psycopg
from common import POSTGRES, attach_app, lake

EVERY = 10

postgres = psycopg.connect(f"{POSTGRES} dbname=app", autocommit=True)
postgres.execute("select pg_advisory_lock(42)")  # one flush job at a time
conn = lake(threads=2, memory="1GB")
attach_app(conn)

while True:
    started = time.monotonic()
    try:
        # Every transaction before this one has ended, so none can still appear.
        row = postgres.execute("select pg_snapshot_xmin(pg_current_snapshot())::text").fetchone()
        assert row
        until = int(row[0])
        conn.execute("begin")
        since = conn.execute("select watermark from lake.flush_state").fetchall()[0][0]
        conn.execute(
            "create or replace temp table batch as select * from postgres_query('pg',"
            " 'select id, store_id, category_id, month, old_amount, new_amount, version, user_id,"
            f" changed_at from target_history where txid >= ''{since}''::xid8"
            f" and txid < ''{until}''::xid8')"
        )
        count = conn.execute("select count(*) from batch").fetchall()[0][0]
        if count:
            conn.execute("insert into lake.target_history select * from batch")
            conn.execute(
                "merge into lake.targets t using (select store_id, category_id, month,"
                " arg_max(new_amount, version) as amount, max(version) as version"
                " from batch group by all) s"
                " on t.store_id = s.store_id and t.category_id = s.category_id"
                " and t.month = s.month"
                # Transaction ids don't follow the order of the versions, so an older version can
                # arrive in a later batch.
                " when matched and s.version > t.version then update"
                " set amount = s.amount, version = s.version"
                " when not matched then insert"
                " values (s.store_id, s.category_id, s.month, s.amount, s.version)"
            )
            conn.execute(f"update lake.flush_state set watermark = {until}")
        conn.execute("commit")
        if count:
            print(f"flushed {count} in {time.monotonic() - started:.2f} s", flush=True)
    except duckdb.Error as error:  # another job committed first: try again in the next round
        print("refused", str(error).replace("\n", " ")[:200], flush=True)
        with contextlib.suppress(duckdb.Error):
            conn.execute("rollback")
    time.sleep(EVERY - time.time() % EVERY)  # compact.py runs between two of these
