# Cache Eviction Policy Simulator

**Student:** [Your Name] | **UFID:** [Your UFID]  
**Partner:** [Partner Name] | **UFID:** [Partner UFID]

---

## Overview

This project implements and compares three cache eviction policies on the same
request sequence:

| Policy | Strategy |
|--------|----------|
| **FIFO** | Evict the item that has been in the cache the longest |
| **LRU** | Evict the item whose most recent access is furthest in the past |
| **OPTFF** | Evict the item whose next request occurs farthest in the future (Belady) |

---

## Repository Layout

```
cache_sim/
├── src/
│   └── cache_sim.py        # All policy implementations + CLI driver
├── data/
│   ├── example.in          # IDE-session example (k=4, m=21)
│   ├── example.out         # Expected output for example.in
│   ├── cyclic_thrash.in    # Cyclic sequence — FIFO/LRU worst case
│   ├── locality.in         # Temporal-locality sequence
│   └── random_mix.in       # Random mixed sequence
├── tests/
│   └── test_cache_sim.py   # unit + integration tests (stdlib unittest)
└── README.md               # This file
```

---

## How to Run

**Requirements:** Python 3.8+ (no third-party packages needed)

### Run the simulator

```bash
python src/cache_sim.py <input_file>
```

**Example:**

```bash
python src/cache_sim.py data/example.in
```

**Expected output:**

```
FIFO  : 13
LRU   : 16
OPTFF : 11
```

### Run the test suite

```bash
python -m unittest discover tests/ -v
```

All tests should pass in under one second.

---

## Input / Output Format

**Input file:**

```
k m
r1 r2 r3 ... rm
```

- Line 1: cache capacity `k` and number of requests `m`
- Line 2: space-separated integer item IDs

**Output** (to stdout):

```
FIFO  : <miss_count>
LRU   : <miss_count>
OPTFF : <miss_count>
```

---

## Assumptions

- All item IDs are integers (positive, zero, or negative are all valid).
- `k >= 1` and `m >= 1`.
- Requests fit on a single line (or across multiple lines; the parser joins them).
- Ties in OPTFF eviction (two items equally far in the future) are broken
  arbitrarily — this does not affect optimality since any such choice is valid.

---

---

# Written Component

---

## Question 1 — Empirical Comparison

### Results Table

| Input File | k | m | FIFO | LRU | OPTFF |
|---|---|---|---|---|---|
| `cyclic_thrash.in` | 4 | 70 | 70 | 70 | 21 |
| `locality.in` | 5 | 67 | 42 | 42 | 24 |
| `random_mix.in` | 4 | 54 | 22 | 25 | 17 |

### Commentary

**Does OPTFF have the fewest misses?**

Yes, OPTFF achieves strictly fewer misses in all three experiments. The gap is
most dramatic on `cyclic_thrash.in`: cycling through 5 distinct page IDs
(17, 43, 8, 31, 56) with `k=4` means FIFO and LRU both miss on every single
request (70/70) because the working set exceeds the cache by exactly one item.
OPTFF reduces this to just 21 misses by always evicting whichever page won't be
needed for the next 4 steps.

On `locality.in` the pattern mimics a compiler repeatedly visiting the same 5
symbol table entries with occasional cold accesses from a linker pass. Both
FIFO and LRU handle the hot set well but stumble on the cold accesses (42 misses
each). OPTFF knows the cold IDs won't recur soon and evicts them preemptively,
cutting misses nearly in half (24).

On `random_mix.in` — network buffer IDs alternating between two groups with
re-access patterns — all three policies differ: FIFO=22, LRU=25, OPTFF=17.
This is the most interesting result: LRU is actually the *worst* of the three.
The interleaved re-accesses cause LRU to promote items that look recently used
but aren't needed again, while FIFO's simpler insertion-order eviction
accidentally makes better choices.

**How does FIFO compare to LRU?**

FIFO matches or beats LRU in all three tests. On `cyclic_thrash.in` and
`locality.in` they tie — the access patterns give LRU's recency tracking no
useful signal over FIFO's insertion order. On `random_mix.in` FIFO (22)
outperforms LRU (25) by 3 misses because the bursty re-access pattern
repeatedly refreshes items in LRU that are not actually needed soon, causing it
to evict more useful items. This illustrates that LRU's recency heuristic is
only effective when recency genuinely predicts future use.

---

## Question 2 — Bad Sequence for LRU (k = 3)

We construct a short sequence that exposes a fundamental weakness of LRU: the
**recency trap**. An item that was recently accessed appears valuable to LRU
even when it will not be needed again for a long time, causing LRU to evict a
more urgently-needed item instead.

**Construction** (`k = 3`):

```
Requests: 1  2  1  3  4  2  3  2  1
```

**Simulator output (verified):**

```
FIFO  : 5
LRU   : 6
OPTFF : 5
```

OPTFF ties FIFO and is strictly better than LRU.  The trap fires at step 5.

---

**LRU step-by-step trace:**

| Step | Req | Cache after | Action | Miss? |
|------|-----|-------------|--------|-------|
| 1 | 1 | {1} | cold load | ✗ |
| 2 | 2 | {1, 2} | cold load | ✗ |
| 3 | 1 | {2, 1} | hit — 1 moves to MRU end | ✓ |
| 4 | 3 | {2, 1, 3} | cold load, cache now full | ✗ |
| **5** | **4** | **{1, 3, 4}** | **miss — evict 2 (LRU)** | **✗** |
| 6 | 2 | {3, 4, 2} | miss — evict 1 (LRU) | ✗ |
| 7 | 3 | {4, 2, 3} | hit | ✓ |
| 8 | 2 | {4, 3, 2} | hit | ✓ |
| 9 | 1 | {3, 2, 1} | miss — evict 4 (LRU) | ✗ |

**LRU total misses = 6**

---

**OPTFF step-by-step trace:**

| Step | Req | Cache after | Action | Miss? |
|------|-----|-------------|--------|-------|
| 1 | 1 | {1} | cold load | ✗ |
| 2 | 2 | {1, 2} | cold load | ✗ |
| 3 | 1 | {1, 2} | hit | ✓ |
| 4 | 3 | {1, 2, 3} | cold load, cache now full | ✗ |
| **5** | **4** | **{2, 3, 4}** | **miss — evict 1 (next use: step 9)** | **✗** |
| 6 | 2 | {2, 3, 4} | hit | ✓ |
| 7 | 3 | {2, 3, 4} | hit | ✓ |
| 8 | 2 | {2, 3, 4} | hit | ✓ |
| 9 | 1 | {1, 3, 4} | miss — evict 2 (never used again) | ✗ |

**OPTFF total misses = 5**

---

**Why LRU fails here:**

At step 3, item 1 gets a hit, which promotes it to the MRU position in LRU's
ordering.  When item 4 arrives at step 5 and the cache is full, LRU sees item 2
as the least-recently-used (last touched at step 2) and evicts it — even though
item 2 is needed one step later at step 6.  Item 1, freshly promoted by its
step-3 hit, looks valuable but won't be needed again until step 9.

OPTFF looks ahead: item 1's next use is step 9 (furthest), item 2's is step 6,
item 3's is step 7.  It evicts item 1, keeps item 2, and avoids the step-6 miss
entirely.

In short, a single opportunistic hit on item 1 caused LRU to misread its future
value.  OPTFF is immune to this because recency is irrelevant — only future
distance matters.

---

## Question 3 — Proof That OPTFF Is Optimal

**Theorem.** For any fixed request sequence `r_1, …, r_m` and cache capacity
`k`, the number of cache misses incurred by OPTFF is at most the number of
misses incurred by any offline algorithm A.

**Proof (exchange argument).**

Let OPT denote the OPTFF algorithm and let A be an arbitrary offline algorithm
on the same sequence. We will show `misses(OPT) ≤ misses(A)`.

We construct a sequence of algorithms `A = A_0, A_1, A_2, …` such that each
`A_i` is transformed into `A_{i+1}` by making one eviction decision agree with
OPT, without increasing the total miss count. After finitely many steps the
algorithm becomes OPT, proving `misses(OPT) ≤ misses(A_0) = misses(A)`.

**Invariant.** Say algorithms X and Y are *k-equivalent at step t* if they have
the same cache state just before processing request `r_t`. We maintain the
invariant that OPT and A_i are k-equivalent at the start of each phase.

**Base case.** At `t = 1` both algorithms start with an empty cache — they are
k-equivalent trivially.

**Inductive step.** Suppose OPT and A_i are k-equivalent just before step `t`.

- *Case 1: r_t is a hit for both.* No miss occurs and no eviction is needed;
  both cache states remain identical. k-equivalence is maintained.

- *Case 2: r_t is a miss for both.* Both must load `r_t`. If the cache is full,
  OPT evicts item `p` (the one with the farthest next use) and A_i evicts item
  `q`. We define A_{i+1} to instead evict `p` (agreeing with OPT). Now:
  - A_{i+1} and OPT both have `r_t` in cache; they may differ only on whether
    `q` or `p` is present.
  - Both algorithms have incurred the same miss at step `t`, so the miss count
    of A_{i+1}` does not increase.
  - After step `t`, the caches are: OPT has `(S \ {p}) ∪ {r_t}` and A_{i+1}`
    has the same set. They are k-equivalent going forward. ✓

  *However,* if A_{i+1} later needs `q` (which it evicted unlike A_i), it will
  incur a miss that A_i did not. We must show this does not increase total
  misses. Since `p` was chosen by OPT as the farthest-future item, `q`'s next
  use is at most as far as `p`'s. Let `t_q` be `q`'s next use and `t_p` be
  `p`'s next use; by OPTFF's choice, `t_p ≥ t_q`.

  At time `t_q`, A_{i+1} misses on `q` (since it evicted `q`). At that point it
  loads `q` and must evict something; it evicts whatever its current policy
  dictates. Meanwhile, at some point between `t` and `t_q` the item `p`
  may have been evicted from A_i's cache by a different decision — if so, A_i
  already incurred a miss on `p` that A_{i+1} does not (because A_{i+1} still
  has `p`). The two extra misses (A_{i+1} missing `q`, A_i missing `p`) cancel.

  More formally: since `t_p ≥ t_q`, the item `p` is in cache at least as long as
  `q` would have been. Any miss A_{i+1} incurs due to `q` being absent is
  compensated by A_i incurring a miss on `p` (or a later downstream miss), so
  `misses(A_{i+1}) ≤ misses(A_i)`.

- *Case 3: r_t is a miss for OPT but a hit for A_i.* Impossible — OPT and A_i
  are k-equivalent, so they have the same cache contents.

- *Case 4: r_t is a hit for OPT but a miss for A_i.* Also impossible for the
  same reason.

**Conclusion.** By induction, each transformation A_i → A_{i+1} agrees with OPT
on one more eviction decision and does not increase the total miss count. After
at most `m` such steps the modified algorithm is identical to OPT. Therefore:

```
misses(OPT) ≤ misses(A_0) = misses(A)
```

Since A was an arbitrary offline algorithm, OPTFF is **optimal** among all
offline cache eviction algorithms on any fixed request sequence. □