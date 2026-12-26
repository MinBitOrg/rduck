from decimal import Decimal

import duckdb
import pytest

from rattleduck_core.retail import CATEGORIES, STORES, TARGET_MONTHS, Retail

TINY = Retail(seed=7, size="tiny")


def sales_checksum(data: Retail, threads: int = 4) -> str:
    with duckdb.connect(config={"threads": threads}) as conn:
        data.load_sales(conn, "sales")
        return data.checksum(conn, "sales")


@pytest.mark.req("GEN-1")
def test_the_same_seed_gives_the_same_rows() -> None:
    # The value is fixed here so that a new DuckDB version, another platform or a code change
    # cannot alter the data unnoticed. If the change is wanted, raise GENERATOR_VERSION.
    assert sales_checksum(TINY) == "20000:183666658855654875515625"
    assert sales_checksum(TINY, threads=1) == sales_checksum(TINY)
    assert sales_checksum(Retail(seed=8, size="tiny")) != sales_checksum(TINY)


def test_sales_look_like_a_shop() -> None:
    with duckdb.connect() as conn:
        TINY.load_sales(conn, "sales")
        row = conn.execute(
            "select count(*), count(distinct store_id), count(distinct category_id),"
            " min(sold_on)::varchar, max(sold_on)::varchar, min(quantity), max(quantity)"
            " from sales"
        ).fetchone()
        by_month = dict(
            conn.execute("select month(sold_on), count(*) from sales group by 1").fetchall()
        )
    assert row == (20_000, STORES, CATEGORIES, "2024-04-01", "2026-12-31", 1, 18)
    assert by_month[12] > by_month[8] * 1.5


@pytest.mark.req("GEN-1")
def test_targets_are_close_to_expected_sales() -> None:
    dev = Retail(seed=7, size="dev")
    targets = list(dev.targets())
    assert targets == list(dev.targets())
    assert len(targets) == len({t[:3] for t in targets}) == STORES * CATEGORIES * TARGET_MONTHS
    with duckdb.connect() as conn:
        dev.load_sales(conn, "sales")
        sold = conn.execute("select sum(quantity * unit_price) from sales").fetchall()[0][0]
    last_month_with_sales = dev.months[32]
    planned = sum((t[3] for t in targets if t[2] <= last_month_with_sales), Decimal())
    assert Decimal("0.95") < sold / planned < Decimal("1.05")


@pytest.mark.req("GEN-3")
def test_write_traffic_repeats_and_has_planned_conflicts() -> None:
    edits = list(TINY.edits(2_000, writers=8, cells=4, stale_percent=25))
    assert edits == list(TINY.edits(2_000, writers=8, cells=4, stale_percent=25))
    assert len({(e.store_id, e.category_id, e.month) for e in edits}) == 4
    assert {e.writer for e in edits} == set(range(8))
    assert 400 < sum(e.stale for e in edits) < 600
    spread = list(TINY.edits(2_000, writers=8))
    assert len({(e.store_id, e.category_id, e.month) for e in spread}) > 1_900
    assert not any(e.stale for e in spread)
