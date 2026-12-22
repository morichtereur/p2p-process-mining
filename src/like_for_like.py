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


def load(con: duckdb.DuckDBPyConnection, events: str, cases: str) -> list[tuple]:
    """(vendor, order month, rework steps, days) for completed cases with clean dates."""
    steps = ", ".join(f"'{a}'" for a in REWORK_ACTIVITIES)
    return con.execute(f"""
        with f as (
            select case_id,
                   list(distinct activity) filter (where activity in ({steps})) as rework,
                   epoch(max(timestamp) - min(timestamp)) / 86400.0 as days,
                   strftime(min(timestamp), '%Y-%m') as month
            from read_parquet('{events}')
            group by case_id
            having bool_or(activity = 'Clear Invoice')
               and not bool_or(extract(year from timestamp) not in (2018, 2019))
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

    groups = [g for g in reworked if len(reworked[g]) >= MIN_CASES and len(clean.get(g, [])) >= MIN_CASES]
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


def main() -> None:
    rows = load(duckdb.connect(), "data/events.parquet", "data/cases.parquet")
    steps = {a: compare(rows, a) for a in REWORK_ACTIVITIES}
    # A step needs enough cases and vendors before its number means anything.
    steps = {a: r for a, r in steps.items() if r.get("groups", 0) >= 15 and r["compared"] >= 1000}
    report = {
        "completed_cases": len(rows),
        "any_rework": compare(rows),
        "any_rework_same_month": compare(rows, by_month=True),
        "steps": dict(sorted(steps.items(), key=lambda kv: -kv[1]["total_days"])),
    }
    Path("results").mkdir(exist_ok=True)
    Path("results/like_for_like.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")

    a, m = report["any_rework"], report["any_rework_same_month"]
    print(f"Any rework: +{a['raw_days']} days against all touchless cases, "
          f"+{a['days']} [{a['low']}, {a['high']}] against the same vendor "
          f"({a['compared']:,} of {a['cases']:,} cases), +{m['days']} same vendor and month\n")
    print(f"{'':36}{'cases':>8}{'raw':>8}{'like for like':>20}{'total days':>12}{'raw total':>12}")
    for name, r in report["steps"].items():
        print(f"{name:36}{r['cases']:8,}{r['raw_days']:+8.1f}{r['days']:+8.1f} [{r['low']:.1f}, {r['high']:.1f}]"
              .ljust(74) + f"{r['total_days']:10,}{r['raw_total_days']:12,}")


if __name__ == "__main__":
    main()
