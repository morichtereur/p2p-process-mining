"""The comparison must see through vendor mix, and still find rework that costs time."""

from like_for_like import compare

BLOCK = "Remove Payment Block"


def rows(vendor, days, steps, n, month="2018-01"):
    return [(vendor, month, steps, days + i % 3) for i in range(n)]


def test_a_gap_that_is_only_vendor_mix_disappears():
    """Slow vendor with much rework, quick vendor with little. Rework itself costs nothing."""
    log = (rows("slow", 100, [BLOCK], 90) + rows("slow", 100, [], 10)
           + rows("quick", 50, [BLOCK], 10) + rows("quick", 50, [], 90))
    result = compare(log)
    assert result["raw_days"] == 50
    assert result["days"] == 0


def test_a_real_delay_is_found_in_full():
    log = [r for v, base in (("a", 40), ("b", 80)) for r in rows(v, base, [], 30) + rows(v, base + 12, [BLOCK], 30)]
    assert compare(log)["days"] == 12


def test_vendors_without_both_kinds_of_cases_are_left_out():
    log = rows("a", 40, [], 30) + rows("a", 50, [BLOCK], 30) + rows("only-rework", 500, [BLOCK], 200)
    result = compare(log)
    assert result["cases"] == 230
    assert result["compared"] == 30
    assert result["days"] == 10


def test_one_step_is_compared_with_untouched_cases_not_with_other_rework():
    log = rows("a", 40, [], 30) + rows("a", 45, [BLOCK], 30) + rows("a", 90, ["Cancel Invoice Receipt"], 30)
    assert compare(log, "Cancel Invoice Receipt")["days"] == 50
    assert compare(log, BLOCK)["days"] == 5
