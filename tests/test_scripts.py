"""Run the analysis scripts on a tiny log, so a library update cannot break them unnoticed."""

import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from conftest import ROOT

from ingest import CASE_SCHEMA, EVENT_SCHEMA

FLOW = ["Create Purchase Order Item", "Record Goods Receipt", "Vendor creates invoice",
        "Record Invoice Receipt", "Clear Invoice"]


@pytest.fixture(scope="module")
def small_log(tmp_path_factory):
    folder = tmp_path_factory.mktemp("log")
    (folder / "data").mkdir()
    (folder / "output").mkdir()
    cases, events = [], []
    for i in range(400):
        case_id, activities = f"c{i}", list(FLOW)
        if i % 3 == 0:
            activities.insert(4, "Remove Payment Block")
        if i == 5:                                     # invoice exists before the order
            activities = ["Vendor creates invoice", "Create Purchase Order Item", *FLOW[1:2], *FLOW[3:]]
        cases.append({name: None for name in CASE_SCHEMA.names} | {
            "case_id": case_id, "purchase_doc": case_id, "vendor": f"v{i % 2}", "vendor_name": f"v{i % 2}",
            "item_category": "3-way match, invoice after GR", "gr_based_inv_verif": True, "goods_receipt": True})
        for k, activity in enumerate(activities):
            events.append({"case_id": case_id, "event_index": k, "activity": activity,
                           "timestamp": datetime(2018, 1, 1, tzinfo=timezone.utc) + timedelta(days=10 * k),
                           "resource": "user_1", "user": "user_1", "cumulative_net_worth_eur": 1.0})
    pq.write_table(pa.Table.from_pylist(cases, CASE_SCHEMA), folder / "data/cases.parquet")
    pq.write_table(pa.Table.from_pylist(events, EVENT_SCHEMA), folder / "data/events.parquet")
    return folder


@pytest.mark.parametrize("script, expected", [
    ("variants.py", "Distinct variants: 3"),
    ("touchless.py", "266 (66.5%)"),
    ("rework.py", "Remove Payment Block"),
    ("rework_touches.py", "Reworked, completed cases: 134"),
    ("sequence_violations.py", "maverick=1 "),
    ("like_for_like.py", "+10.0"),
])
def test_script_runs(small_log, script, expected):
    result = subprocess.run([sys.executable, str(ROOT / "src" / script)], cwd=small_log,
                            capture_output=True, text=True, env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
    assert result.returncode == 0, result.stderr
    assert expected in result.stdout
