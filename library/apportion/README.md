# Integer budget allocation

[share.emp](share.emp) returns one item's share of a common budget across five ordered rows. It uses 31 Profile 1 cells, 264 bytes including the header, no output buffer and 123 steps per success. It returns its answer in the scalar result. [Emit](emit.py) · [Check](check.py) · [Natural-number proof](Share.lean)

## Page contract

The input contains 21 unsigned 64-bit little-endian words. The first is the budget. Each of the five successive groups contains a positive row total n, a nonnegative penalty d and two cumulative endpoints l and h with 0 ≤ l ≤ h ≤ n.

Given the remaining budget R, reserve b = floor(Rn/(n+d)). Debit b and add floor(bh/n) − floor(bl/n) to the result. Check all rows even after the budget is exhausted. A residual budget or a zero total traps with status 37. Reversed or out-of-range endpoints and arithmetic overflow trap with status 33.

A row with zero penalty spends the entire remaining budget. Supply (1,0,0,0) for unused slots **after** that row. Padding before exhaustion changes the calculation. The denominator n+d and product Rn must each fit. The product can overflow even if the mathematical quotient fits. Budget 2⁶³ and first row (2,0,0,2) illustrate that rejection.

## Across requests

To obtain a distribution, preserve the same initial budget and the same row totals and penalties across all item queries. In each row the item intervals must partition [0,n) in order. Interval boundaries can differ between rows. This is a caller obligation. The kernel cannot see other requests, so it cannot reject a gap or duplicate across requests.

The [Lean argument](Share.lean) shows that differences of floors telescope across a partition, that the debited budget bounds the allocation, and that shares plus the residual equal the original budget. Endpoint products fit whenever Rn fits. The proof uses exact natural numbers. The [checks](checks.json) compare native execution with an independent Rust evaluator, the Python evaluator and a separate integer recurrence.

For a budget of 17 and five rows of total 5 with penalties (5,5,5,5,0), the row budgets are (8,4,2,1,2). Use the same intervals [0,1), [1,3), [3,5) in each row. The three results are 1, 7 and 9. Rounding each width separately loses mass.

From the Emperor root run the following commands. Add `--rust` to the second command for the Windows reference evaluator.

```sh
python -O tools/build.py
python -O library/apportion/check.py
lean library/apportion/Share.lean
```

[RoBird's native score check](https://github.com/KirtusJ/RoBird/tree/main/english) uses this operation with a nonzero ticket floor supplied separately by the caller.
