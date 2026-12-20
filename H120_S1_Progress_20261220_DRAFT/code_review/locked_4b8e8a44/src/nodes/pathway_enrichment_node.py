# src/nodes/pathway_enrichment_node.py
# M5 多步图内闭环节点：将 pathway_agent 产出的单主链多步反应逐段接通
#   反应步 → 双侧反应相似检索 → 催化类别门控建池（B-primary/C-fallback）
#   → EnzymeCAGE 排序 → 被测后端 LLMRerankingNode 上下文重排 + 冻结库 EC 回填
#   → C8 宿主/F1–F15 只读性状注释 → 多步宿主跨步聚合。
#
# 硬红线：
#   - 严守裁定 5：每步独立 reaction_task_id (RT-{16hex})；某步候选池为空或排序失败时
#     诚实记 enzyme=None + uncertainty，严禁跨步借酶。
#   - 严守 T5B：C8 资产已配置时强校验 SHA/字节/行数（fail-closed）；未配置时诚实置空，不编造性状。
#   - 严禁读取任何测试集金标：重排注释与 EC 回填仅读取本地冻结生产库。

from __future__ import annotations

import logging
import os
import re
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

from config.settings import ENZYMECAGE_DRY_RUN
from src.nodes.llm_reranking_node import rerank_enzyme_candidates
from src.nodes.multi_step_bridge_node import _make_reaction_task_id
from src.schemas.evidence import (
    CandidateReaction,
    EvidenceRecord,
    HostTraitAnnotation,
    RankedEnzyme,
    RouteAggregationInput,
    RouteStepHostAnnotation,
)
from src.state import EnzymeCrewState
from src.tools.enzyme_pool_builder import (
    FrozenUIDECIndex,
    build_multistep_enzyme_pool,
)
from src.tools.enzymecage_client import call_enzymecage
from src.tools.reaction_retriever import retrieve_similar_reactions_for_reaction
from src.tools.trait_query import (
    C8AssetError,
    C8TraitAdapter,
    _resolve_c8_asset_paths,
    trait_records_from_annotations,
)
from src.utils.route_step_organism_aggregator import aggregate_route

logger = logging.getLogger(__name__)

NODE_ACTION = "pathway_multistep_enrichment"
TOP_K_ENZYMES_FOR_HOST = 5
TOP_K_ENZYMES_FOR_RERANK = 10
_SAFE_ROUTE_ID_RE = re.compile(r"[^A-Za-z0-9._-]+")

# 可注入测试钩子（None 时走默认生产实现）
_pool_builder_fn: Optional[Callable[..., Tuple[List[str], str, List[str], List[str]]]] = None
_ranker_fn: Optional[Callable[..., List[RankedEnzyme]]] = None
_c8_adapter_factory: Optional[Callable[[str, str], C8TraitAdapter]] = None
_reaction_retriever_fn: Optional[Callable[[str], List[CandidateReaction]]] = None
_reranker_fn: Optional[Callable[..., Any]] = None
_uid_ec_lookup_fn: Optional[Callable[[List[str]], Dict[str, List[str]]]] = None
_default_uid_ec_index: Optional[FrozenUIDECIndex] = None


def set_enrichment_hooks(
    *,
    pool_builder=None,
    ranker=None,
    c8_adapter_factory=None,
    reaction_retriever=None,
    reranker=None,
    uid_ec_lookup=None,
) -> None:
    """测试钩子：注入离线/mock 的检索、建池、排序、重排、UID→EC 或 C8 适配器工厂；全传 None 恢复默认。"""
    global _pool_builder_fn, _ranker_fn, _c8_adapter_factory
    global _reaction_retriever_fn, _reranker_fn, _uid_ec_lookup_fn
    _pool_builder_fn = pool_builder
    _ranker_fn = ranker
    _c8_adapter_factory = c8_adapter_factory
    _reaction_retriever_fn = reaction_retriever
    _reranker_fn = reranker
    _uid_ec_lookup_fn = uid_ec_lookup


def _get_uid_ec_index() -> FrozenUIDECIndex:
    global _default_uid_ec_index
    if _default_uid_ec_index is None:
        _default_uid_ec_index = FrozenUIDECIndex()
    return _default_uid_ec_index


def _sanitize_route_id(raw: Optional[str]) -> str:
    cleaned = _SAFE_ROUTE_ID_RE.sub("_", (raw or "pathway").strip()).strip("_") or "pathway"
    if not cleaned.startswith("R-"):
        cleaned = f"R-{cleaned}"
    return cleaned


def _first_smiles_from_chem_list(items: Any) -> Optional[str]:
    if not isinstance(items, list):
        return None
    parts = []
    for it in items:
        if isinstance(it, dict):
            smi = (it.get("product_smiles_full") or it.get("product_smiles") or it.get("smiles") or "").strip()
            if smi:
                parts.append(smi)
        elif isinstance(it, str) and it.strip():
            parts.append(it.strip())
    return parts[0] if parts else None


def _extract_step_reaction_smiles(item: Dict[str, Any], fallback_substrate: Optional[str]) -> Optional[str]:
    rxn = (item.get("reaction_smiles") or "").strip()
    if rxn and ">>" in rxn:
        return rxn
    sub = (
        item.get("substrate_smiles")
        or item.get("reactant_smiles")
        or item.get("substrate_identity")
        or _first_smiles_from_chem_list(item.get("substrates"))
        or fallback_substrate
        or ""
    ).strip()
    prod = (
        item.get("product_smiles")
        or _first_smiles_from_chem_list(item.get("products"))
        or ""
    ).strip()
    if sub and prod:
        return f"{sub}>>{prod}"
    return None


def _should_enable_multistep_rerank(state: EnzymeCrewState) -> bool:
    if _reranker_fn is not None:
        return True
    if state.pipeline_mode != "m5":
        return False
    if os.environ.get("ENZYMECREW_MULTISTEP_RERANK", "1").strip() == "0":
        return False
    return bool(os.environ.get("LLM_API_BASE_URL", "").strip() and os.environ.get("LLM_API_KEY", "").strip())


def pathway_enrichment_node(state: EnzymeCrewState) -> dict:
    """多步路径下游闭环节点：为 pathway_result 的每一步建池、排序、重排、匹配 C8 宿主/F1-F15 性状并做路线聚合。"""
    if state.fail_closed or state.error:
        return {}

    pr = state.pathway_result or {}
    raw_steps = pr.get("pathway")
    if not isinstance(raw_steps, list) or not raw_steps:
        evidence = EvidenceRecord(
            stage="pathway_enrichment",
            action="pathway_enrichment_skipped_no_steps",
            data={"step_count": 0},
            timestamp=datetime.now(timezone.utc).isoformat(),
        )
        return {
            "multistep_enriched_steps": [],
            "route_aggregation": None,
            "evidence_chain": state.evidence_chain + [evidence],
        }

    route_id = _sanitize_route_id(state.case_id or pr.get("run_id") or "pathway")
    fallback_sub = state.substrate_info.substrate_smiles if state.substrate_info else None
    pool_fn = _pool_builder_fn or build_multistep_enzyme_pool
    rank_fn = _ranker_fn or call_enzymecage
    enable_rerank = _should_enable_multistep_rerank(state)

    ordered_rt_ids: List[str] = []
    enriched_steps: List[Dict[str, Any]] = []
    step_ranked_map: Dict[str, List[RankedEnzyme]] = {}
    all_ranked_uids: List[str] = []
    uncertainties = list(state.uncertainty_flags)

    scored_steps = 0
    reranked_steps = 0
    empty_pool_steps = 0
    prev_prod_smiles: Optional[str] = None

    for idx, raw_item in enumerate(raw_steps, 1):
        item = raw_item if isinstance(raw_item, dict) else {"display_name": str(raw_item)}
        step_id = str(item.get("step_id") or f"S{idx}")
        rt_id = item.get("reaction_task_id") or (
            step_id if step_id.startswith("RT-") else _make_reaction_task_id(route_id, idx, item.get("branch_id"))
        )
        ordered_rt_ids.append(rt_id)

        rxn_smiles = _extract_step_reaction_smiles(
            item,
            fallback_sub if idx == 1 else prev_prod_smiles,
        )
        if rxn_smiles and ">>" in rxn_smiles:
            prev_prod_smiles = rxn_smiles.split(">>", 1)[1].strip() or prev_prod_smiles

        ec_list = item.get("ec_numbers")
        if isinstance(ec_list, str) and ec_list.strip():
            ec_list = [ec_list.strip()]
        elif not isinstance(ec_list, list):
            ec_list = None

        preds_default = [] if idx == 1 else [enriched_steps[idx - 2]["step_id"]]
        step_entry: Dict[str, Any] = {
            "step_id": step_id,
            "order": idx,
            "reaction_task_id": rt_id,
            "branch_id": item.get("branch_id"),
            "predecessor_step_ids": (
                list(item["predecessor_step_ids"])
                if "predecessor_step_ids" in item and item["predecessor_step_ids"] is not None
                else preds_default
            ),
            "reaction_smiles": rxn_smiles or f"{fallback_sub or 'unknown'}>>unknown_product",
            "reaction_type": item.get("display_name") or item.get("reaction_type"),
            "reaction_source": "PREDICTED_BY_TOOL",
            "reaction_database": "EnzymeCrew_Pathway_Agent",
            "reaction_record_id": str(item.get("event_id") or rt_id),
            "enzyme": None,
            "uncertainty": None,
        }
        if item.get("substrates") and item.get("products"):
            step_entry["substrates"] = item["substrates"]
            step_entry["products"] = item["products"]

        if not rxn_smiles:
            empty_pool_steps += 1
            step_entry["uncertainty"] = f"{step_id}: missing reaction_smiles; enzyme ranking skipped (no cross-step fallback)."
            enriched_steps.append(step_entry)
            continue

        # 0) 构造候选反应集合（生产多步若未预置参考反应且未注入自定义 pool_builder，先走有向双侧相似反应检索）
        cand_rxns: List[CandidateReaction] = []
        if _reaction_retriever_fn is not None:
            try:
                cand_rxns = list(_reaction_retriever_fn(rxn_smiles) or [])
            except Exception as exc:  # noqa: BLE001
                logger.warning("[PathwayEnrichmentNode] %s custom reaction retrieval failed: %s", step_id, exc)
        elif _pool_builder_fn is None and not ec_list and not ENZYMECAGE_DRY_RUN:
            try:
                cand_rxns = retrieve_similar_reactions_for_reaction(rxn_smiles, topk=10)
            except (ValueError, OSError) as exc:
                logger.warning("[PathwayEnrichmentNode] %s similar reaction retrieval unavailable: %s", step_id, exc)

        if not cand_rxns:
            cand_rxns = [
                CandidateReaction(
                    reaction_smiles=rxn_smiles,
                    similarity_score=float(item.get("score") or 0.0),
                    source="predicted",
                    source_tag="pathway_agent_step",
                    source_tool="pathway_agent",
                    ec_numbers=ec_list,
                )
            ]

        # 1) 构池（空池或建池失败时按步诚实置空，严禁跨步借酶）
        try:
            final_pool, route_used, _pb, _pc = pool_fn(candidate_reactions=cand_rxns)
        except (ValueError, OSError) as exc:
            empty_pool_steps += 1
            step_entry["uncertainty"] = f"{step_id}: enzyme pool unavailable ({exc}); no cross-step fallback."
            enriched_steps.append(step_entry)
            continue

        if not final_pool:
            empty_pool_steps += 1
            step_entry["uncertainty"] = f"{step_id}: candidate enzyme pool empty; no cross-step fallback."
            enriched_steps.append(step_entry)
            continue

        # 2) EnzymeCAGE 排序
        try:
            ranked = rank_fn(reaction_smiles=rxn_smiles, enzyme_pool_uids=final_pool)
        except Exception as exc:  # noqa: BLE001
            empty_pool_steps += 1
            step_entry["uncertainty"] = f"{step_id}: enzyme ranking failed ({exc}); no cross-step fallback."
            enriched_steps.append(step_entry)
            continue

        if not ranked:
            empty_pool_steps += 1
            step_entry["uncertainty"] = f"{step_id}: enzyme ranking returned empty; no cross-step fallback."
            enriched_steps.append(step_entry)
            continue

        scored_steps += 1
        top_for_rerank = list(ranked[:TOP_K_ENZYMES_FOR_RERANK])

        # 2b) 查询本地冻结生产库客观 UID→EC 注释（供重排核验催化大类 & 回填所选酶 EC）
        uid_ec_map: Dict[str, List[str]] = {}
        try:
            lookup_fn = _uid_ec_lookup_fn or _get_uid_ec_index().annotate_uids
            uid_ec_map = dict(lookup_fn([e.uid for e in top_for_rerank]) or {})
        except Exception as exc:  # noqa: BLE001
            logger.debug("[PathwayEnrichmentNode] %s frozen UID->EC lookup skipped: %s", step_id, exc)

        # 2c) M5 被测后端逐步 LLMRerankingNode 上下文重排
        rerank_status = "not_enabled"
        if enable_rerank and len(top_for_rerank) > 1:
            if _reranker_fn is not None:
                reranked_objs, rerank_status, r_flags = _reranker_fn(
                    rxn_smiles,
                    top_for_rerank,
                    uid_ec_map=uid_ec_map,
                    reaction_context=step_entry["reaction_type"],
                )
            else:
                reranked_objs, rerank_status, r_flags = rerank_enzyme_candidates(
                    reaction_smiles=rxn_smiles,
                    ranked_enzymes=top_for_rerank,
                    uid_ec_map=uid_ec_map,
                    reaction_context=step_entry["reaction_type"],
                )
            for rf in r_flags:
                uncertainties.append(f"{step_id}: {rf}")
            if reranked_objs:
                if rerank_status == "llm_reranked":
                    reranked_steps += 1
                reordered = [
                    RankedEnzyme(uid=r.uid, score=r.original_score, rank=r.reranked_rank)
                    for r in reranked_objs
                ]
                ranked = reordered + list(ranked[TOP_K_ENZYMES_FOR_RERANK:])

        top_ranked = ranked[:TOP_K_ENZYMES_FOR_HOST]
        step_ranked_map[rt_id] = top_ranked
        for re_item in top_ranked:
            if re_item.uid not in all_ranked_uids:
                all_ranked_uids.append(re_item.uid)

        top1 = top_ranked[0]
        top1_ecs = list(uid_ec_map.get(top1.uid) or ec_list or [])
        # 单值 ec_number 字段遵循冻结契约：唯一完整 EC 时直填，多 EC 时单值置 None 并在 ec_set 保留完整集合
        single_ec = top1_ecs[0] if len(top1_ecs) == 1 else None
        step_entry["enzyme"] = {
            "name": f"UniProt:{top1.uid}",
            "ec_number": single_ec,
            "ec_set": top1_ecs,
            "uid": top1.uid,
            "rank": top1.rank,
            "score": top1.score,
            "pool_route": route_used,
            "rerank_status": rerank_status,
            "model_version": state.model_version,
            "confidence": "medium",
        }
        enriched_steps.append(step_entry)

    # 3) C8 宿主 + F1–F15 只读性状注释 + 多步路线聚合
    annotations: List[HostTraitAnnotation] = []
    trait_records = []
    route_agg: Optional[dict] = None
    trait_filter_passed: Optional[bool] = None
    c8_meta: Dict[str, Any] = {}

    if all_ranked_uids:
        lroot, umap = _resolve_c8_asset_paths()
        if not lroot and not umap and _c8_adapter_factory is None:
            note = (
                "pathway_enrichment: C8_LOOKUP_PATH 与 C8_UID_SOURCE_MAP_PATH 未配置，"
                "跳过多步 C8 F1-F15 性状注释（诚实置空，未编造性状）。"
            )
            logger.warning("[PathwayEnrichmentNode] %s", note)
            uncertainties.append(note)
        else:
            try:
                adapter = (
                    _c8_adapter_factory(lroot, umap)
                    if _c8_adapter_factory is not None
                    else C8TraitAdapter(lroot, umap, strict_sha_gate=True)
                )
                annotations, c8_meta = adapter.annotate_uids(all_ranked_uids)
            except C8AssetError as exc:
                uncertainties.append(f"c8_asset_error:{exc}")
                evidence = EvidenceRecord(
                    stage="pathway_enrichment",
                    action=NODE_ACTION,
                    data={"route_id": route_id, "error": str(exc)},
                    timestamp=datetime.now(timezone.utc).isoformat(),
                )
                return {
                    "multistep_enriched_steps": enriched_steps,
                    "route_aggregation": None,
                    "host_trait_annotations": [],
                    "trait_records": [],
                    "trait_filter_passed": None,
                    "fail_closed": True,
                    "error": f"pathway_enrichment c8 asset identity failed: {exc}",
                    "uncertainty_flags": uncertainties,
                    "evidence_chain": state.evidence_chain + [evidence],
                }

            trait_records = trait_records_from_annotations(annotations)
            trait_filter_passed = True

            anns_by_uid: Dict[str, List[HostTraitAnnotation]] = {}
            for ann in annotations:
                anns_by_uid.setdefault(ann.enzyme_uid, []).append(ann)

            step_host_anns: List[RouteStepHostAnnotation] = []
            for rt_id in ordered_rt_ids:
                for re_item in step_ranked_map.get(rt_id, []):
                    for ann in anns_by_uid.get(re_item.uid, []):
                        step_host_anns.append(
                            RouteStepHostAnnotation(
                                reaction_task_id=rt_id,
                                enzyme_uid=re_item.uid,
                                enzyme_rank=max(int(re_item.rank), 1),
                                source_signature=ann.source_signature,
                                host_taxid=ann.host_taxid,
                                host_name=ann.host_name,
                                host_strain=ann.host_strain,
                                host_resolution=ann.host_resolution,
                                host_taxonomy_group=ann.host_taxonomy_group,
                                host_evidence_sources=ann.host_evidence_sources,
                                traits=ann.traits,
                            )
                        )

            if step_host_anns:
                route_agg = aggregate_route(
                    RouteAggregationInput(
                        route_id=route_id,
                        ordered_reaction_task_ids=ordered_rt_ids,
                        step_host_annotations=step_host_anns,
                    )
                )

            if c8_meta.get("not_mapped_uids"):
                uncertainties.append(f"NOT_MAPPED_uids={len(c8_meta['not_mapped_uids'])}")

    evidence = EvidenceRecord(
        stage="pathway_enrichment",
        action=NODE_ACTION,
        data={
            "route_id": route_id,
            "total_steps": len(enriched_steps),
            "scored_steps": scored_steps,
            "reranked_steps": reranked_steps,
            "empty_pool_steps": empty_pool_steps,
            "unique_ranked_uids": len(all_ranked_uids),
            "host_trait_annotations": len(annotations),
            "aggregated_organisms": len((route_agg or {}).get("aggregates") or []),
            "c8_asset_hashes": c8_meta.get("asset_hashes"),
        },
        timestamp=datetime.now(timezone.utc).isoformat(),
    )

    return {
        "multistep_enriched_steps": enriched_steps,
        "route_aggregation": route_agg,
        "host_trait_annotations": annotations,
        "trait_records": trait_records,
        "trait_filter_passed": trait_filter_passed,
        "uncertainty_flags": list(dict.fromkeys(uncertainties)),
        "evidence_chain": state.evidence_chain + [evidence],
    }
