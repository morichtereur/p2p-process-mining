"""Where do cancelled invoice receipts come from, and when are they cancelled?

`like_for_like.py` puts cancelled invoices first among the rework steps. This looks
inside that group. The split that matters is whether the invoice had already been
cleared when it was cancelled: before that it is a correction on the way, after
that a finished item is opened again.

Also counted are occasions, meaning one vendor on one day. Clerks cancel many items
of one invoice or one order together, so there are far fewer decisions than items.

Run: python src/cancelled_invoices.py   ->   results/cancelled_invoices.json
"""

from __future__ import annotations

import json
from pathlib import Path

import duckdb

from like_for_like import MIN_CASES, compare, load

STEP = "Cancel Invoice Receipt"
WHEN = {False: "Before clearing", True: "After clearing"}
TOP = 10


def cancellations(con: duckdb.DuckDBPyConnection, events: str, cases: str) -> list[dict]:
    """One row per completed case with a cancelled invoice receipt, first cancellation only."""
    found = con.execute(f"""
        with e as (
            select case_id, activity, timestamp, event_index from read_parquet('{events}')
        ), usable as (
            select case_id from e group by case_id
            having bool_or(activity = 'Clear Invoice') and bool_or(activity = '{STEP}')
               and not bool_or(extract(year from timestamp) not in (2018, 2019))
        ), first as (
            select case_id, min(event_index) as cut, arg_min(timestamp, event_index) as cancelled
            from e join usable using (case_id) where activity = '{STEP}' group by case_id
        )
        select c.vendor, case_id, strftime(any_value(cancelled), '%Y-%m-%d') as day,
               bool_or(activity = 'Clear Invoice' and event_index < cut) as cleared,
               bool_or(activity = 'Record Invoice Receipt' and event_index > cut) as recorded_again,
               epoch(any_value(cancelled)
                     - max(timestamp) filter (where activity = 'Record Invoice Receipt' and event_index < cut)) / 86400.0 as days
        from e join first using (case_id) join read_parquet('{cases}') c using (case_id)
        group by c.vendor, case_id
    """)
    names = [d[0] for d in found.description]
    return [dict(zip(names, row)) for row in found.fetchall()]


def median(values: list[float]) -> float | None:
    values = sorted(v for v in values if v is not None)
    if not values:
        return None
    mid = len(values) // 2
    return round(values[mid] if len(values) % 2 else (values[mid - 1] + values[mid]) / 2, 1)


def main() -> None:
    con = duckdb.connect()
    paths = "data/events.parquet", "data/cases.parquet"
    rows, found = load(con, *paths), cancellations(con, *paths)

    completed: dict[str, int] = {}
    for vendor, *_ in rows:
        completed[vendor] = completed.get(vendor, 0) + 1

    # Touchless cases stay as they are, cancelled ones are labelled by when it happened.
    ids = {r["case_id"]: r["cleared"] for r in found}
    days = dict(con.execute(f"""select case_id, epoch(max(timestamp) - min(timestamp)) / 86400.0
                                from read_parquet('{paths[0]}') group by case_id""").fetchall())
    touchless = [r for r in rows if not r[2]]
    labelled = touchless + [(r["vendor"], "", [WHEN[r["cleared"]]], days[r["case_id"]]) for r in found]

    groups = {}
    for cleared, name in WHEN.items():
        part = [r for r in found if r["cleared"] == cleared]
        if not part:
            continue
        like = compare(labelled, name)
        groups[name] = {
            "items": len(part), "occasions": len({(r["vendor"], r["day"]) for r in part}),
            "days_until_cancelled": median([r["days"] for r in part]),
            "recorded_again": round(sum(r["recorded_again"] for r in part) / len(part), 3),
            **{k: like.get(k) for k in ("compared", "days", "low", "high", "total_days")},
        }

    vendors = {}
    for r in found:
        vendors.setdefault(r["vendor"], []).append(r)
    ranked = sorted(vendors.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    clean = {}
    for vendor, _, _, d in touchless:
        clean.setdefault(vendor, []).append(d)
    top = []
    for vendor, part in ranked[:TOP]:
        base = clean.get(vendor, [])
        extra = None
        if len(base) >= MIN_CASES:
            extra = round(median([days[r["case_id"]] for r in part]) - median(base), 1)
        top.append({
            "vendor": vendor, "items": len(part), "share": round(len(part) / completed[vendor], 3),
            "occasions": len({r["day"] for r in part}),
            "days_until_cancelled": median([r["days"] for r in part]),
            "after_clearing": round(sum(r["cleared"] for r in part) / len(part), 3),
            "extra_days": extra,
        })

    report = {
        "items": len(found), "completed_cases": len(rows), "vendors": len(vendors),
        "occasions": len({(r["vendor"], r["day"]) for r in found}),
        "top_share": round(sum(v["items"] for v in top) / len(found), 3),
        "when": groups, "top_vendors": top,
    }
    Path("results").mkdir(exist_ok=True)
    Path("results/cancelled_invoices.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
