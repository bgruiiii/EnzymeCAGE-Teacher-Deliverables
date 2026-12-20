#!/usr/bin/env python3
"""离线复核本目录文件，不联网、不调用模型、不读评测答案。"""
from pathlib import Path
import csv,hashlib,json,sqlite3,collections
ROOT=Path(__file__).resolve().parent
def check(ok,msg):
    if not ok: raise RuntimeError(msg)
def obj(p):return json.loads(p.read_text())
def rows(p):return list(csv.DictReader(p.open(),delimiter='\t'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def digest(v):return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
count=0
for line in (ROOT/'SHA256SUMS').read_text().splitlines():
    h,name=line.split('  ',1);p=ROOT/name
    check(p.is_file() and p.resolve().is_relative_to(ROOT),'path '+name)
    check(sha(p)==h,'digest '+name);count+=1
raw=ROOT/'evidence/raw'
manifest=obj(raw/'SOURCE_MANIFEST.json')
for e in manifest['entries']:check(sha(raw/e['path'])==e['source_sha256'],'source bytes '+e['path'])
status=rows(ROOT/'data/STATUS_24.tsv')
calltab=rows(ROOT/'data/CALL_CHECK_24.tsv')
check(len(status)==len({(r['model'],r['case']) for r in status})==24,'unique 24')
check(len(calltab)==24,'call summary')
callidx={(r['model'],r['case']):r for r in calltab}
alln=collections.Counter();s2steps=0
for r in status:
    model,case=r['model'],r['case'];root=raw/'runs'/model/case
    identity=obj(root/'run_identity.json')
    check(identity['run_id']==r['run'],'run ID')
    check(identity['prediction']['model_id']==model,'model ID')
    check('legacy_v43' in str(identity['profile']),'profile')
    check([identity['strategy'][x] for x in ['max_depth','max_frontier_width','max_expansions','max_llm_calls','max_proposals']]==[10,2,24,48,24],'strategy')
    if (root/'state.json').exists():
        state=obj(root/'state.json');ready=obj(root/'ready.json')
        check(sha(root/'state.json')==ready['state_sha256'],'state digest')
        check(ready['next']==['pathway_enrichment'],'pause')
    else:state=obj(root/'original_result.json')
    pr=state['pathway_result'];main=pr['pathway']
    check(pr['run_id']==r['run'] and len(main)==int(r['steps']),'main chain source')
    item=obj(raw/'inputs'/(case+'.json'))
    check(state.get('user_query',state.get('query'))==item['query'],'original question')
    route=next(l.split(':',1)[1].strip() for l in item['query'].splitlines() if l.startswith('路线范围:'))
    n=h=routeok=0
    for cp in (root/'results').glob('*/prediction_call.*.json'):
        env=obj(cp);v=env['payload'];task=obj(cp.parent/'prediction_task.json')['payload']
        reconstructed=dict(mode=task['mode'],task_id=env['task_id'],input_hash=task['input_hash'],user_payload=json.dumps(task,ensure_ascii=False,sort_keys=True))
        check(digest(reconstructed)==v['request_hash'],'request '+str(cp.relative_to(ROOT)))
        n+=1;h+=1;routeok+=int(((task.get('conditions')or {}).get('route_scope')or {}).get('chosen_route_name')==route)
    ct=callidx[model,case[-3:]]
    check((n,h,routeok)==tuple(int(ct[k]) for k in ['calls','hash_ok','route_in_calls']),'call aggregates')
    alln['calls']+=n;alln[model+' requests']+=n;alln[model+' with route']+=routeok
    alln['steps']+=len(main);alln['adjacent']+=max(len(main)-1,0)
    alln['recorded_tokens']+=obj(root/'cost_full.json')['grand_total_tokens']
    alln[pr['stop_reason']]+=1
    db=root/'pathway.sqlite'
    if db.exists():
        con=sqlite3.connect(db.resolve().as_uri()+'?mode=ro&immutable=1',uri=True);prev=None
        check(con.execute("select value from meta where key='current_run'").fetchone()[0]==r['run'],'sqlite run')
        for st in main:
            x=con.execute('''select t.parent_path_id,t.event_id,t.product_position,t.substrate_identity,
                 e.substrate_identity,e.parent_path_id,p.product_identity,q.substrate_identity,
                 p.product_smiles_full,p.product_smiles
                 from path_instances t join reaction_events e on e.event_id=t.event_id
                 join event_products p on p.event_id=e.event_id and p.position=t.product_position
                 join path_instances q on q.path_id=t.parent_path_id
                 where t.run_id=? and t.path_id=?''',(r['run'],st['path_id'])).fetchone()
            check(x and x[1:3]==(st['event_id'],st['product_position']) and x[3]==x[6] and x[0]==x[5] and x[4]==x[7],'sqlite edge')
            if prev:check(prev==(x[0],x[4]),'sqlite adjacency')
            check((x[8]or x[9])==st['product_smiles'],'sqlite product')
            prev=(st['path_id'],x[6])
        con.close();alln['sqlite cases']+=1
    s2=raw/'s2_snapshot'/model/case
    if not s2.exists():
        check(r['s2']=='ABSENT','s2 inventory')
        continue
    check(r['s2']=='PRESENT','s2 inventory')
    ans=obj(s2/'answer_v2.json');en=obj(s2/'enrichment.json');ensteps=en['multistep_enriched_steps']
    check(len(main)==len(ensteps)==len(ans['steps']),'s2 steps')
    for a,b,c in zip(main,ensteps,ans['steps']):
        check(a['step_id']==b['step_id']==c['step_id'] and a['reaction_smiles']==b['reaction_smiles'],'source binding')
        enzyme=b.get('enzyme')or {}
        if enzyme:
            alln['selected enzyme']+=1
            check((c.get('enzyme')or {}).get('gene_or_protein')==enzyme['uid'],'UID binding')
        else:alln['missing enzyme']+=1
        alln[enzyme.get('rerank_status')or 'no_enzyme']+=1
    if (s2/'summary.json').exists():
        su=obj(s2/'summary.json');check((su['model'],su['case_id'])==(model,case),'s2 model case')
    alln['s2 cases']+=1;s2steps+=len(main)
check(alln['calls']==238 and alln['steps']==139 and alln['adjacent']==115,'S1 counts')
check(alln['recorded_tokens']==3361414,'known S1 usage')
check((alln['completed'],alln['awaiting_prediction'],alln['budget_exhausted'])==(10,10,4),'stop totals')
check((alln['s2 cases'],s2steps,alln['selected enzyme'],alln['missing enzyme'])==(13,79,67,12),'s2 totals')
check((alln['llm_reranked'],alln['passthrough_llm_unavailable'],alln['not_enabled'])==(46,16,5),'rerank labels')
check(alln['sqlite cases']==6,'case raw SQL')
print('PASS',count,'files,',len(manifest['entries']),'source byte copies')
print(json.dumps(dict(alln),ensure_ascii=False,indent=2))
print('Verifies file identities and aggregates. Does not score accuracy or certify model understanding.')
