"""Descriptive tables and consistency checks on the released summaries.

Python >= 3.10, openpyxl >= 3.1. No remote calls or writes to the signed inputs.
This is a publication utility, not the model execution or adjudication code.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import math
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
F4 = ROOT / "Fig4_Harness"
F5 = ROOT / "Fig5_人工评分"
F6 = ROOT / "Fig6_代表案例"


def require(ok, case):
    if not ok:
        raise ValueError(f"Inconsistent data: {case}")


def read(path, sep="\t"):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream, delimiter=sep))


def tsv(rows):
    buf = io.StringIO()
    csv.writer(buf, delimiter="\t", lineterminator="\n").writerows(rows)
    return buf.getvalue().encode("utf-8")


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def check_sources():
    entries = read(ROOT / "SOURCES.tsv")
    for row in entries:
        path = ROOT / row["file"]
        require(sha(path) == row["file_sha256"], path)
    require(len(entries) == len({x["file"] for x in entries}), "duplicate source row")


def check_manifest():
    for line in (ROOT / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest, path = line.split("  ", 1)
        require(sha(ROOT / path) == digest, path)


def fig4():
    rows = read(F4 / "statistics/totals.tsv")
    totals = {}
    for r in rows:
        if r["scope"] != "all" or r["model"] != "ALL" or not r["hits"]:
            continue
        key = (r["cohort"], r["stage"], r["metric"])
        require(key not in totals, key)
        models = [
            x
            for x in rows
            if x["scope"] == "all"
            and x["model"] != "ALL"
            and (x["cohort"], x["stage"], x["metric"]) == key
        ]
        require(len({x["model"] for x in models}) == len(models) == 6, key)
        pair = tuple(sum(int(x[k]) for x in models) for k in ("hits", "denominator"))
        require(pair == (int(r["hits"]), int(r["denominator"])), key)
        require(math.isclose(100 * pair[0] / pair[1], float(r["percent"])), key)
        totals[key] = pair

    out = [["cohort", "stage", "metric", "hits", "denominator", "percent"]]
    for cohort in ("718", "720"):
        for stage in ("A", "B0", "B1", "B2"):
            for metric in ("strict", "cover", "union", "best_branch", "ec_reference_fixed"):
                h, n = totals[cohort, stage, metric]
                out.append([cohort, stage, metric, h, n, f"{100 * h / n:.2f}"])

    for row in read(F4 / "statistics/intervals.tsv"):
        if not row["delta_pp"]:
            continue
        a, b = [totals[row["cohort"], s, row["metric"]] for s in (row["reference"], row["stage"])]
        delta = 100 * (b[0] / b[1] - a[0] / a[1])
        require(math.isclose(delta, float(row["delta_pp"]), abs_tol=1e-9), row["metric"])
    data = read(F4 / "statistics/fig4_s2.tsv")
    for ref in ("fixed", "original"):
        common = {
            v["metric"]: v
            for v in data
            if v["reference"] == ref and v["group"] == "fixed_positions"
        }
        initial, final, difference = [
            common[k] for k in ("frozen_initial_ec", "reranked_ec", "reranked_delta")
        ]
        require(
            initial["denominator"] == final["denominator"] == difference["denominator_common"], ref
        )
        net = int(final["hits"]) - int(initial["hits"])
        require(net == int(difference["gain"]) - int(difference["loss"]), ref)
        require(
            math.isclose(100 * net / int(final["denominator"]), float(difference["delta_points"])),
            ref,
        )
    stops = [
        r
        for r in read(F4 / "statistics/stop_summary.tsv")
        if r["metric"] == "category" and r["group"] == "ALL"
    ]
    require(len(stops) == 3 and sum(int(x["hits"]) for x in stops) == 719, "stops")
    answers = read(F4 / "engineering/answers/answer_manifest.tsv")
    require(len(answers) == len({(x["model"], x["case_id"]) for x in answers}) == 718, "paired set")
    require(sum(int(x["steps"]) for x in answers) == 4281, "exported steps")
    return {"Fig4_Harness/main.tsv": tsv(out)}


def s4(d1, d2, d3a, d5):
    """Per-answer score. For Kimi the locked D3a comes from Panel B."""
    return 100 * (1.5 * d1 + 2.5 * d2 + d3a + 1.5 * d5) / 65


def panel_b(d3a, d3b, d4):
    return 100 * (d3a + d3b + 1.5 * d4) / 35


def s6_ref(d1, d2, d3a_b, d3b, d4, d5):
    """Complete, matched records only, using Panel B D3a once."""
    return 100 * (1.5 * d1 + 2.5 * d2 + d3a_b + d3b + 1.5 * d4 + 1.5 * d5) / 90


def fig5():
    # Values are extracted from the locked tables. Per-answer scores cannot
    # be reconstructed from rounded system averages with different denominators.
    wb = openpyxl.load_workbook(F5 / "Fig5_Summary.xlsx", data_only=True, read_only=True)
    layouts = [
        ("七系统总览", "summary", "system S4 n_A B n_B S6_ref n_ref"),
        ("Panel A", "panel_a", "system n D1 D2 D3a D5 D6 S4_raw S4 S4_sd"),
        ("Panel B", "panel_b", "system D3a n_D3a D3b n_D3b D4 n_D4 B n_B B_sd"),
        ("跨阶段参考", "cross_stage", "system n_enzyme_pairs old_D3a new_D3a change n_ref S6_ref"),
    ]
    data = {}
    out = {}
    for page, name, cols in layouts:
        keys = cols.split()
        values = list(wb[page].iter_rows(min_row=5, max_row=11, values_only=True))
        data[name] = {row[0]: dict(zip(keys, row, strict=True)) for row in values}
        require(len(data[name]) == 7, page)
        out["Fig5_人工评分/" + name + ".tsv"] = tsv([keys] + values)
    wb.close()
    adjudicated = {r["系统"]: r for r in read(next((F5 / "PanelB").glob("01*.csv")), ",")}
    for model, r in data["summary"].items():
        a, b, c = [data[k][model] for k in ("panel_a", "panel_b", "cross_stage")]
        require((r["n_A"], r["S4"]) == (a["n"], a["S4"]), model)
        require((r["n_B"], r["B"]) == (b["n_B"], b["B"]), model)
        require((r["n_ref"], r["S6_ref"]) == (c["n_ref"], c["S6_ref"]), model)
        require(float(adjudicated[model]["仲裁后百分均分"]) == b["B"], model)
    require(
        [sum(x[k] for x in data["summary"].values()) for k in ("n_A", "n_B", "n_ref")]
        == [132, 134, 119],
        "Fig.5 n",
    )
    require(sum(int(x["触发项数"]) for x in adjudicated.values()) == 149, "Panel B disputes")
    return out


def fig6():
    cases = read(F6 / "Overview.tsv")
    order = read(F6 / "Rank_Comparison.tsv")
    receipts = read(F6 / "Archive_Check.tsv")
    hosts = read(F6 / "Host_Profile.tsv")
    require(len(order) == 2 and len(cases) == 12, "cases")
    for r in order:
        case = r["case_id"]
        all_models = [x for x in cases if x["case_id"] == case]
        selected = [x for x in all_models if x["selected"] == "True"]
        require(len({x["model"] for x in all_models}) == 6 and len(selected) == 1, case)
        require(selected[0]["run_id"] == r["run_id"], case)
        n = int(selected[0]["pred_len"])
        require(
            n == int(r["comparisons_verified"]) == sum(x["case_id"] == case for x in receipts), case
        )
        require(
            n
            == sum(
                int(r["original_ec_" + k])
                for k in ("wrong_to_right", "right_to_wrong", "hit_status_unchanged", "unjudged")
            ),
            case,
        )
        require(int(r["top1_changed"]) <= int(r["any_top10_position_changed"]) <= n, case)
        matched = [x for x in hosts if x["run_id"] == r["run_id"]]
        require(matched and all(int(x["aggregation_full_coverage"]) == 0 for x in matched), case)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--export", type=Path, help="New directory for derived tables only")
    args = parser.parse_args()
    check_sources()
    tables = {**fig4(), **fig5()}
    fig6()
    if args.export:
        args.export.mkdir(parents=True, exist_ok=False)
        for rel, content in tables.items():
            dst = args.export / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(content)
    else:
        for rel, content in tables.items():
            require((ROOT / rel).read_bytes() == content, rel)
        check_manifest()
    print("OK: Fig.4 / Fig.5 / Fig.6. Derived tables:", len(tables))


if __name__ == "__main__":
    main()
