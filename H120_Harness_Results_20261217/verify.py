"""Verify the public copy, replay B offline and reconstruct A/B paired intervals."""
import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

sys.dont_write_bytecode = True
from methods.paired_ci import analyse

root = Path(__file__).resolve().parent
baseline = root.parent / "2026-11-16_BIOSYSMODB121_Six_Model_Pathway_Enzyme_Hit1"

def table(p):
    with p.open() as f:
        return list(csv.DictReader(f, delimiter="\t"))

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def primary(p):
    return {(r["model"], r["case_id"]): tuple(int(r[k]) for k in
            ("pathway_hit1_strict", "reaction_hits_strict", "enzyme_ec_hits"))
            for r in table(p) if r["route_evaluable"] == "True"}

if not __debug__:
    raise RuntimeError("Run without -O")
for line in (root / "SHA256SUMS").read_text().splitlines():
    assert sha(root / line[66:]) == line[:64], line[66:]
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    shutil.copytree(root / "inputs", work / "inputs")
    shutil.copytree(baseline / "reference", work / "reference")
    with ZipFile(root / "data/answers720.zip") as z:
        assert len(z.namelist()) == 720
        z.extractall(work)
    for row in table(root / "data/answer_hashes.tsv"):
        assert sha(work / row["file"]) == row["public_sha256"]
    subprocess.run([sys.executable, str(root / "methods/compute_hit1_ecset.py"),
                    "--root", tmp, "--ec-sets", str(work / "inputs/EC_SETS.tsv")],
                   check=True, stdout=subprocess.DEVNULL)
    b = primary(work / "results/PER_CASE_726.tsv")
    assert b == primary(root / "scores/PER_CASE_726.tsv")
a = primary(baseline / "results/PER_CASE_726.tsv")
assert a.keys() == b.keys() and len(b) == 720
for row in table(root / "scores/MAIN_TABLE.tsv"):
    model = row["model"]
    keys = [k for k in b if k[0] == model]
    for arm, values in [("A", a), ("B", b)]:
        for i, metric in enumerate(["pathway", "reaction", "ec"]):
            assert sum(values[k][i] for k in keys) == int(row[arm+"_"+metric])
    ci = analyse([(k[1], a[k][0], b[k][0]) for k in keys])
    assert ci["ci95"] == [float(row["ci_lower"]), float(row["ci_upper"])]
    print(model, "OK", ci["ci95"])
print("Verified: 720 paired cases, three metrics and six paired intervals.")
