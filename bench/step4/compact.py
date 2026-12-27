"""Merges the lake's small files every minute. Old ones stay 10 minutes, for running queries."""

import time

import duckdb
from common import lake

STEPS = (
    "call ducklake_flush_inlined_data('lake')",
    "call ducklake_rewrite_data_files('lake', 'targets', delete_threshold := 0.0)",
    "call ducklake_rewrite_data_files('lake', 'flush_state', delete_threshold := 0.0)",
    "call ducklake_merge_adjacent_files('lake')",
    "call ducklake_expire_snapshots('lake', older_than := now() - interval 10 minute)",
    "call ducklake_cleanup_old_files('lake', older_than := now() - interval 10 minute)",
)

conn = lake(threads=2)
while True:
    # Five seconds past the minute, halfway between two flushes. When both started together, the
    # flush won every time and this job never got its first step done.
    time.sleep((5 - time.time()) % 60)
    started = time.monotonic()
    for step in STEPS:
        try:
            conn.execute(step).fetchall()
        except duckdb.Error as error:  # the flush job committed first: try again in a minute
            print("refused", step, str(error).replace("\n", " ")[:200], flush=True)
    files = conn.execute(
        "select sum(file_count), sum(delete_file_count) from ducklake_table_info('lake')"
    ).fetchall()[0]
    print(f"compacted in {time.monotonic() - started:.2f} s, files {files}", flush=True)
