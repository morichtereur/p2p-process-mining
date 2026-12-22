# Findings in detail

The [README](../README.md) has the summary. Every number comes from `data/*.parquet` with the script named next to it.

## What the log actually contains

Two things worth knowing before designing any analysis:

- **Effectively one company.** The dataset description mentions 60 subsidiaries,
  but the log holds 4 company IDs and 99.6% of cases sit under `companyID_0000`.
  Cross-subsidiary benchmarking is not available here.
- **Timestamps run 1948–2020** despite covering orders submitted in 2018. The
  outliers are data errors and need an explicit filter — their prevalence is
  itself a finding worth reporting rather than quietly dropping.

Dimensions that do carry signal:

- `item_category` — the match type (`3-way match, invoice before GR` is 87.8%)
- `user` — `batch_*` identifies automated steps, so the touchless rate is
  directly measurable rather than estimated (9.8% of events are batch)
- `Remove Payment Block` fires 57,136 times — a rework loop visible in the raw
  activity counts before any mining

### 1. Variant analysis — findings

A variant is a case's ordered sequence of activities. No "designed" path was
assumed up front — the most frequent variant defines the happy path
empirically, and everything else is deviation from it.

![Cumulative share of cases covered as more variants are included, on a log-scaled variant rank axis](../assets/variant_coverage.png)

| | |
|---|---|
| Distinct variants | 11,973 |
| Cases on the single most common variant | 50,286 (**20.0%**) |
| Variants needed for 50% of cases | 7 |
| Variants needed for 90% of cases | 232 |
| Variants needed for 99% of cases | 9,456 |
| Singleton variants (1 case each) | 9,030 (75.4% of all variants, 3.6% of cases) |

Only one in five cases follows the process's own most common path — the
remaining 80% is spread across a tail almost 12,000 variants long, three
quarters of which occur exactly once. That tail is the real shape of the
process; the "happy path" is a minority case.

The top two variants are close in frequency but differ in a way that matters:

| Rank | Share | Sequence |
|---|---|---|
| 1 | 20.0% | Create PO Item → **Vendor creates invoice** → **Record GR** → Record Invoice Receipt → Clear Invoice |
| 2 | 12.2% | Create PO Item → **Record GR** → **Vendor creates invoice** → Record Invoice Receipt → Clear Invoice |

Rank 1 records the invoice before the goods receipt; rank 2 does it the other
way round. Together they're 32.2% of all cases, and the split is really a
preview of analysis step 4 (sequence violations) — whether "invoice before
GR" counts as a control violation or as a legitimate second happy path
depends on `gr_based_inv_verif` at the case level, not on variant frequency
alone.

Also visible in the top 10: `Remove Payment Block` shows up in several
variants (rank 4, 7, and 8 — 3.2–4.5% of cases each), i.e. rework is common
enough to form its own recognizable variants rather than being rare noise.

### 2. Touchless rate — findings

First definition tried — "no event in the case has a human (`user_*`)
resource" — was degenerate: 92% of `Create Purchase Order Item` events alone
carry a human user, since a buyer has to click "create" even on the most
routine order. That gives a touchless rate of **0.0%** and measures nothing;
resource type isn't the right signal.

Used instead: split the 42 activities into the expected PO-to-pay flow
(create → approve → receive → invoice → clear, including SRM's normal state
transitions) and everything that only fires on deviation (payment blocks,
cancellations, quantity/price/approval changes, subsequent invoices, debit
memos, SRM exception states — full list in `src/touchless.py`). A case is
touchless if it's **complete** (reaches `Clear Invoice`) and never fires a
rework activity.

| | |
|---|---|
| Cases reaching `Clear Invoice` (complete) | 183,677 (73.0%) |
| Touchless of complete cases (the STP rate) | 116,174 (**63.2%**) |

By match type (`item_category`), completed cases only:

| Match type | n | Touchless rate |
|---|---|---|
| 3-way match, invoice before GR | 173,698 | 63.4% |
| 3-way match, invoice after GR | 9,676 | 63.4% |
| 2-way match | 303 | 0.0% |

The 2-way match row isn't a real finding — it's an artifact of the
definition. All 303 of those cases fire `Change Approval for Purchase Order`,
which the rework list treats as a deviation everywhere else, but for 2-way
match it looks structural (100% incidence on a tiny n), i.e. a mandatory
approval step for that match type rather than an exception. Worth a per-type
rework list if this path gets pursued further; flagged here rather than
quietly folded into the headline number.

By vendor (top 10 by completed-case volume), touchless rate ranges from
**40.5%** (vendorID_0136, n=10,598) to **80.9%** (vendorID_0103, n=3,855) — a
2x spread among high-volume vendors, suggesting the rework rate is at least
partly a vendor-data-quality problem, not just a process-design one.

![Touchless rate for the 15 highest-volume vendors, sorted low to high, with the two lowest highlighted](../assets/touchless_by_vendor.png)

### 3. Rework cost — findings

Reuses the rework-activity list from step 2. Cycle time is `max(timestamp) -
min(timestamp)` per case; only **completed** cases are used (an in-flight
case's duration is censored, not real), and 260 of those are additionally
dropped for a corrupt timestamp (the 1948/1993/2001/2008/2020 sentinel dates
— see [What the log actually contains](#what-the-log-actually-contains)).
That leaves 183,417 cases for the duration analysis.

**How often, by activity** (share of all 251,734 cases):

| Activity | Cases | Share |
|---|---|---|
| Remove Payment Block | 55,839 | 22.2% |
| Change Quantity | 17,590 | 7.0% |
| Change Price | 11,224 | 4.5% |
| Delete Purchase Order Item | 8,839 | 3.5% |
| Cancel Invoice Receipt | 6,471 | 2.6% |
| Vendor creates debit memo | 5,988 | 2.4% |
| Change Approval for Purchase Order | 4,377 | 1.7% |
| *(17 more, each <1.2%)* | | |
| **Any rework activity** | **90,339** | **35.9%** |

**What it costs** (median cycle time, completed + clean-timestamp cases):

| | n | Median | Mean | p90 |
|---|---|---|---|---|
| Touchless | 116,012 | 71.3d | 76.1d | 120.1d |
| Reworked | 67,405 | 90.9d | 96.6d | 149.0d |

Reworked cases take **19.6 days** longer at the median, roughly 27% more than the
touchless baseline. The first pass at "which rework type costs the most"
picked five activities by eye; extending that to *all* eighteen rework
activities with at least 30 comparable cases gives:

| Rework activity | n | Median | vs. touchless |
|---|---|---|---|
| *(touchless baseline)* | 116,012 | 71.3d | — |
| SRM: Transfer Failed (E.Sys.) | 42 | 304.7d | +233.4d |
| SRM: Deleted | 103 | 170.1d | +98.8d |
| Block Purchase Order Item | 163 | 149.9d | +78.7d |
| Cancel Invoice Receipt | 5,909 | 128.3d | +57.1d |
| Change Approval for Purchase Order | 1,933 | 120.0d | +48.7d |
| Change Quantity | 12,742 | 101.0d | +29.8d |
| Change Price | 9,036 | 93.2d | +21.9d |
| Remove Payment Block | 50,522 | 90.1d | +18.8d |
| *(10 more, each n<400 or delta<+15d)* | | | |

The rarest steps (n=42 to 163) have the largest penalties, so treat their exact size with caution.

**This table is not the cost of rework.** It compares every reworked case with every touchless one, and vendors
differ in how long their invoices take anyway. The next section compares like with like.

#### Like for like

`src/like_for_like.py` compares each reworked case only with touchless cases of the same vendor. 64,629 of the 67,405
reworked cases have at least five cases on both sides. The interval comes from drawing vendors at random 1,000 times.

![Extra days per rework step, against all touchless items and within the same vendor](../assets/rework_days.png)

| Rework step | Cases | Raw | Same vendor | 95% interval | Total days, same vendor | Total days, raw |
|---|---|---|---|---|---|---|
| Any rework | 67,405 | +19.6 | **+6.2** | 4.0 to 8.8 | | |
| Cancel Invoice Receipt | 5,909 | +57.1 | **+50.3** | 40.2 to 62.1 | **296,936** | 337,154 |
| Remove Payment Block | 50,522 | +18.8 | **+5.4** | 2.7 to 8.5 | 272,609 | 950,164 |
| Vendor creates debit memo | 5,629 | +37.1 | **+35.7** | 27.7 to 44.2 | 201,176 | 208,746 |
| Change Quantity | 12,742 | +29.8 | **+7.6** | 5.5 to 9.9 | 97,078 | 379,367 |
| Change Price | 9,036 | +21.9 | **+7.9** | 4.9 to 11.1 | 71,197 | 198,014 |
| Change Approval for Purchase Order | 1,933 | +48.7 | **+28.7** | 4.3 to 69.6 | 55,406 | 94,187 |
| Change Delivery Indicator | 1,893 | +27.8 | **+13.8** | 10.5 to 17.5 | 26,161 | 52,539 |

- About two thirds of the 19.6 days is vendor mix. Comparing the same vendor in the same month gives +7.6 days.
- **An earlier version of this page drew the wrong conclusion.** It said the frequent steps matter least because each
  one is cheap. It never multiplied by the number of cases: on the raw figures, removing payment blocks is by far the
  largest item with 950,164 days. Only the like-for-like figures put cancelled invoices in first place, with a ninth
  of the cases.
- The steps overlap, so the totals must not be added up. 5,150 cases have both a cancelled invoice receipt and a debit
  memo: that is one problem and not two.
- The intervals for cancelled invoices and payment blocks overlap once multiplied by cases, so first and second place
  are not certain. What is certain is the gap per case.

**By vendor** (top 15 by completed-case volume, min. 200 cases): rework rate
ranges from 14.6% to 59.5%, but the cycle-time *penalty* when rework does
happen is mostly flat (0–12 days) — with one outlier: `vendorID_0127` has a
middling 20.6% rework rate but a **47.2-day** penalty, more than double any
other vendor in the top 15. A below-average frequency of rework that costs
far more than everyone else's when it does happen is a different problem
than the high-frequency/low-cost pattern above, and points at this specific
vendor relationship rather than the process design. Full table in
`output/rework_by_vendor.parquet`.

### 4. Sequence violations — findings

First cut compared `item_category`'s label ("invoice before GR" / "invoice
after GR") directly to actual event order and called any mismatch a
violation — 91.8% of "invoice before GR" cases came up violating, which is
implausible for what's supposedly the norm case. Checking `item_category`
against the case-level `gr_based_inv_verif` flag showed they're a 1:1
encoding of the same thing:

    invoice before GR  <=>  gr_based_inv_verif = false
    invoice after GR   <=>  gr_based_inv_verif = true

So the field is a **system control setting** — whether invoice verification
is gated on goods receipt — not a claim about when the vendor's invoice
happens to arrive. Only `gr_based_inv_verif = true` cases have an actual rule
that can be broken; `gr_based_inv_verif = false` cases have no such rule, so
an invoice recorded before GR there is normal operation, not a violation.

**Control check** — does `Record Invoice Receipt` ever precede
`Record Goods Receipt` when the system requires GR first (`gr_based_inv_verif
= true`)?

| | |
|---|---|
| Comparable cases | 11,076 |
| Violations | **0** (0.00%) |

The first invoice is never recorded before the first goods receipt. That is all this check can say: it looks at the
first of each. Counted over the whole case and leaving out cancellations, 191 of 10,373 cases (1.8%) have at some
point more invoice receipts than goods receipts. That can be legitimate, for example two part invoices for one
delivery, so it is a list to look at and not a list of violations.

**Descriptive cross-check** (not a violation, since `gr_based_inv_verif =
false` imposes no order): across both 3-way-match categories, how often does
the vendor's invoice (`Vendor creates invoice`, an event SAP doesn't control)
arrive before goods receipt is recorded?

| | |
|---|---|
| Comparable cases | 208,701 |
| Invoice arrives first | 127,488 (61.1%) |
| Same day, order unknown | 43,084 (20.6%) |
| GR recorded first | 38,129 (18.3%) |

The log stamps every vendor invoice at 23:59, so on the same day the order cannot be known. An earlier version counted
these cases as "GR first". The same applies to the two most common variants: part of rank 2 may really be rank 1.

**Maverick buying** — `Create Purchase Order Item` after the vendor's invoice
already existed:

| | |
|---|---|
| Comparable cases | 209,686 |
| Maverick cases | 3,444 (**1.6%**) |
| Median delay | PO raised 11.5 days after the invoice already existed |

No policy field in the log makes this acceptable. Three things matter before calling it a control gap:

- 1,143 of the 3,444 items, a third, come from **one vendor**.
- 590 are on 2-way match framework orders, where ordering after the invoice looks like the normal way of working.
- The 3,444 items belong to 1,266 purchase orders, so there are fewer decisions behind it than items.

### 5. Grounded narrative generation + eval — findings

Everything above is a number. This step asks a different question: can an
LLM turn a case's raw event log into a plain-English narrative a controls
report could use — and can that narrative's claims be checked, not just
trusted?

The eval design leans on something most LLM-grounding evals don't have: a
**fully structured source**. Checking whether a citation into a PDF is
faithful needs a human or a judge model, because the source is free text.
Here the source is the exact event log this project already computed —
so a citation is either a real `(activity, timestamp)` pair on that case,
or it isn't. No judgment call required.

**Setup:** 12 cases (4 touchless, 4 reworked, 4 maverick-buying — drawn
from steps 2-4's own labeled sets), sent to two models —
`claude-haiku-4-5` and `claude-sonnet-5` — with the same system prompt and
`output_config.format` (structured outputs) forcing a JSON schema of
`{narrative, citations: [{claim, activity, timestamp}]}`. Structured outputs
guarantee syntactically valid JSON on both models, which is deliberate: it
removes "did the model even produce parseable output" as a variable, so the
eval measures grounding, not JSON luck.

**What broke first, before any grounding question:** the first run crashed
on a case with 120 events — `max_tokens=1024` cut the response off mid-JSON.
One case in the sample (`2000000016_00001`) has 250 events, an extreme
outlier even by this log's standards. Fixed by raising `max_tokens` to 4096;
the real lesson is that a "small" narrative task can still need real output
budget once the input scales with an outlier case, and structured outputs
don't protect against truncation — they only guarantee the shape *if* the
model finishes.

**Grounding result:**

| | |
|---|---|
| Citations checked | 186 |
| Grounded (real event on that case) | 186 (**100.0%**) |
| Parse failures | 0 |

100% held across both models and all three categories, including the
250-event outlier. That's a real result, not a rounding artifact of a small
sample — but it's also a ceiling effect worth naming honestly: copying an
exact string out of a provided context, under a JSON schema that forces the
shape, is close to the easiest thing a current model can be asked to do.
This eval demonstrates that structured-data grounding is solved for *this*
task shape; it says nothing about harder claims (arithmetic over the log,
comparisons across cases, causal explanation) that a stricter eval would
need to probe separately.

**Where the two models actually differ — cost and elaboration, not accuracy:**

| Model | Cost (12 cases) | Avg. output | Grounding |
|---|---|---|---|
| `claude-haiku-4-5` | $0.0492 | 378 tokens | 100.0% |
| `claude-sonnet-5` | $0.1731 | 892 tokens | 100.0% |

Sonnet 5 writes noticeably longer, more detailed narratives (2.4x the output
tokens) at 3.5x the cost — and zero grounding advantage on this task. For a
"generate a checkable narrative" workload specifically, that's a real
model-selection finding: Haiku 4.5 is the better default, and reaching for
the larger model would be paying for elaboration, not for correctness.

Example narrative (`claude-sonnet-5`, case `2000000005_00001`, a reworked
case with a cancelled-and-redone invoice receipt):

> The purchase order item was created and immediately approved and ordered
> via SRM on 2018-01-08, with the vendor creating both an invoice and a
> debit memo the same day. Goods were received on 2018-01-19, and a first
> invoice receipt was recorded and cleared in April 2018. Several months
> later, in August 2018, that invoice receipt was cancelled and a new
> invoice receipt was recorded and cleared within minutes, closing out the
> case.

Every date and activity in that paragraph traces to a cited, verified event
— `output/narrative_eval.parquet` has the full per-citation check for all
24 narratives.
