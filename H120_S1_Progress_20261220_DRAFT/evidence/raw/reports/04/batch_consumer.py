#!/usrdata/EnzymeCAGE_envs/enzymecage_py312/bin/python
"""Batch consumer: run enrichment+synthesis for all 02/ready cases. Reuses proven 034 pipeline."""
import os, sys, json, time, glob, traceback, csv

C = "/usrdata/EnzymeCAGE_data/coordination_handoffs/H120_M5_20261217/UPDATE_20261218/STAGED24_20261218"
W = open("/tmp/rescue034_workdir.txt").read().strip()
PRIOR = "/usrdata/EnzymeCAGE_data/coordination_handoffs/H120_M5_20261217/UPDATE_20261218/return/20261218T021021Z"
ADAPTER = "/usrdata/EnzymeCAGE_data/coordination_handoffs/H120_M5_20261217/UPDATE_20261218/return/20261218T031738Z"
M5_SRC = os.path.join(PRIOR, "M5_src_isolated")
T = "/usrdata/EnzymeCAGE_data/coordination_handoffs/H120_M5_20261217/UPDATE_20261218/SMOKE12_20261218_DS_QWEN"
R2_CODE = "/usrdata/EnzymeCAGE_data/workspaces/current95_ngpu32g_20261031/huang_h120_five_active_dual_gpu_20261202/run_20261202T120935/S2_SCHEME_B_FULL_R2_20261214T063209Z/code"
R4TOOL = "/usrdata/EnzymeCAGE_data/workspaces/current95_ngpu32g_20261031/tool_r4_s02_s03_20261122/stage_20261122T051601Z/tool"
WRAPPER = "/usrdata/EnzymeCAGE_data/workspaces/path_enzyme_microbe_code_review_20261110/review_payload/src_snapshot"
PRIV = "/usrdata/EnzymeCAGE_data/private_h120/smoke12_20261218_ds_qwen"
M3_ASSETS = "/usrdata/EnzymeCAGE_data/EnzymeCAGE-master/HPC_Returned_Result_Summaries/m3_agent_data_assets/assets"
H = "/usrdata/EnzymeCAGE_data/workspaces/current95_ngpu32g_20261031/huang_h120_five_active_dual_gpu_20261202/run_20261202T120935"

# env
os.environ.update({
    "ENZYMECREW_PATHWAY_PROFILE": "legacy_v43", "PATHWAY_MODEL": "real",
    "ENZYMECREW_MULTISTEP_RERANK": "1", "ENZYMECAGE_DRY_RUN": "0",
    "ENZYMECAGE_RANKER_SCHEME": "scheme_b_3b_s10",
    "ENZYMECAGE_MODEL_VERSION": "esm2_3b_s10_v1_20261209",
    "ENZYMECAGE_CUSTOM_PREDICT_ENTRYPOINT": "enzymecage_wrapper_r2_adapter:predict",
    "M3_AGENT_DATA_ASSETS_ROOT": M3_ASSETS, "LLM_MAX_TOKENS": "8192",
    "CUDA_VISIBLE_DEVICES": "0", "PYTHONDONTWRITEBYTECODE": "1", "HF_HUB_OFFLINE": "1",
    "V43_ASSET_ROOT": "/usrdata/EnzymeCAGE_data/workspaces/dependingv43_backup_20261105/assets",
    "V43_ANALOG_CORPUS": "v1",
    "ENZYMECAGE_V1_PACKAGE_ROOT": H+"/SCHEME_B_PREFLIGHT_20261209/P2_H120_INTEGRATION_SUPPLEMENT_20261209T092228Z/isolated_s10_package",
    "D4_WRAPPER_ROOT": WRAPPER+"/wrapper",
    "ENZYMECREW_UID_EC_MAP_PATH": PRIOR+"/derived_uid_ec/uid_to_ec_frozen_derived.tsv",
    "C8_LOOKUP_PATH": "/usrdata/EnzymeCAGE_data/data/releases/20260915_microbial_traits_v1/microbial_traits/base",
    "C8_UID_SOURCE_MAP_PATH": "/usrdata/EnzymeCAGE_data/data/releases/20260915_microbial_traits_v1/enzyme_host_mapping/uid_to_source_keep_bacteria_fungi_archaea.csv",
    "LLM_TIMEOUT_S": "600", "V43_LLM_TIMEOUT_S": "600",
})
with open(os.path.join(PRIV, "tokenplan.1")) as f:
    key = f.read().strip()
BASE_URL = "https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
for k in ("LLM_API_KEY","V43_LLM_API_KEY","DASHSCOPE_API_KEY"): os.environ[k]=key
for k in ("LLM_API_BASE_URL","V43_LLM_BASE_URL"): os.environ[k]=BASE_URL

for p in ["/usrdata/EnzymeCAGE_data/EnzymeCAGE-master", H+"/code/native_runner",
          WRAPPER, R4TOOL, R2_CODE, PRIOR+"/pydeps_isolated",
          ADAPTER+"/adapter", W+"/code", M5_SRC+"/src", M5_SRC]:
    sys.path.insert(0, p)

# pre-load make_index + patch
import make_index as _mi
sys.path.insert(0, M5_SRC+"/src"); sys.path.insert(0, M5_SRC)
for m in list(sys.modules):
    if m.startswith("config"): del sys.modules[m]
from enzyme_host_tool import native_c95_assets as _NC
def _fv(self):
    v=object.__getattribute__(self,"_v")
    try: k=next(iter(v)); return iter([v[k]])
    except StopIteration: return iter([])
_NC._ViewWithValues.values=_fv

from src.state import EnzymeCrewState
from src.schemas.evidence import SubstrateInfo
from src.nodes.pathway_enrichment_node import pathway_enrichment_node
from src.nodes.evidence_synthesis_node import evidence_synthesis_node

def process_case(case_id, model, attempt_dir, input_file):
    """Run full downstream for one case."""
    out_dir = os.path.join(W, "results", case_id)
    os.makedirs(out_dir, exist_ok=True)
    # load state
    state_f = os.path.join(attempt_dir, "state.json")
    st = json.load(open(state_f))
    pr = st.get("pathway_result", {})
    inp = json.load(open(input_file))
    os.environ["LLM_MODEL"] = model
    os.environ["V43_LLM_MODEL"] = model
    os.environ["ENZYMECREW_PATHWAY_RUNS_ROOT"] = os.path.join(out_dir, "pathway_runs")
    os.makedirs(os.environ["ENZYMECREW_PATHWAY_RUNS_ROOT"], exist_ok=True)

    state = EnzymeCrewState(
        user_query=inp.get("query", case_id),
        pipeline_mode="m5", pathway_scope="full_pathway",
        substrate_info=SubstrateInfo(substrate_smiles=inp["substrate_smiles"],
                                      source="user_smiles", provenance=f"{case_id}.json"),
        case_id=case_id, pathway_result=pr,
        model_version=model, fail_closed=False,
    )
    t0 = time.time()
    # enrichment
    enrichment = pathway_enrichment_node(state)
    t_enrich = time.time() - t0
    with open(os.path.join(out_dir, "enrichment.json"), "w") as f:
        json.dump(enrichment, f, ensure_ascii=False, indent=1, default=str)
    # synthesis
    state2 = EnzymeCrewState(
        user_query=inp.get("query", case_id),
        pipeline_mode="m5", pathway_scope="full_pathway",
        substrate_info=SubstrateInfo(substrate_smiles=inp["substrate_smiles"],
                                      source="user_smiles", provenance=f"{case_id}.json"),
        case_id=case_id, pathway_result=pr,
        model_version=model, fail_closed=False,
        multistep_enriched_steps=enrichment.get("multistep_enriched_steps"),
        route_aggregation=enrichment.get("route_aggregation"),
        evidence_chain=[], uncertainty_flags=enrichment.get("uncertainty_flags", []),
    )
    synthesis = evidence_synthesis_node(state2)
    answer = synthesis.get("answer_v2_payload", {})
    with open(os.path.join(out_dir, "answer_v2.json"), "w") as f:
        json.dump(answer, f, ensure_ascii=False, indent=1)
    elapsed = time.time() - t0
    # summary
    steps = enrichment.get("multistep_enriched_steps", [])
    n_enzyme = sum(1 for s in steps if s.get("enzyme"))
    n_rerank = sum(1 for s in steps if (s.get("enzyme") or {}).get("rerank_status") == "llm_reranked")
    summary = {"case_id": case_id, "model": model, "steps": len(steps),
               "enzymes_selected": n_enzyme, "llm_reranked": n_rerank,
               "elapsed_s": round(elapsed, 1), "enrichment_s": round(t_enrich, 1),
               "answer_v2_steps": len(answer.get("steps", [])),
               "organism_profiles": len(answer.get("organism_profiles", [])),
               "status": "COMPLETE" if n_enzyme > 0 else "NO_ENZYMES"}
    with open(os.path.join(out_dir, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1)
    return summary


def main():
    ready_files = sorted(glob.glob(C + "/02/ready/*/*.json"))
    print(f"[batch] {len(ready_files)} ready cases", flush=True)
    ledger = []
    for rf in ready_files:
        d = json.load(open(rf))
        case_id = d["case_id"]; model = d["model"]; ad = d["attempt_dir"]
        input_file = os.path.join(T, "inputs", case_id + ".json")
        if not os.path.isfile(os.path.join(ad, "state.json")):
            print(f"  {case_id}: SKIP (no state.json)", flush=True)
            ledger.append({"case_id": case_id, "status": "SKIP_NO_STATE"})
            continue
        if not os.path.isfile(input_file):
            print(f"  {case_id}: SKIP (no input)", flush=True)
            ledger.append({"case_id": case_id, "status": "SKIP_NO_INPUT"})
            continue
        # skip if already processed
        if os.path.isfile(os.path.join(W, "results", case_id, "answer_v2.json")):
            print(f"  {case_id}: SKIP (already done)", flush=True)
            existing = json.load(open(os.path.join(W, "results", case_id, "summary.json")))
            ledger.append(existing)
            continue
        print(f"  {case_id} ({model}): processing...", flush=True)
        try:
            s = process_case(case_id, model, ad, input_file)
            ledger.append(s)
            print(f"    -> {s['status']} enzymes={s['enzymes_selected']} rerank={s['llm_reranked']} {s['elapsed_s']}s", flush=True)
        except Exception as e:
            ledger.append({"case_id": case_id, "status": "ERROR", "error": str(e)})
            print(f"    -> ERROR: {e}", flush=True)
            traceback.print_exc()
    # write ledger
    with open(os.path.join(W, "results", "BATCH_LEDGER.json"), "w") as f:
        json.dump(ledger, f, indent=1, ensure_ascii=False)
    n_ok = sum(1 for x in ledger if x.get("status") == "COMPLETE")
    print(f"\n[batch] DONE: {n_ok}/{len(ledger)} complete", flush=True)


if __name__ == "__main__":
    main()
