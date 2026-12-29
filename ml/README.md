# Did learning from historical defects change the inspection list?

**Keep the station rule for this simulation.** Both methods chose the same parts for 6,026 of 6,144 inspection slots. In the 118 replacements, logistic regression found 19 defective parts that the rule missed and gave up 21 the rule would have found. The model also needs a fully labeled history.

[Plan fixed before fitting](https://github.com/Senhong-Wang/shiftcheck/blob/fbecc09acc8c42b17ddb83ab51adf11f9f4a5c41/ml/protocol.md) · [Per-seed results](paired.csv) · [Allocation and audit](compare.py) · [Tests](test_compare.py)

## What changed at the cutoff?

In seed 4101, shift 59, the two methods agreed on seven parts. The final slot came down to **69 N** of measured difference between two presses. The historical means put press B's normal force 70.64 N above A's. Subtracting that offset made the A part the more unusual reading. The model applied a smaller adjustment, 66.08 N, and selected the B part.

```text
Seed 4101 | shift 59 | 7 of 8 picks shared
Rule adjustment for press B: subtract 70.64 N
Model adjustment for press B: subtract 66.08 N
Model only | part 11641 | press B | 1115 N | clear
Rule only | part 11682 | press A | 1046 N | defective
```

This example was selected after the comparison to explain a loss. Replay it with `python -m ml.report --explain 4101 59`. For a gain on the same simulated line, change the shift to `62`. The command prints only the differing parts and their audit outcomes.

## How often did it matter?

Each of 32 new seeds produces a separate history and evaluation period. Each policy gets eight slots per shift. **Gain** is rule misses minus model misses, so a positive value favors the model. The mean, range and win counts refer to the 32 paired differences. All other counts are pooled across those runs.

| Window | Checks per policy | Defects | Rule misses | Model misses | Mean gain | Range | Wins / ties / losses |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| all | 6,144 | 5,976 | 3,331 | 3,333 | -0.0625 | -2 to +2 | 5 / 19 / 8 |
| stable | 4,096 | 3,940 | 1,987 | 1,989 | -0.0625 | -2 to +2 | 4 / 21 / 7 |
| drift | 2,048 | 2,036 | 1,344 | 1,344 | +0.0000 | -1 to +2 | 1 / 29 / 2 |

| Window | Replaced slots | Defects gained | Defects lost | Net gain |
| --- | ---: | ---: | ---: | ---: |
| all | 118 | 19 | 21 | -2 |
| stable | 113 | 17 | 19 | -2 |
| drift | 5 | 2 | 2 | +0 |

The stable window covers shifts 49–64. In shifts 65–72, press B's sensor acquires a +65 N offset. The two windows contain different parts. For a direct drift comparison on identical parts, see the [original replay](../README.md#how-the-experiment-works).

The previously published seed `20261229` is separate. Both policies inspected the same 192 parts, found 99 of 216 defects and missed 117. The CSV includes that example and all 32 fresh seeds, with three rows per seed. The `all` row already includes both windows.

## Why the rankings look similar

The [SQL rule](../rank.sql) subtracts each press's historical mean. The classifier gets the same two measurements, force and station, plus historical defect labels during training. It has no interaction term. Once the standardization is folded into the coefficients, its score is

```text
intercept + a × force + b × indicator(press B)
```

For positive `a`, sorting by this score is equivalent to subtracting `−b/a` from B's force before sorting. The model can learn a different offset between presses but still orders parts on the same press by force. Neither input reveals a scratch. The experiment gives little reason to pay for historical labels just to estimate the offset on this simulator. It cannot establish how either policy performs on real equipment.

## Reproduce

From the repository root, use Python 3.12 in a separate environment. On Windows PowerShell, activate with `.\.venv\Scripts\Activate.ps1`.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r ml/requirements.txt
python -m ml.report --explain 4101 59
python -m ml.report
python -m unittest -v ml.test_compare
python -m ml.report --check
```

The [protocol](protocol.md) fixes the seeds, model and scoring. The scaler and classifier fit once per seed using shifts 1–48. The allocation function rejects label keys outside that history. It freezes both lists before the scorer sees any evaluation labels. Tied scores favor lower part IDs.

`--check` compares the regenerated CSV, tables and example with this report. Use `--write` to replace only the CSV after an intentional change. The original [standard-library baseline](../README.md#reproduce-the-result) remains available without the model dependencies.
