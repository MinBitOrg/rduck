"""Generated retail data for the example app, the tests and the benchmarks.

The same seed, size and `GENERATOR_VERSION` give the same rows on every machine. That is why
everything here is integer arithmetic on MD5 values: floating point and DuckDB's own `hash()`
may differ between platforms or versions. Change `GENERATOR_VERSION` with any change to the
output.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from functools import cached_property
from typing import Any

import duckdb

GENERATOR_VERSION = 1

STORES = 200
CATEGORIES = 30
FIRST_MONTH = date(2024, 4, 1)
TARGET_MONTHS = 36
SALES_MONTHS = 33
"""Sales stop here, so the last three months only have targets: the quarter being planned."""

SALES_LINES = {"tiny": 20_000, "dev": 1_000_000, "r10": 60_000_000, "r100": 600_000_000}

_STORE_SLOTS = 10_000
_CATEGORY_SLOTS = 1_000
_DAY_SLOTS = 100_000
_MONTH_WEIGHT = (80, 75, 90, 95, 100, 105, 90, 85, 100, 105, 130, 170)
_WEEKDAY_WEIGHT = (80, 85, 90, 95, 120, 150, 80)
_MAX_QUANTITY = 12

_CITIES = (
    "Amsterdam", "Antwerp", "Barcelona", "Bari", "Bilbao", "Bologna", "Bordeaux", "Bremen",
    "Brno", "Bruges", "Cork", "Dresden", "Dublin", "Florence", "Gdansk", "Genoa", "Ghent",
    "Gothenburg", "Graz", "Hamburg", "Helsinki", "Krakow", "Leipzig", "Lille", "Linz", "Lisbon",
    "Ljubljana", "Lyon", "Malaga", "Milan", "Naples", "Nantes", "Porto", "Riga", "Rotterdam",
    "Seville", "Tallinn", "Turin", "Utrecht", "Vilnius",
)  # fmt: skip
_CATEGORY_NAMES = (
    "Audio", "Baby", "Bags", "Bakery", "Bath", "Bedding", "Bikes", "Books", "Camping",
    "Cleaning", "Coffee and tea", "Cookware", "Crafts", "Dairy", "Garden", "Hair care",
    "Jackets", "Kitchen appliances", "Lighting", "Office supplies", "Pet food", "Phones",
    "Running", "Shoes", "Skin care", "Snacks", "Tools", "Toys", "Travel", "Wine",
)  # fmt: skip


def draw(*parts: object) -> int:
    """A 128-bit number that depends only on `parts`."""
    text = "/".join(str(part) for part in parts)
    return int.from_bytes(hashlib.md5(text.encode(), usedforsecurity=False).digest(), "big")


def add_months(month: date, count: int) -> date:
    index = month.year * 12 + month.month - 1 + count
    return date(index // 12, index % 12 + 1, 1)


def _spread(weights: list[int], slots: int) -> list[int]:
    """For each slot, the index it belongs to. Heavier indexes own more slots."""
    total = sum(weights)
    owners: list[int] = []
    running = 0
    for index, weight in enumerate(weights):
        running += weight
        owners.extend([index] * (running * slots // total - len(owners)))
    return owners


@dataclass(frozen=True)
class Edit:
    """One step of generated write traffic."""

    writer: int
    store_id: int
    category_id: int
    month: date
    amount: Decimal
    stale: bool
    """Send an outdated version on purpose, so that this write must be refused."""


@dataclass(frozen=True)
class Retail:
    seed: int
    size: str

    @property
    def sales_lines(self) -> int:
        return SALES_LINES[self.size]

    @property
    def description(self) -> str:
        return f"retail v{GENERATOR_VERSION} size={self.size} seed={self.seed}"

    @cached_property
    def months(self) -> list[date]:
        return [add_months(FIRST_MONTH, n) for n in range(TARGET_MONTHS)]

    def stores(self) -> list[tuple[int, str]]:
        return [
            (n + 1, f"{_CITIES[n % len(_CITIES)]} {n // len(_CITIES) + 1}") for n in range(STORES)
        ]

    def categories(self) -> list[tuple[int, str]]:
        return [(n + 1, name) for n, name in enumerate(_CATEGORY_NAMES)]

    @cached_property
    def _store_weights(self) -> list[int]:
        return [50 + draw(self.seed, "store", n) % 101 for n in range(STORES)]

    @cached_property
    def _category_weights(self) -> list[int]:
        return [50 + draw(self.seed, "category", n) % 101 for n in range(CATEGORIES)]

    @cached_property
    def _price_cents(self) -> list[int]:
        return [500 + draw(self.seed, "price", n) % 9_500 for n in range(CATEGORIES)]

    def _promoted(self, category: int, month: int) -> bool:
        return draw(self.seed, "promotion", category, month) % 8 == 0

    def _day_weight(self, day: date) -> int:
        months_open = (day.year - FIRST_MONTH.year) * 12 + day.month - FIRST_MONTH.month
        season = _MONTH_WEIGHT[day.month - 1] * _WEEKDAY_WEIGHT[day.weekday()]
        return season * (100 + months_open)

    def _days(self, months: int) -> list[date]:
        end = add_months(FIRST_MONTH, months)
        return [FIRST_MONTH + timedelta(n) for n in range((end - FIRST_MONTH).days)]

    def load_sales(self, conn: duckdb.DuckDBPyConnection, table: str) -> None:
        """Create or replace `table` with the sales lines, in date order."""
        days = self._days(SALES_MONTHS)
        lookups: dict[str, list[tuple[Any, ...]]] = {
            "store_slot(slot int, store_id int)": [
                (slot, n + 1) for slot, n in enumerate(_spread(self._store_weights, _STORE_SLOTS))
            ],
            "category_slot(slot int, category_id int, cents int)": [
                (slot, n + 1, self._price_cents[n])
                for slot, n in enumerate(_spread(self._category_weights, _CATEGORY_SLOTS))
            ],
            "day_slot(slot int, day date, month int)": [
                (slot, days[n], (days[n].year - 2024) * 12 + days[n].month - FIRST_MONTH.month)
                for slot, n in enumerate(_spread([self._day_weight(d) for d in days], _DAY_SLOTS))
            ],
            "promotion(category_id int, month int, promoted boolean)": [
                (c + 1, m, self._promoted(c, m))
                for c in range(CATEGORIES)
                for m in range(SALES_MONTHS)
            ],
        }
        for definition, rows in lookups.items():
            name = definition.partition("(")[0]
            conn.execute(f"create or replace temp table {definition}")
            columns = len(rows[0])
            # One statement with lists is far faster than one insert per row.
            conn.execute(
                f"insert into temp.{name} select "
                + ", ".join(f"unnest(${n + 1})" for n in range(columns)),
                [list(column) for column in zip(*rows, strict=True)],
            )
        lines = self.sales_lines
        conn.execute(
            f"""
            create or replace table {table} as
            with drawn as (
              select i as line_id,
                     i * {_DAY_SLOTS} // {lines} as day_slot,
                     md5_number_lower('{self.seed}/line/' || i) as a,
                     md5_number_upper('{self.seed}/line/' || i) as b
              from range({lines}) lines(i)
            )
            select line_id::bigint as line_id,
                   day as sold_on,
                   store_id,
                   category_id,
                   (case when promoted then units + units // 2 else units end)::int as quantity,
                   (0.01 * (cents * percent * (case when promoted then 80 else 100 end)
                     // 10000)::decimal(10, 0))::decimal(10, 2) as unit_price
            from (
              select line_id, day, store_id, c.category_id, cents, promoted,
                     1 + (b % {_MAX_QUANTITY})::bigint as units,
                     80 + (b // 1000 % 41)::bigint as percent
              from drawn
              join temp.day_slot d on d.slot = day_slot
              join temp.store_slot s on s.slot = a % {_STORE_SLOTS}
              join temp.category_slot c on c.slot = a // {_STORE_SLOTS} % {_CATEGORY_SLOTS}
              join temp.promotion p on p.category_id = c.category_id and p.month = d.month
            )
            """
        )

    def checksum(self, conn: duckdb.DuckDBPyConnection, table: str) -> str:
        """Depends on every value in every row, but not on row order."""
        row = conn.execute(
            f"select count(*), sum(md5_number_lower(concat_ws('|', line_id, sold_on, store_id,"
            f" category_id, quantity, unit_price))::hugeint) from {table}"
        ).fetchone()
        if row is None:
            raise AssertionError("an aggregate always returns a row")
        return f"{row[0]}:{row[1]}"

    def targets(self) -> Iterator[tuple[int, int, date, Decimal]]:
        """A starting target for every store, category and month: expected sales, give or take."""
        sales_total = sum(self._day_weight(day) for day in self._days(SALES_MONTHS))
        month_weight = dict.fromkeys(self.months, 0)
        for day in self._days(TARGET_MONTHS):
            month_weight[day.replace(day=1)] += self._day_weight(day)
        divisor = sales_total * sum(self._store_weights) * sum(self._category_weights) * 2
        for m, month in enumerate(self.months):
            for c, category_weight in enumerate(self._category_weights):
                # Average cents per line, times two to stay in whole numbers.
                per_line = self._price_cents[c] * (_MAX_QUANTITY + 1)
                if self._promoted(c, m):
                    per_line = per_line * 120 // 100
                base = self.sales_lines * month_weight[month] * category_weight * per_line
                for s, store_weight in enumerate(self._store_weights):
                    percent = 90 + draw(self.seed, "target", s, c, m) % 26
                    cents = base * store_weight * percent // (divisor * 100)
                    yield s + 1, c + 1, month, Decimal(max(1, round(cents / 1000)) * 10)

    def edits(
        self, count: int, *, writers: int, cells: int | None = None, stale_percent: int = 0
    ) -> Iterator[Edit]:
        """Write traffic. A small `cells` makes the writers meet on the same rows."""
        for n in range(count):
            where = draw(self.seed, "edit", n)
            cell = where % (cells or STORES * CATEGORIES * TARGET_MONTHS)
            yield Edit(
                writer=n % writers,
                store_id=cell // CATEGORIES % STORES + 1 if cells is None else 1,
                category_id=cell % CATEGORIES + 1,
                month=self.months[cell // (CATEGORIES * (STORES if cells is None else 1)) % 36],
                amount=Decimal(1 + where // 10**9 % 500_000).scaleb(-2),
                stale=draw(self.seed, "stale", n) % 100 < stale_percent,
            )
