"""The README and the detailed findings must match results/like_for_like.json."""

import json

from conftest import ROOT

README = (ROOT / "README.md").read_text(encoding="utf-8")
FINDINGS = (ROOT / "docs/findings.md").read_text(encoding="utf-8")
R = json.loads((ROOT / "results/like_for_like.json").read_text(encoding="utf-8"))


def test_every_step_in_the_readme_matches():
    shown = 0
    for name, r in R["steps"].items():
        if f"| {name} |" not in README:
            continue
        shown += 1
        row = (f"| {name} | {r['cases']:,} | +{r['raw_days']} | **+{r['days']}** | ")
        assert row in README, name
        assert f"{r['total_days']:,}" in README, name
    assert shown == 5


def test_every_step_in_the_findings_matches():
    for name, r in R["steps"].items():
        assert (f"| {name} | {r['cases']:,} | +{r['raw_days']} | **+{r['days']}** | "
                f"{r['low']} to {r['high']} |") in FINDINGS, name


def test_the_headline_matches():
    a = R["any_rework"]
    assert f"**{a['raw_days']} days** longer" in README
    assert f"it is **{a['days']} days**" in README
