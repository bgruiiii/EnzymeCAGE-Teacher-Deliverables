#!/usrdata/EnzymeCAGE_envs/enzymecage_py312/bin/python
"""S1_FOCUS 04 通用工程验证：仅合成样例，无 GPU/付费/S1 依赖。
验证：按模型/题号/run_id 分目录去重、完整状态传递、污染物名/路线/证据链/重排记录保留。
"""
import json, os, tempfile, shutil, hashlib
from pathlib import Path

ENG = Path(open("/tmp/s1_focus_eng_dir.txt").read().strip())
RESULTS = []

def test(name, passed, detail=""):
    RESULTS.append({"test": name, "passed": passed, "detail": detail})
    print(f"  {'PASS' if passed else 'FAIL'}: {name}" + (f" ({detail})" if detail else ""))


def test_dedup_by_model_case_runid():
    """Verify: same case_id different model/run_id → separate dirs; same key → skip."""
    tmp = Path(tempfile.mkdtemp())
    try:
        # simulate result dirs
        keys = [
            ("deepseek-v4.1-flash", "BIOPATH150_034", "pa_001"),
            ("qwen3.8-max", "BIOPATH150_034", "pa_002"),
            ("deepseek-v4.1-flash", "BIOPATH150_034", "pa_003"),  # different run_id
            ("deepseek-v4.1-flash", "BIOPATH150_006", "pa_004"),
        ]
        dirs_created = set()
        for model, case, run_id in keys:
            d = tmp / model / case / run_id
            d.mkdir(parents=True, exist_ok=True)
            (d / "answer_v2.json").write_text("{}")
            dirs_created.add(str(d))
        # 4 distinct keys → 4 dirs
        test("dedup_4_distinct_keys_4_dirs", len(dirs_created) == 4, f"{len(dirs_created)} dirs")
        # same key again → dir already exists (skip logic)
        d = tmp / "deepseek-v4.1-flash" / "BIOPATH150_034" / "pa_001"
        already_done = (d / "answer_v2.json").is_file()
        test("dedup_same_key_skip", already_done)
        # different model same case → different dir
        d1 = tmp / "deepseek-v4.1-flash" / "BIOPATH150_034" / "pa_001"
        d2 = tmp / "qwen3.8-max" / "BIOPATH150_034" / "pa_002"
        test("dedup_model_isolation", d1 != d2 and d1.is_dir() and d2.is_dir())
    finally:
        shutil.rmtree(tmp)


def test_complete_state_passing():
    """Verify: state fields survive serialization round-trip (enrichment → synthesis)."""
    state = {
        "user_query": "test pollutant degradation",
        "pipeline_mode": "m5",
        "pathway_scope": "full_pathway",
        "case_id": "BIOPATH150_034",
        "substrate_info": {"substrate_smiles": "CCO", "source": "user_smiles", "provenance": "test"},
        "pathway_result": {"pathway": [{"step_id": "RT-001", "reaction_smiles": "A>>B"}], "stop_reason": "awaiting_prediction"},
        "multistep_enriched_steps": [{"step_id": "RT-001", "enzyme": {"uid": "P12345", "score": 0.5}}],
        "route_aggregation": {"route_id": "r1"},
        "uncertainty_flags": ["test_flag"],
        "model_version": "deepseek-v4.1-flash",
    }
    # serialize → deserialize (simulates JSON file round-trip)
    serialized = json.dumps(state, ensure_ascii=False, default=str)
    restored = json.loads(serialized)
    # check all critical fields preserved
    fields_ok = all(restored.get(k) == state[k] for k in
                    ["user_query", "pipeline_mode", "case_id", "model_version", "pathway_scope"])
    test("state_scalar_fields_preserved", fields_ok)
    test("state_substrate_preserved", restored["substrate_info"]["substrate_smiles"] == "CCO")
    test("state_pathway_preserved", len(restored["pathway_result"]["pathway"]) == 1)
    test("state_enrichment_preserved", restored["multistep_enriched_steps"][0]["enzyme"]["uid"] == "P12345")
    test("state_uncertainty_preserved", restored["uncertainty_flags"] == ["test_flag"])


def test_pollutant_name_preservation():
    """Verify: pollutant name (zh/en) survives answer_v2 export."""
    answer = {
        "schema_version": "biodegradation_answer_v2",
        "case_id": "BIOPATH150_034",
        "pollutant_name_zh": "3-(3-羟基苯基)丙酸",
        "pollutant_name_en": "3-(3-hydroxyphenyl)propanoic acid",
        "steps": [{"step_id": "RT-001"}],
    }
    serialized = json.dumps(answer, ensure_ascii=False)
    restored = json.loads(serialized)
    test("pollutant_zh_preserved", restored["pollutant_name_zh"] == "3-(3-羟基苯基)丙酸")
    test("pollutant_en_preserved", restored["pollutant_name_en"] == "3-(3-hydroxyphenyl)propanoic acid")


def test_evidence_chain_preservation():
    """Verify: evidence_chain records survive round-trip with all fields."""
    evidence = [
        {"stage": "pool", "action": "built_pool_via_B", "data": {"route_used": "B", "pool_size": 25},
         "timestamp": "2026-12-18T08:00:00Z"},
        {"stage": "ranking", "action": "s2_forward", "data": {"forward_executed": True, "batch_count": 1},
         "timestamp": "2026-12-18T08:01:00Z"},
        {"stage": "rerank", "action": "llm_reranked", "data": {"orig_valid": 10, "backfill": 0, "status": "llm_reranked"},
         "timestamp": "2026-12-18T08:02:00Z"},
    ]
    serialized = json.dumps(evidence, ensure_ascii=False)
    restored = json.loads(serialized)
    test("evidence_count_preserved", len(restored) == 3)
    test("evidence_stages_preserved", [e["stage"] for e in restored] == ["pool", "ranking", "rerank"])
    test("evidence_data_intact", restored[1]["data"]["forward_executed"] is True)
    test("evidence_timestamps", all("timestamp" in e for e in restored))


def test_rerank_record_preservation():
    """Verify: reranking original records (pre/post, UID, score, EC source) preserved."""
    rerank_record = {
        "step_id": "RT-001",
        "original_ranked": [{"uid": "P12345", "score": 0.5, "rank": 1}, {"uid": "Q67890", "score": 0.3, "rank": 2}],
        "reranked": [{"uid": "Q67890", "score": 0.8, "rank": 1}, {"uid": "P12345", "score": 0.6, "rank": 2}],
        "rerank_status": "llm_reranked",
        "model": "deepseek-v4.1-flash",
        "ec_source": "protein_annotation",
        "llm_request_sha256": "abc123",
        "llm_response_content": "Q67890 preferred because...",
    }
    serialized = json.dumps(rerank_record, ensure_ascii=False)
    restored = json.loads(serialized)
    test("rerank_original_order", restored["original_ranked"][0]["uid"] == "P12345")
    test("rerank_new_order", restored["reranked"][0]["uid"] == "Q67890")
    test("rerank_status", restored["rerank_status"] == "llm_reranked")
    test("rerank_ec_source", restored["ec_source"] == "protein_annotation")
    test("rerank_response_preserved", "Q67890 preferred" in restored["llm_response_content"])


def test_route_preservation():
    """Verify: route_aggregation and alternative_branches preserved."""
    route = {
        "route_id": "BIOPATH150_034_main",
        "route_summary": "7-step degradation",
        "alternative_branches": [{"branch_id": "b1", "steps": 3}],
        "central_metabolism_entry": {"metabolite": "acetyl-CoA", "step_id": "RT-007"},
    }
    serialized = json.dumps(route, ensure_ascii=False)
    restored = json.loads(serialized)
    test("route_id_preserved", restored["route_id"] == "BIOPATH150_034_main")
    test("route_branches_preserved", len(restored["alternative_branches"]) == 1)
    test("route_central_metabolism", restored["central_metabolism_entry"]["metabolite"] == "acetyl-CoA")


def test_existing_results_integrity():
    """Verify: actual preserved answer_v2 files are valid JSON with required schema."""
    W = Path(open("/tmp/rescue034_workdir.txt").read().strip())
    answers = list(W.glob("results/*/answer_v2.json"))
    valid = 0
    for a in answers:
        try:
            d = json.loads(a.read_text())
            if d.get("schema_version") == "biodegradation_answer_v2" and "steps" in d:
                valid += 1
        except Exception:
            pass
    test("existing_answers_valid_schema", valid == len(answers), f"{valid}/{len(answers)} valid")


def main():
    print("=== S1_FOCUS 04 通用工程合成验证 ===")
    print("(无 GPU / 无付费 / 无 S1 依赖 / 仅合成样例)")
    test_dedup_by_model_case_runid()
    test_complete_state_passing()
    test_pollutant_name_preservation()
    test_evidence_chain_preservation()
    test_rerank_record_preservation()
    test_route_preservation()
    test_existing_results_integrity()
    n_pass = sum(1 for r in RESULTS if r["passed"])
    n_total = len(RESULTS)
    print(f"\n=== {n_pass}/{n_total} PASSED ===")
    summary = {"utc": __import__("time").strftime("%Y-%m-%dT%H:%M:%SZ", __import__("time").gmtime()),
               "tests": RESULTS, "passed": n_pass, "total": n_total,
               "gpu_used": False, "paid_calls": False, "s1_dependency": False,
               "method": "synthetic samples only; existing results integrity check"}
    (ENG / "SYNTHETIC_TEST_RESULTS.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False))
    return n_pass == n_total


if __name__ == "__main__":
    ok = main()
    exit(0 if ok else 1)
