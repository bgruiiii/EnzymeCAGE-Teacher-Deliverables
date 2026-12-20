#!/usrdata/EnzymeCAGE_envs/enzymecage_py312/bin/python
"""034 RESCUE phase 2: evidence_synthesis + answer_v2 export after enrichment."""
import os, sys, json, time, traceback

W = os.path.dirname(os.path.abspath(__file__))
PRIOR = "/usrdata/EnzymeCAGE_data/coordination_handoffs/H120_M5_20261217/UPDATE_20261218/return/20261218T021021Z"
ADAPTER = "/usrdata/EnzymeCAGE_data/coordination_handoffs/H120_M5_20261217/UPDATE_20261218/return/20261218T031738Z"
M5_SRC = os.path.join(PRIOR, "M5_src_isolated")
P = "/usrdata/EnzymeCAGE_data/coordination_handoffs/H120_M5_20261217/UPDATE_20261218/SMOKE12_20261218_DS_QWEN/return/20261218T053418Z"
T = "/usrdata/EnzymeCAGE_data/coordination_handoffs/H120_M5_20261217/UPDATE_20261218/SMOKE12_20261218_DS_QWEN"
R2_CODE = "/usrdata/EnzymeCAGE_data/workspaces/current95_ngpu32g_20261031/huang_h120_five_active_dual_gpu_20261202/run_20261202T120935/S2_SCHEME_B_FULL_R2_20261214T063209Z/code"
R4TOOL = "/usrdata/EnzymeCAGE_data/workspaces/current95_ngpu32g_20261031/tool_r4_s02_s03_20261122/stage_20261122T051601Z/tool"
WRAPPER = "/usrdata/EnzymeCAGE_data/workspaces/path_enzyme_microbe_code_review_20261110/review_payload/src_snapshot"
PRIV = "/usrdata/EnzymeCAGE_data/private_h120/smoke12_20261218_ds_qwen"
M3_ASSETS = "/usrdata/EnzymeCAGE_data/EnzymeCAGE-master/HPC_Returned_Result_Summaries/m3_agent_data_assets/assets"

# env (same as enrichment)
os.environ["ENZYMECREW_PATHWAY_PROFILE"] = "legacy_v43"
os.environ["ENZYMECREW_MULTISTEP_RERANK"] = "1"
os.environ["ENZYMECAGE_DRY_RUN"] = "0"
os.environ["M3_AGENT_DATA_ASSETS_ROOT"] = M3_ASSETS
os.environ["LLM_MAX_TOKENS"] = "8192"
os.environ["CUDA_VISIBLE_DEVICES"] = ""
os.environ["ENZYMECREW_UID_EC_MAP_PATH"] = os.path.join(PRIOR, "derived_uid_ec/uid_to_ec_frozen_derived.tsv")
os.environ["C8_LOOKUP_PATH"] = "/usrdata/EnzymeCAGE_data/data/releases/20260915_microbial_traits_v1/microbial_traits/base"
os.environ["C8_UID_SOURCE_MAP_PATH"] = "/usrdata/EnzymeCAGE_data/data/releases/20260915_microbial_traits_v1/enzyme_host_mapping/uid_to_source_keep_bacteria_fungi_archaea.csv"
with open(os.path.join(PRIV, "tokenplan.1")) as f:
    key = f.read().strip()
BASE_URL = "https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
for k in ("LLM_API_KEY", "V43_LLM_API_KEY", "DASHSCOPE_API_KEY"): os.environ[k] = key
for k in ("LLM_API_BASE_URL", "V43_LLM_BASE_URL"): os.environ[k] = BASE_URL
for k in ("LLM_MODEL", "V43_LLM_MODEL"): os.environ[k] = "deepseek-v4.1-flash"

for p in ["/usrdata/EnzymeCAGE_data/EnzymeCAGE-master",
          "/usrdata/EnzymeCAGE_data/workspaces/current95_ngpu32g_20261031/huang_h120_five_active_dual_gpu_20261202/run_20261202T120935/code/native_runner",
          WRAPPER, R4TOOL, R2_CODE, os.path.join(PRIOR, "pydeps_isolated"),
          os.path.join(ADAPTER, "adapter"), os.path.join(W, "code"),
          os.path.join(M5_SRC, "src"), M5_SRC]:
    sys.path.insert(0, p)

from src.state import EnzymeCrewState
from src.schemas.evidence import SubstrateInfo
from src.nodes.evidence_synthesis_node import evidence_synthesis_node

# load enrichment output
enrichment = json.load(open(os.path.join(W, "results/enrichment_output.json")))
result = json.load(open(os.path.join(P, "runs/deepseek-v4.1-flash/BIOPATH150_034/attempt_3/result.json")))
input_data = json.load(open(os.path.join(T, "inputs/BIOPATH150_034.json")))

# reconstruct state with enrichment results
state = EnzymeCrewState(
    user_query=input_data.get("query", "BIOPATH150_034"),
    pipeline_mode="m5",
    pathway_scope="full_pathway",
    substrate_info=SubstrateInfo(substrate_smiles=input_data["substrate_smiles"],
                                  source="user_smiles", provenance="BIOPATH150_034.json"),
    case_id="BIOPATH150_034",
    pathway_result=result["pathway_result"],
    model_version="deepseek-v4.1-flash",
    fail_closed=False,
    multistep_enriched_steps=enrichment.get("multistep_enriched_steps"),
    route_aggregation=enrichment.get("route_aggregation"),
    evidence_chain=[],  # serialized as strings in JSON; synthesis rebuilds
    uncertainty_flags=enrichment.get("uncertainty_flags", []),
)

print("[034 phase2] calling evidence_synthesis_node...", flush=True)
t0 = time.time()
try:
    output = evidence_synthesis_node(state)
    elapsed = time.time() - t0
    with open(os.path.join(W, "results/synthesis_output.json"), "w") as f:
        json.dump(output, f, ensure_ascii=False, indent=1, default=str)
    # check for answer_v2
    answer = output.get("answer_v2") or output.get("final_answer_v2")
    summary = output.get("final_summary")
    print(f"[034 phase2] synthesis done in {elapsed:.1f}s", flush=True)
    print(f"  answer_v2: {'present' if answer else 'None'}", flush=True)
    print(f"  final_summary: {'present' if summary else 'None'}", flush=True)
    print(f"  output keys: {list(output.keys())}", flush=True)
    if answer:
        with open(os.path.join(W, "results/answer_v2_034.json"), "w") as f:
            json.dump(answer, f, ensure_ascii=False, indent=1)
        print("[034 phase2] answer_v2 saved!", flush=True)
except Exception as e:
    with open(os.path.join(W, "results/synthesis_error.json"), "w") as f:
        json.dump({"error": str(e), "traceback": traceback.format_exc()}, f, indent=1)
    print(f"[034 phase2] ERROR: {e}", flush=True)
    traceback.print_exc()
