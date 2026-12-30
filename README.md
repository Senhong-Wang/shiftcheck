# ShiftCheck

**216 defective parts. 192 inspections. Why would a perfect ranking still miss 44?**

A fictional assembly line can inspect eight parts at the end of each shift. Shift 49 has 18 defective parts. At least ten will escape inspection. Shift 61 has only five. Its three spare slots arrive too late to help.

[**Try the inspection planner**](https://senhong-wang.github.io/shiftcheck/) · [Read the SQL](rank.sql) · [Audit each shift](results/shifts.csv) · [Model comparison](ml/README.md) · [中文说明](ZH.md)

![Inspection capacity over 24 shifts. Of 216 defective parts, 172 fit within the limits and 44 exceed them. Twenty slots cannot transfer to busier shifts.](results/capacity.svg)

Pooling all checks suggests a lower bound of 24 misses. The per-shift limit strands 20 slots on quieter shifts. Even an inspector who knows every label in advance would miss **44**. The chart shows this best case. The results below use only information available before inspection to rank the parts.

## Which eight parts should be checked?

Two presses have different normal operating forces. The simplest rule sorts by peak force. A second rule subtracts each press's historical mean before sorting. On the same **4,852 simulated parts** across 24 evaluation shifts, this change found **23 more defects** with the same 192 inspections.

| Selection | Found | Missed | Miss rate |
| --- | ---: | ---: | ---: |
| Uniform sample (expected) | 8.6 | 207.4 | 96.0% |
| Highest force | 76 | 140 | 64.8% |
| Highest excess over station mean | 99 | 117 | 54.2% |
| Perfect ordering (bound) | 172 | 44 | 20.4% |

Of the 117 misses under the adjusted rule, 44 are unavoidable at this capacity. The remaining 73 measure the gap to perfect ordering. Some defects leave no signal in the force measurement, so that gap is an upper bound on potential improvement.

Increasing the limit from 8 to [12 per shift](https://senhong-wang.github.io/shiftcheck/?slots=12) costs **96 more checks** and catches **18 more defects** with the adjusted rule. Even with 288 checks for 216 defects, 15 defects exceed their own shift's limit. [Inspect the full budget sweep](results/budgets.csv) before choosing a cutoff.

## Would a trained model do better?

On the original run, logistic regression chose exactly the same 192 parts as the station rule. Across **32 new simulated runs** with eight slots per shift, the model won five times, tied 19 times and lost eight times. It replaced 118 inspections, gaining 19 defects and losing 21. The simpler rule needs no historical defect labels.

[Replay the decision over the eighth slot](ml/README.md) or inspect the [per-seed results](ml/paired.csv). The comparison keeps the two input measurements fixed and trains on earlier shifts only.

## Reproduce the result

Use Python 3.12 with SQLite 3.37 or newer. The baseline below runs locally with the standard library. The [optional classifier](ml/README.md#reproduce) uses scikit-learn.

```sh
git clone https://github.com/Senhong-Wang/shiftcheck.git
cd shiftcheck
python report.py
python report.py --budget 12
python report.py --budget 4 --seed 91
python -m unittest -v
python report.py --check
```

The first run prints the table and a sensor drift experiment. Changing the budget or seed only prints a new report. Use `python report.py --write` to rebuild the CSVs, SVG and [planner data](docs/data.js) from the defaults.

### Explore the shifts

Open `docs/index.html` in a browser after cloning. Choose **Try 12 per shift**, switch between adjusted and raw force, then select a column with a tap or the arrow keys. Each block represents one defective part. A striped block means the rule missed it. The chart replays the Python audit for each limit from 0 to 24.

The planner works offline. On a web server the address also records the limit, rule and shift for sharing. [CI](.github/workflows/check.yml) regenerates the data and [tests the interface](browser/test_planner.py) against both CSVs. To run these optional checks in a fresh Python 3.12 environment, use

```sh
python -m pip install -r browser/requirements.txt
python -m playwright install --only-shell chromium
python -W error -m unittest -v browser.test_planner
```

## How the experiment works

1. **Simulate the line.** The [generator](simulation.py) creates 72 consecutive shifts of 160–240 parts, alternating between presses A and B. The nominal forces are 1,000 N and 1,070 N. Each part independently has a 3% chance of misalignment and a 1% chance of a scratch. Either makes the part defective. Misalignment adds 65 N and scratches leave no force signal. Measurement noise is Gaussian with a standard deviation of 26 N. The seed is `20261229`.
2. **Freeze the reference.** Shifts 1–48 supply the mean force per station. Only shifts 49–72 count toward the results. The [SQL query](rank.sql) ranks parts within each shift, breaking ties by part ID. Only measurements enter SQLite. Both rules can see the full batch at shift end.
3. **Audit afterwards.** The [scorer](shiftcheck.py) joins the rankings with separate simulated outcomes. If a shift has N parts, D defects and K slots, it inspects S = min(K, N) parts. Uniform sampling without replacement misses D × (N − S) / N defects in expectation. Perfect ordering misses max(0, D − S). Sum misses across shifts and divide by total defects to get the miss rate.
4. **Stress the reference.** From shift 65 onward, B's reading rises 65 N without a change in the underlying defects. Replaying the same parts with this offset disabled reduces the adjusted rule's misses in the last eight shifts from **38 to 35** out of 65. The historical mean can become stale.

The [tests](test_shiftcheck.py) check split boundaries, unseen stations, duplicate IDs, invalid readings, missing outcomes, tied scores, empty or oversized budgets and the exact sampling expectation on a small enumerated batch.

## Limits

The simulator makes high force informative by design. All outcomes are known for scoring, inspections are assumed perfect, every defect has equal cost and slots expire each shift. A real line may lack labels on unchecked parts and may need decisions before a shift ends. The numbers describe this simulation only.

Developed with AI coding assistance. The simulator, ranking query, tests and reports are included for inspection.
