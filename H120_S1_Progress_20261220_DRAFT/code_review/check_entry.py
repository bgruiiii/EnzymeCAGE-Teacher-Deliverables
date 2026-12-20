from pathlib import Path
import sys, json, importlib, logging
from unittest.mock import patch
def audit(kind,args):
    if kind=='socket.connect':raise RuntimeError('network disabled')
sys.addaudithook(audit)
logging.disable(logging.CRITICAL)
o=importlib.import_module('src.nodes.orchestrator_node')
cl=importlib.import_module('src.tools.pathway_agent_client')
from src.state import EnzymeCrewState
from src.schemas.evidence import SubstrateInfo
from rdkit import RDLogger
RDLogger.DisableLog('rdApp.*')
assert Path(o.__file__).resolve().is_relative_to(Path.cwd())
base=Path('../../../../SMOKE12_20261218_DS_QWEN/inputs')
assert len(list(base.glob('*.json')))==12
for mode in ('empty','conflict','bad_json','bad_endpoint'):
 n=0;ok=0;extra=0; targets=[]
 for file in sorted(base.glob('*.json')):
  item=json.loads(file.read_text());q=item['query'];k=item['case_id'][-3:]
  route=q.split('路线范围: ')[1].splitlines()[0].strip()
  ox=q.split('氧条件: ')[1].split('（')[0].strip()
  st=EnzymeCrewState(user_query=q,pipeline_mode='m5',pathway_scope='full_pathway',case_id=item['case_id'],substrate_info=SubstrateInfo(substrate_smiles=item['substrate_smiles'],source='user_smiles',provenance='cli_explicit_substrate_smiles'),pollutant_name_zh=item['pollutant_name_zh'],pollutant_name_en=item['pollutant_name_en'])
  candidate=dict(intent="pathway_prediction",confidence=0.99,substrate=dict(name=item['pollutant_name_en']),constraints=dict(oxygen_condition='anaerobic',route_scope=dict(chosen_route_name='test-conflict'),output_scope='full_pathway'))
  if mode=='bad_endpoint':candidate['constraints']['route_scope']['target_endpoint']='unprovided_test_target'
  response={'empty':'','bad_json':'{"intent":','conflict':json.dumps(candidate),'bad_endpoint':json.dumps(candidate)}[mode]
  with patch.object(o,'call_dashscope',return_value=response) as mock:
   res=o.orchestrator_node(st)
  assert mock.call_count==1
  normalized=EnzymeCrewState.model_validate({**st.model_dump(),**res})
  co=normalized.pathway_constraints
  got=cl._build_pathway_conditions(co) or {};rs=got.get('route_scope',{})
  n+=1
  if rs.get('chosen_route_name')==route and got.get('oxygen_condition')==(None if ox=='null' else ox):ok+=1
  if rs.get('target_endpoint')=='unprovided_test_target':extra+=1
  if k in ('055','034','106','016') and mode=='empty':
   targets.append([k,rs.get('target_endpoint'),len(cl.resolve_target_endpoint_cns(co,root_smiles=item['substrate_smiles'],allow_online_lookup=False))])
 print(mode,n,ok,'retained_unprovided_target',extra,'targets',targets)
for q in ['请在好氧条件下预测该物质的降解路径。','请在厌氧条件下预测该物质的降解路径。']:
 print('plain_query_oxygen',o.extract_deterministic_prompt_constraints(q).get('oxygen_condition'))
