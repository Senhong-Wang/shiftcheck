# Fixed-budget comparison plan

Can historical defect labels improve the choice of eight inspections per shift? This plan fixes the comparison before fitting the model. The simulator and SQL baseline are from [35bf20d](https://github.com/Senhong-Wang/shiftcheck/tree/35bf20d31d0fbe1de54db191d1333dc2611051e6).

## Runs

- Keep the published seed `20261229` as a separate worked example. Its baseline results are already known.
- Evaluate **all 32 seeds from 4100 through 4131**. Fit a new model per seed. Both methods see identical parts and measurements for each seed.
- Use shifts 1–48 as history. Evaluate shifts 49–72 as one block and separately for shifts 49–64 and 65–72. Keep the simulator's +65 N offset on B from shift 65 onward.
- Select eight parts within each shift, or all parts if fewer are available. Resolve ties by ascending part ID. No slots move across shifts.

## Decisions

1. **Station rule.** Rank by measured force minus the corresponding station's historical mean, using the existing SQL query.
2. **Logistic regression.** Use measured force and a binary indicator for station B. Standardize both columns using the historical rows. Fit an intercept and L2-regularized logistic regression with scikit-learn, `C=1`, `solver="lbfgs"`, `tol=1e-9`, `max_iter=500` and no class weighting. Rank by the decision score.

Only logistic regression uses historical labels. Assume the historical batch was fully audited. Freeze both rankings before consulting evaluation outcomes. No refitting during the drift period, no parameter search and no changes to the simulator.

## Reporting

The primary result is the mean paired difference in misses per 24-shift run, computed as **rule misses minus model misses**. Positive favors the model. Include wins, ties, losses and the range across seeds. Report the two time windows separately.

For each window, tally inspections, defects, misses, changed slots and defects gained or lost when switching methods. A changed slot counts a replacement once. Confirm that gains minus losses reproduce the paired difference. Keep the full per-seed results even if the learned model performs worse.

These are repetitions of a known simulator. They cannot establish effectiveness on a real line or isolate the effect of drift from differences in the parts produced during the two windows.
