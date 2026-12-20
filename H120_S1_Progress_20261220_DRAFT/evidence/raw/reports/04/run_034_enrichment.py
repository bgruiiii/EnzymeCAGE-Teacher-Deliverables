#!/usrdata/EnzymeCAGE_envs/enzymecage_py312/bin/python
"""034 RESCUE: resume from existing S1 (7 steps, awaiting_prediction).
Runs pathway_enrichment_node (pool+S2+rerank) then synthesis+answer.
Uses locked 4b8e8a44 code, legacy_v43, R2 adapter, extended reaction store.
NO S1 rerun. NO algorithm change. Real GPU + real LLM.
"""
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

# Environment (matching entry_env.sh + smoke_env.sh)
os.environ["ENZYMECREW_PATHWAY_PROFILE"] = "legacy_v43"
os.environ["PATHWAY_MODEL"] = "real"
os.environ["ENZYMECREW_PATHWAY_MAX_DEPTH"] = "10"
os.environ["ENZYMECREW_PATHWAY_MAX_FRONTIER_WIDTH"] = "2"
os.environ["ENZYMECREW_PATHWAY_MAX_EXPANSIONS"] = "24"
os.environ["ENZYMECREW_MULTISTEP_RERANK"] = "1"
os.environ["ENZYMECAGE_DRY_RUN"] = "0"
os.environ["ENZYMECAGE_RANKER_SCHEME"] = "scheme_b_3b_s10"
os.environ["ENZYMECAGE_MODEL_VERSION"] = "esm2_3b_s10_v1_20261209"
os.environ["ENZYMECAGE_CUSTOM_PREDICT_ENTRYPOINT"] = "enzymecage_wrapper_r2_adapter:predict"
os.environ["M3_AGENT_DATA_ASSETS_ROOT"] = M3_ASSETS
os.environ["LLM_MAX_TOKENS"] = "8192"
os.environ["CUDA_VISIBLE_DEVICES"] = "0"
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["V43_ASSET_ROOT"] = "/usrdata/EnzymeCAGE_data/workspaces/dependingv43_backup_20261105/assets"
os.environ["V43_ANALOG_CORPUS"] = "v1"
os.environ["ENZYMECAGE_V1_PACKAGE_ROOT"] = "/usrdata/EnzymeCAGE_data/workspaces/current95_ngpu32g_20261031/huang_h120_five_active_dual_gpu_20261202/run_20261202T120935/SCHEME_B_PREFLIGHT_20261209/P2_H120_INTEGRATION_SUPPLEMENT_20261209T092228Z/isolated_s10_package"
os.environ["D4_WRAPPER_ROOT"] = os.path.join(WRAPPER, "wrapper")
os.environ["ENZYMECREW_PATHWAY_RUNS_ROOT"] = os.path.join(W, "pathway_runs")
os.makedirs(os.environ["ENZYMECREW_PATHWAY_RUNS_ROOT"], exist_ok=True)

# sys.path: M5_SRC FIRST (config package must not be shadowed by EnzymeCAGE-master/config.py)
# then W/code (make_index FULL=W), adapter, deps, R2, R4, wrapper
for p in ["/usrdata/EnzymeCAGE_data/EnzymeCAGE-master",
          "/usrdata/EnzymeCAGE_data/workspaces/current95_ngpu32g_20261031/huang_h120_five_active_dual_gpu_20261202/run_20261202T120935/code/native_runner",
          WRAPPER, R4TOOL, R2_CODE, os.path.join(PRIOR, "pydeps_isolated"),
          os.path.join(ADAPTER, "adapter"), os.path.join(W, "code"),
          os.path.join(M5_SRC, "src"), M5_SRC]:
    sys.path.insert(0, p)

# Credentials (in-process, never printed)
with open(os.path.join(PRIV, "tokenplan.1")) as f:
    key = f.read().strip()
os.environ["DASHSCOPE_API_KEY"] = key
os.environ["LLM_API_KEY"] = key
os.environ["V43_LLM_API_KEY"] = key
BASE_URL = "https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
os.environ["LLM_API_BASE_URL"] = BASE_URL
os.environ["V43_LLM_BASE_URL"] = BASE_URL
os.environ["LLM_MODEL"] = "deepseek-v4.1-flash"
os.environ["V43_LLM_MODEL"] = "deepseek-v4.1-flash"
os.environ["LLM_TIMEOUT_S"] = "600"
os.environ["V43_LLM_TIMEOUT_S"] = "600"
os.environ["ENZYMECREW_UID_EC_MAP_PATH"] = os.path.join(PRIOR, "derived_uid_ec/uid_to_ec_frozen_derived.tsv")
os.environ["C8_LOOKUP_PATH"] = "/usrdata/EnzymeCAGE_data/data/releases/20260915_microbial_traits_v1/microbial_traits/base"
os.environ["C8_UID_SOURCE_MAP_PATH"] = "/usrdata/EnzymeCAGE_data/data/releases/20260915_microbial_traits_v1/enzyme_host_mapping/uid_to_source_keep_bacteria_fungi_archaea.csv"

print(f"[034 rescue] env set, W={W}", flush=True)
print(f"[034 rescue] importing M5 nodes...", flush=True)

# CRITICAL: pre-import make_index from W/code so FULL=W (extended store).
# The adapter later inserts R2_CODE at sys.path[0], but cached module wins.
import make_index as _mi
assert _mi.__file__.startswith(W), f"make_index from wrong dir: {_mi.__file__}"
print(f"[034 rescue] make_index pre-loaded from {_mi.__file__}", flush=True)
# Re-assert M5_SRC priority (make_index imports may have added EnzymeCAGE-master which shadows config/)
sys.path.insert(0, os.path.join(M5_SRC, "src"))
sys.path.insert(0, M5_SRC)
# Remove any cached 'config' module from wrong source
if "config" in sys.modules:
    del sys.modules["config"]
if "config.settings" in sys.modules:
    del sys.modules["config.settings"]

# FIX: _ViewWithValues.values() uses .base/._reg which AliasResolveView doesn't have.
# Monkey-patch to use the view's own iterator (keys() method).
from enzyme_host_tool import native_c95_assets as _NC
def _fixed_values(self):
    v = object.__getattribute__(self, "_v")
    # use the view's own keys/iter to get first available key
    try:
        k = next(iter(v))
        return iter([v[k]])
    except StopIteration:
        return iter([])
_NC._ViewWithValues.values = _fixed_values
print("[034 rescue] _ViewWithValues.values patched for AliasResolveView compatibility", flush=True)

from src.state import EnzymeCrewState
from src.schemas.evidence import SubstrateInfo
from src.nodes.pathway_enrichment_node import pathway_enrichment_node

# Load 034 S1 result
result = json.load(open(os.path.join(P, "runs/deepseek-v4.1-flash/BIOPATH150_034/attempt_3/result.json")))
pathway_result = result["pathway_result"]
input_data = json.load(open(os.path.join(T, "inputs/BIOPATH150_034.json")))

# Construct state
state = EnzymeCrewState(
    user_query=input_data.get("query", input_data.get("pollutant_name_en", "BIOPATH150_034")),
    pipeline_mode="m5",
    pathway_scope="full_pathway",
    substrate_info=SubstrateInfo(substrate_smiles=input_data["substrate_smiles"],
                                  source="user_smiles", provenance="BIOPATH150_034.json input"),
    case_id="BIOPATH150_034",
    pathway_result=pathway_result,
    model_version="deepseek-v4.1-flash",
    fail_closed=False,
)

print(f"[034 rescue] state constructed, {len(pathway_result['pathway'])} steps, calling pathway_enrichment_node...", flush=True)
t0 = time.time()

try:
    output = pathway_enrichment_node(state)
    elapsed = time.time() - t0
    print(f"[034 rescue] enrichment done in {elapsed:.1f}s", flush=True)
    # save output
    # output is a dict of state updates
    with open(os.path.join(W, "results/enrichment_output.json"), "w") as f:
        json.dump(output, f, ensure_ascii=False, indent=1, default=str)
    # summary
    enriched = output.get("multistep_enriched_steps", [])
    print(f"[034 rescue] enriched steps: {len(enriched)}", flush=True)
    for i, step in enumerate(enriched):
        ranked = step.get("ranked_enzymes", [])
        reranked = step.get("reranked_enzymes", step.get("llm_reranked", None))
        pool_n = step.get("pool_size", len(step.get("enzyme_pool", [])))
        print(f"  step {i+1}: pool={pool_n} ranked={len(ranked)} rerank={'yes' if reranked else 'no'}", flush=True)
    # save summary
    summary = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "elapsed_s": round(elapsed, 1), "enriched_steps": len(enriched),
               "status": "ENRICHMENT_COMPLETE" if enriched else "ENRICHMENT_EMPTY",
               "output_keys": list(output.keys())}
    with open(os.path.join(W, "results/enrichment_summary.json"), "w") as f:
        json.dump(summary, f, indent=1)
    print(json.dumps(summary, indent=1), flush=True)
except Exception as e:
    elapsed = time.time() - t0
    err = {"error": str(e), "traceback": traceback.format_exc(), "elapsed_s": round(elapsed, 1)}
    with open(os.path.join(W, "results/enrichment_error.json"), "w") as f:
        json.dump(err, f, indent=1)
    print(f"[034 rescue] ERROR after {elapsed:.1f}s: {e}", flush=True)
    traceback.print_exc()
