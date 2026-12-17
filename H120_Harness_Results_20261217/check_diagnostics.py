"""Recheck reported diagnostic counts, without changing the experiment."""
import csv
import json
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from rdkit import Chem

root = Path(__file__).resolve().parent

def read(name):
    with (root / name).open() as f:
        return list(csv.DictReader(f, delimiter="\t"))

@lru_cache(None)
def molecules(side):
    return {Chem.MolToSmiles(m) for x in side.split(".") if x and (m := Chem.MolFromSmiles(x))}

cases = defaultdict(dict)
for r in read("routes/step_trace.tsv"):
    cases[r["model"], r["case_id"]][r["step_id"]] = r
assert len(cases) == 720
for summary in read("routes/paths720.tsv"):
    steps = cases[summary["model"], summary["case_id"]]
    parents = Counter()
    lost = []
    for sid, row in steps.items():
        subs = molecules(row["selected_query"].split(">>")[0])
        for parent in filter(None, row["parents"].split(";")):
            parents[parent] += 1
            if parent not in steps:
                continue
            before = molecules(".".join(json.loads(steps[parent]["S1_products"])))
            after = molecules(steps[parent]["selected_query"].split(">>")[1])
            if before & subs and after and not (after & subs):
                lost.append(parent + "->" + sid)
    assert ";".join(lost) == summary["edge_ids"]
    assert int(summary["fork"]) == int(any(v > 1 for v in parents.values()))
print("Checked 720 route records.")

def key(r):
    return r["model"], r["case_id"], r.get("target", r.get("gold_step_id"))

def exact(name):
    return {key(r):int(r["enzyme_ec_hit1"]) for r in read(name) if r["scope_evaluable"] == "True"
            and r["reaction_hit1_strict"] == r["ec_reference_scoreable"] == "1"}

a = exact("../2026-11-16_BIOSYSMODB121_Six_Model_Pathway_Enzyme_Hit1/results/PER_GOLD_STEP.tsv")
b = exact("scores/B_PER_GOLD_STEP_EC_DETAIL.tsv")
assert (len(a), sum(a.values()), len(b), sum(b.values())) == (297,114,292,40)
assert Counter((a[k],b[k]) for k in a.keys() & b.keys()) == {(1,1):12,(1,0):46,(0,1):10,(0,0):77}
members = defaultdict(list)
for r in read("enzyme/pool_members.tsv"):
    members[key(r)].append(r)
assert members.keys() == b.keys()
counts = Counter()
for r in read("enzyme/pool292.tsv"):
    k = key(r)
    pool = members[k]
    assert len(pool) == int(r["pool_size"])
    matches = [x for x in pool if not x["unscored"]
               and set(json.loads(x["posthoc_ec_sources"])) & set(x["accepted_ec"].split("|"))]
    first = min((int(x["visible_rank"]) for x in matches if x["visible_rank"]), default=None)
    state = ("hit" if b[k] else "top1_map_conflict" if first == 1 else "top10" if first
             else "beyond10" if matches else "not_seen")
    assert r["state"] == state
    if a.get(k) == 1 and b[k] == 0:
        counts[state] += 1
assert counts == {"top10":31,"beyond10":13,"not_seen":2}
print("Checked 292 pools and 145 paired reaction hits:", dict(counts))
