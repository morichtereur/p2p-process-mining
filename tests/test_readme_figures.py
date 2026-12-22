"""The README and the detailed findings must match the files in results/."""

import json

from conftest import ROOT

README = (ROOT / "README.md").read_text(encoding="utf-8")
FINDINGS = (ROOT / "docs/findings.md").read_text(encoding="utf-8")
R = json.loads((ROOT / "results/like_for_like.json").read_text(encoding="utf-8"))
K = json.loads((ROOT / "results/cancelled_invoices.json").read_text(encoding="utf-8"))


def test_every_step_in_the_readme_matches():
    shown = 0
    for name, r in R["last_event"]["steps"].items():
        if f"| {name} |" not in README:
            continue
        shown += 1
        assert (f"| {name} | {r['cases']:,} | +{r['raw_days']} | **+{r['days']}** | {r['total_days']:,} | "
                f"{R['last_clearing']['steps'][name]['total_days']:,} |") in README, name
    assert shown == 5


def test_every_step_in_the_findings_matches():
    for part in R.values():
        for name, r in part["steps"].items():
            assert (f"| {name} | {r['cases']:,} | +{r['raw_days']} | **+{r['days']}** | "
                    f"{r['low']} to {r['high']} |") in FINDINGS, name


def test_the_headline_matches():
    a, b = R["last_event"]["any_rework"], R["last_clearing"]["any_rework"]
    assert f"**{a['raw_days']} days** longer" in README
    assert f"it is **{a['days']} days**" in README
    assert f"({b['days']} instead of {a['days']} days" in README


def test_the_two_clocks_name_the_steps_the_readme_says():
    def first(clock):
        return max(R[clock]["steps"].items(), key=lambda kv: kv[1]["total_days"])[0]

    assert first("last_event") == "Cancel Invoice Receipt"
    assert first("last_clearing") == "Remove Payment Block"


def test_cancelled_invoices_match():
    after = K["when"]["After clearing"]
    assert f"{after['items'] / K['items']:.0%} of them had already been cleared" in README
    assert f"Ten of {K['vendors']} vendors account for {K['top_share']:.0%}" in README
    for v in K["top_vendors"]:
        assert f"| {v['vendor']} | {v['items']} | {v['share']:.1%} |" in FINDINGS
