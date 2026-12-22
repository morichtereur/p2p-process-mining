# P2P Process Mining

[![tests](https://github.com/morichtereur/p2p-process-mining/actions/workflows/test.yml/badge.svg)](https://github.com/morichtereur/p2p-process-mining/actions/workflows/test.yml)

**How a real purchase-to-pay process ran, from 1.6 million SAP events, and how many days rework really adds.**

![Directly-follows map of the P2P process, core flow in navy and rework paths in coral](assets/process_map.png)

## Results

**The process map shows one path. The log shows 11,973.** Only **20.0%** of 251,734 order items take the most common one. Seven paths cover half of all items, 232 cover 90%.

**63.2% of completed items need no rework.** My first definition, no person involved, gave 0.0%, because a buyer creates almost every order. The figure now depends on which [24 of the 42 activities](src/activities.py) count as rework.

**Rework looks three times as slow as it is.** Items with rework take **19.6 days** longer at the median. Compared with items of the same vendor, it is **6.2 days**. The rest is vendor mix: some vendors are slower anyway and also need more rework.

![Extra days per rework step, against all touchless items and within the same vendor](assets/rework_days.png)

| | Items | Extra days, raw | Extra days, same vendor | Total days, same vendor | Total up to last clearing |
|---|---|---|---|---|---|
| Remove Payment Block | 50,522 | +18.8 | **+5.4** | 272,609 | 244,613 |
| Change Quantity | 12,742 | +29.8 | **+7.6** | 97,078 | 87,532 |
| Change Price | 9,036 | +21.9 | **+7.9** | 71,197 | 71,303 |
| Cancel Invoice Receipt | 5,909 | +57.1 | **+50.3** | 296,936 | 165,832 |
| Vendor creates debit memo | 5,629 | +37.1 | **+35.7** | 201,176 | 185,881 |

**Where to start depends on the goal.** The two right-hand columns differ only in where the clock stops, and they name a different winner:

- **To speed the process up: payment blocks.** Few days each, but on more than a quarter of all completed items.
- **To get invoices right the first time: cancelled invoices.** 37% of them had already been cleared and were opened again, at the median 128 days after they were recorded. That is a quality problem more than waiting time. Ten of 608 vendors account for 31% of the items, and all 5,909 items come from 2,139 occasions (one vendor on one day).

[Try both clocks yourself](https://morichtereur.github.io/process-mining-demo/)

**Controls.** Where goods receipt is required first, the first invoice never comes before it (0 of 11,076). **1.6%** of items got their order only after the vendor's invoice existed, and a third of those come from one vendor.

**Case descriptions by a model.** Two models described 12 cases. All 186 citations point to a real event. The larger model cost 3.5 times as much and was no more accurate.

[All findings in detail](docs/findings.md), including conclusions I had to correct.

## Limits

- **A comparison and not proof of cause.** Within one vendor, a difficult order may take longer and need rework for the same reason.
- **Cycle time is not effort.** It includes waiting for the payment date. The log has no working hours.
- **The ranking is not robust.** It changes with the end point of the measurement. The gap per item and the effect of vendor mix hold either way (5.6 instead of 6.2 days up to the last clearing).
- **Effectively one company.** 99.6% of the items belong to one of four company codes.
- **Dates only for vendor invoices.** They are all stamped 23:59, so on the same day the order of invoice and goods receipt is unknown.
- **The citation check is narrow.** It proves that a cited event exists, not that every sentence about it is right.

## Data

[BPI Challenge 2019](https://data.4tu.nl/articles/dataset/BPI_Challenge_2019/12715853/1): purchase orders of a multinational coatings company, exported from SAP and published for research. Not in git (695 MB). After ingest, cases (251,734), purchasing documents (76,349) and activities (42) match the published figures.

## Run it

    python3 -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    # download BPI_Challenge_2019.xes into data/
    mkdir -p output
    python src/ingest.py                # XES to Parquet, about 22 s
    python src/variants.py              # paths
    python src/touchless.py             # items without rework
    python src/rework.py                # rework, raw comparison
    python src/like_for_like.py         # rework, same vendor
    python src/cancelled_invoices.py    # when and where invoices are cancelled
    python src/sequence_violations.py   # controls
    python src/charts.py

    pip install pytest && pytest tests/ # small synthetic log, no download needed

`src/explain_case.py` and `src/eval_narratives.py` call the Anthropic API and need a key.

**Stack:** Python, DuckDB, Polars, NumPy, matplotlib, NetworkX, Anthropic API

[gbs-business-case](https://github.com/morichtereur/gbs-business-case) builds a business case on these measurements.

MIT licence. Built by [Moritz Richter](https://www.linkedin.com/in/moritz-richter-28297119a/) · Finance & Strategy Consultant · Zürich · [Portfolio](https://morichtereur.github.io/)
