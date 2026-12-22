"""How many days does rework really add, comparing like with like?

`rework.py` compares every reworked case with every touchless one. Vendors differ
in how long their invoices take anyway, and in how often they need rework, so part
of that gap has nothing to do with rework. Here each case is compared only with
touchless cases of the same vendor:

    extra days = median(reworked) - median(touchless), per vendor,
                 averaged over vendors, weighted by reworked cases

A vendor counts if it has at least five cases on both sides. The interval comes
from drawing vendors at random 1,000 times. Total days are extra days times all
completed cases with that step. Steps overlap, so the totals must not be added up.

The clock can stop at the last event of a case or at its last clearing. That matters:
some cases are finished and opened again months later, for example to cancel an
invoice. Up to the last event, all of that time counts as delay. With the clock
stopped at the last clearing, only steps before it count, and the ranking changes.

This is still a comparison and not proof of cause: within one vendor, difficult
orders may take longer and need rework for the same reason.

Run: python src/like_for_like.py   ->   results/like_for_like.json
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import duckdb
import numpy as np

from activities import REWORK_ACTIVITIES

MIN_CASES = 5
DRAWS = 1000


def load(con: duckdb.DuckDBPyConnection, events: str, cases: str, clock: str = "last_event") -> list[tuple]:
    """(vendor, order month, rework steps, days) for completed cases with clean dates."""
    steps = ", ".join(f"'{a}'" for a in REWORK_ACTIVITIES)
    counted = "event_index < cut" if clock == "last_clearing" else "true"
    end = "any_value(cleared)" if clock == "last_clearing" else "max(timestamp)"
    return con.execute(f"""
        with usable as (
            select case_id,
                   max(event_index) filter (where activity = 'Clear Invoice') as cut,
                   arg_max(timestamp, event_index) filter (where activity = 'Clear Invoice') as cleared
            from read_parquet('{events}')
            group by case_id
            having bool_or(activity = 'Clear Invoice')
               and not bool_or(extract(year from timestamp) not in (2018, 2019))
        ), f as (
            select case_id,
                   list(distinct activity) filter (where activity in ({steps}) and {counted}) as rework,
                   epoch({end} - min(timestamp)) / 86400.0 as days,
                   strftime(min(timestamp), '%Y-%m') as month
            from read_parquet('{events}') join usable using (case_id)
            group by case_id
        )
        select c.vendor, f.month, coalesce(f.rework, []), f.days
        from f join read_parquet('{cases}') c using (case_id)
    """).fetchall()


def compare(rows: list[tuple], step: str | None = None, by_month: bool = False) -> dict:
    """Extra days for cases with ``step`` (or any rework), raw and like for like."""
    clean, reworked = defaultdict(list), defaultdict(list)
    for vendor, month, steps, days in rows:
        group = (vendor, month) if by_month else vendor
        if not steps:
            clean[group].append(days)
        elif step is None or step in steps:
            reworked[group].append(days)
    everyone = [d for ds in reworked.values() for d in ds]
    raw = np.median(everyone) - np.median([d for ds in clean.values() for d in ds])

    groups = sorted(g for g in reworked if len(reworked[g]) >= MIN_CASES and len(clean.get(g, [])) >= MIN_CASES)
    if not groups:
        return {"cases": len(everyone), "raw_days": round(float(raw), 1), "compared": 0}
    n = np.array([len(reworked[g]) for g in groups], float)
    gap = np.array([np.median(reworked[g]) - np.median(clean[g]) for g in groups])
    days = float((n * gap).sum() / n.sum())
    rng = np.random.default_rng(2019)
    draws = rng.integers(0, len(groups), (DRAWS, len(groups)))
    low, high = np.percentile((n[draws] * gap[draws]).sum(1) / n[draws].sum(1), [2.5, 97.5])
    return {
        "cases": len(everyone), "raw_days": round(float(raw), 1),
        "raw_total_days": round(len(everyone) * float(raw)),
        "compared": int(n.sum()), "groups": len(groups),
        "days": round(days, 1), "low": round(float(low), 1), "high": round(float(high), 1),
        "total_days": round(len(everyone) * days),
    }


# Shown in this order everywhere. Each has at least 1,000 comparable cases.
SHOWN = [
    "Remove Payment Block", "Change Quantity", "Change Price", "Cancel Invoice Receipt",
    "Vendor creates debit memo", "Change Approval for Purchase Order", "Change Delivery Indicator",
]


def analyse(rows: list[tuple]) -> dict:
    steps = {a: compare(rows, a) for a in SHOWN}
    return {
        "completed_cases": len(rows),
        "any_rework": compare(rows),
        "any_rework_same_month": compare(rows, by_month=True),
        "steps": {a: r for a, r in steps.items() if r.get("groups", 0) >= 1},
    }


def main() -> None:
    con = duckdb.connect()
    report = {clock: analyse(load(con, "data/events.parquet", "data/cases.parquet", clock))
              for clock in ("last_event", "last_clearing")}
    Path("results").mkdir(exist_ok=True)
    Path("results/like_for_like.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")

    for clock, part in report.items():
        a, m = part["any_rework"], part["any_rework_same_month"]
        print(f"Clock stops at the {clock.replace('_', ' ')}. Any rework: +{a['raw_days']} days against all "
              f"touchless cases, +{a['days']} [{a['low']}, {a['high']}] against the same vendor "
              f"({a['compared']:,} of {a['cases']:,} cases), +{m['days']} same vendor and month")
        for name, r in part["steps"].items():
            print(f"  {name:36}{r['cases']:8,}  raw {r['raw_days']:+6.1f}  same vendor {r['days']:+6.1f} "
                  f"[{r['low']}, {r['high']}]  total {r['total_days']:,}")
        print()


if __name__ == "__main__":
    main()
