#!/usr/bin/env python3
"""Paired per-case percentile bootstrap CI for the whole-route Hit@1 gate.

Spec (candidate for pre-registration; reuses 合同H04 engineering proposal with
the recorded seed deviation): d_i = B_i - A_i per case over the frozen 120;
statistic = mean(d); case-paired resample with replacement, 100000 iterations,
numpy default_rng(seed=20261130) PCG64, chunked generation (no 100000x120 resident
matrix); CI = 2.5%/97.5% percentiles of the replicate means with linear
interpolation (R-7, the numpy.percentile method="linear" definition).
Main gate: lower > 0 strictly (lower == 0 is NOT positive).
Never resamples steps; never splits A/B pairs; no seed/method selection after seeing data.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np

N_ITER = 100_000
SEED = 20261130
CHUNK = 5_000


def percentile_linear(sorted_vals, q):
    """R-7 / numpy default: pos = q*(n-1); linear interpolation on sorted values."""
    n = len(sorted_vals)
    pos = q * (n - 1)
    lo = int(np.floor(pos))
    hi = min(lo + 1, n - 1)
    frac = pos - lo
    return float(sorted_vals[lo] * (1 - frac) + sorted_vals[hi] * frac)


def paired_bootstrap(d, seed=SEED, n_iter=N_ITER, chunk=CHUNK):
    d = np.asarray(d, dtype=np.int8)
    n = d.size
    rng = np.random.default_rng(seed)  # PCG64; BitGenerator recorded in prereg
    reps = np.empty(n_iter, dtype=np.float64)
    done = 0
    while done < n_iter:
        m = min(chunk, n_iter - done)
        idx = rng.integers(0, n, size=(m, n))       # paired whole rows: never split A/B
        reps[done:done + m] = d[idx].mean(axis=1)   # mean per replicate, chunked
        done += m
    reps.sort()
    return float(d.mean()), percentile_linear(reps, 0.025), percentile_linear(reps, 0.975), reps


def analyse(d_table):
    """d_table: list of (case_id, a_hit, b_hit) with a,b in {0,1} over the frozen 120."""
    d_table = sorted(d_table, key=lambda r: r[0])  # primary-key normalization before draws
    cases = [c for c, _, _ in d_table]
    assert len(cases) == 120, f"CI is defined on the frozen 120, got {len(cases)}"
    assert len(cases) == len(set(cases)), "duplicate case rows"
    expected = json.loads((Path(__file__).resolve().parents[1] / 'evidence/CASES_120.json').read_text())
    if set(cases) != set(expected):
        raise ValueError('CASE_SET_DIFFERS_FROM_FROZEN_120')
    assert all(a in (0, 1) and b in (0, 1) for _, a, b in d_table), "non-binary hits"
    d = np.array([b - a for _, a, b in d_table], dtype=np.int8)
    assert np.isin(d, (-1, 0, 1)).all(), "non-binary hit values"
    counts = {k: 0 for k in ("n00", "n01", "n10", "n11")}
    for _, a, b in d_table:
        counts["n%d%d" % (a, b)] += 1
    mean_d, lo, hi, reps = paired_bootstrap(d)
    verdict = ("HARNESS_GAIN_PROVEN" if lo > 0 else
               "NOT_PROVEN_lower_eq_0" if lo == 0 else "NOT_PROVEN")
    return {
        "n_cases": len(d_table), "seed": SEED, "iterations": N_ITER, "chunk": CHUNK,
        "rng": "numpy.random.default_rng PCG64", "numpy_version": np.__version__,
        "quantile_definition": "percentile of replicate means, linear interpolation R-7",
        "mean_delta": mean_d, "delta_pct_points": mean_d * 100,
        "ci95": [lo, hi], "counts": counts, "main_gate": "ci_lower_strictly_gt_0",
        "verdict": verdict,
        "analysis_status": "OFFLINE_CANDIDATE_NOT_FORMAL",
        "formal_gain_verdict_allowed": False,
        "descriptive_no_inference": ["reaction_hit1_micro over 515", "enzyme_ec_hit1 over 374"],
        "_reps_first_last": [float(reps[0]), float(reps[-1])],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", required=True, help="TSV: case_id, a_hit, b_hit (0/1)")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    table = []
    with open(args.pairs, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            a, b = int(r["a_hit"]), int(r["b_hit"])
            if a not in (0, 1) or b not in (0, 1):
                print("REJECT: non-binary hit", r, file=sys.stderr)
                return 2
            table.append((r["case_id"], a, b))
    if len(table) != 120:
        print(f"REJECT: {len(table)} cases, must be the frozen 120", file=sys.stderr)
        return 2
    try:
        res = analyse(table)
    except (AssertionError, ValueError) as exc:
        print(f'REJECT: {exc}', file=sys.stderr)
        return 2
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print(json.dumps({k: v for k, v in res.items() if k != "_reps_first_last"}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
