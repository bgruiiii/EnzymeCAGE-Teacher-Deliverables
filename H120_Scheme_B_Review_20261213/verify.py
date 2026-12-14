"""Offline checks on the delivered evidence, not a model run. Python 3.9+."""
import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
E = ROOT / 'evidence'


def check(ok, message):
    if not ok:
        raise SystemExit('FAIL: ' + message)


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read(name):
    return json.loads((E / name).read_bytes())


def table(name):
    with (E / name).open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f, delimiter='\t'))


for line in (ROOT / 'SHA256SUMS').read_text(encoding='utf-8').splitlines():
    expected, name = line.split('  ', 1)
    check(digest(ROOT / name) == expected, name)
ledger = table('S1_720_MASTER_LEDGER.tsv')
current = table('S1_current_720.tsv')
check(digest(E / 'S1_720_MASTER_LEDGER.tsv') ==
      read('Qwen_receipt.json')['original_files']['S1_720_MASTER_LEDGER.tsv']['sha256'], 'S1 original')
key = lambda r: (r['model'], r['case'], r['stop_type'])
check(len(ledger) == len(current) == len(set(map(key, current))) == 720, '720')
check(set(map(key, ledger)) == set(map(key, current)), 'S1 status')
check(Counter(r['stop_type'] for r in current) ==
      {'completed': 417, 'budget_exhausted': 128, 'awaiting_prediction': 175}, 'S1 counts')
check(all(r['reuse_verdict']=='DECOUPLED_CONFIRMED' for r in current), 'S1 reuse')
qwen = table('Qwen_history.tsv')
check(Counter(r['section'] for r in qwen) ==
      {'OK_103': 103, 'EMPTY_POOL_191': 191, 'PENDING_176': 176,
       'EMPTY_DIR_1': 1, 'UNATTEMPTED_196': 196}, 'Qwen')
check(sum(r['step_in_current_plan']=='YES' for r in qwen) == 655, 'Qwen plan')
check(sum(r['step_in_current_plan']=='YES' and r['section']=='OK_103' for r in qwen)==102, 'Qwen scored')
print('S1 and Qwen: OK')
inputs = table('S10_input_20.tsv')
check(len(inputs)==20 and sum(r['reader_only']=='True' for r in inputs)==4 and
      sum(r['reordered']=='True' for r in inputs)==5, 'S10 inputs')
scores = table('S10_scores.tsv')
check(len(scores)==48, 'score rows')
steps = read('S10_receipt.json')['steps']
check(len(steps)==2, 'steps')
for step in steps:
    results = []
    rankings = []
    for run in ('first','replay'):
        rows = [r for r in scores if r['step']==step['step_id'] and r['run']==run]
        check(len(rows)==12 and set(r['uid'] for r in rows)==set(step['valid_uids']), 'pool')
        probs = {r['uid']:[float(r['seed_'+str(i)]) for i in range(40,45)] for r in rows}
        check(all(0 <= p <= 1 for v in probs.values() for p in v), 'probability')
        results.append(probs)
        means = {u:math.fsum(v)/5 for u,v in probs.items()}
        order = sorted(means,key=lambda u:(-means[u],u))
        rankings.append(order)
        check(all(order.index(r['uid'])+1==int(r['rank']) and
                  abs(means[r['uid']]-float(r['mean']))<1e-12 for r in rows), 'recomputed scores')
    diff = max(abs(p-q) for u in results[0] for p,q in zip(results[0][u], results[1][u]))
    check(rankings[0]==rankings[1] and rankings[0][0]==step['top1'], 'rank stability')
    check(abs(diff-step['max_abs_seed_diff'])<1e-15, 'maximum difference')
    print(step['step_id'], 'top1:',step['top1'], 'max difference:',diff)
check(read('C8_receipt.json')['P3_node_equals_direct'], 'C8 export receipt')
missing = table('missing_866.tsv')
check(len({r['uid'] for r in missing})==866 and Counter(r['category'] for r in missing)==
      {'seq':355, 'structure':286, 'pocket':225}, 'assets')
failed = table('reaction_25.tsv')
check(len(failed)==25 and len({r['query_sha256'] for r in failed})==11 and
      len({(r['model'],r['case']) for r in failed})==21, 'reaction positions')
print('PASS: delivered files, counts and sample score replay arithmetic. No GPU or network used.')
