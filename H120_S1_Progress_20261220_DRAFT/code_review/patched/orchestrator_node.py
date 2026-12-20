# src/nodes/orchestrator_node.py
# M5: 编排器节点 (LLM 意图分类 + pathway_v43.intake 结构化约束抽取 + 动态路由)
# M3 模式下此节点为 pass-through，直接走固定路由
# [S1_ENTRY_PATCH] 入口增强：保留 LLM 理解节点；新增任务头确定性解析(路线范围/氧条件含mixed/未指定)
#   + 明示字段冲突校验 + 字段来源记录；仅解析任务头不扫模板枚举；不改搜索/终点逻辑/预算。

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from pathway_v43.intake.validator import validate_and_degrade
from pathway_v43.intake.face_header import parse_task_header, enhance_with_face  # [S1_ENTRY_PATCH]
from src.schemas.evidence import EvidenceRecord, IntentClassification, SubstrateInfo
from src.state import EnzymeCrewState
from src.tools.substrate_parser import validate_smiles
from src.utils.llm import call_dashscope

logger = logging.getLogger(__name__)

INTENT_SYSTEM_PROMPT = """你是 EnzymeCrew 智能编排器与请求约束解析器。根据用户输入同时判断意图类型并抽取结构化执行约束（无法确定一律填 null，严禁编造 SMILES）。

可选 intent：
- enzyme_recommendation: 用户提供底物/反应，需要推荐单步降解酶
- microbe_recommendation: 用户需要推荐携带目标酶的微生物
- trait_query: 查询微生物性状（如污水适应性）
- reaction_exploration: 用户想探索某底物的可能单步反应
- pathway_prediction: 用户需要多步/完整降解路径、指定路线还原或完全矿化路径
- general_question: 一般性问题

严格只返回一个 JSON 对象（不要 markdown 代码块，不要附加解释）：
{
  "intent": "pathway_prediction",
  "confidence": 0.95,
  "extracted_entities": {"substrate": "...", "smiles": "..."},
  "substrate": {"name": "...", "smiles": null, "cas": null},
  "constraints": {
    "oxygen_condition": "aerobic" | "anaerobic" | "mixed" | null,
    "route_scope": {
      "chosen_route_name": null,
      "via_intermediates": [],
      "target_endpoint": null,
      "target_endpoint_smiles": null
    },
    "environment": {"ph": null, "temperature_c": null, "salinity": null, "matrix": null},
    "organism_scope": {"species": null, "strain": null},
    "output_scope": "single_step" | "multi_step" | "full_pathway",
    "evidence_requirement": "database_only" | "predictions_allowed",
    "depth_limit": null
  }
}
"""

_MULTISTEP_HINT_RE = re.compile(
    r"(多步|完整降解路径|降解路径|降解路线|矿化路径|主链|\bpathway\b|\bmultistep\b|\bmulti-step\b|\bdegradation\s+(?:I+|pathway|to\s+))",
    re.IGNORECASE,
)
_ROUTE_TO_ENDPOINT_RE = re.compile(
    r"(?:degradation|pathway|route|conversion|oxidation|mineralization)\s*(?:[IVX0-9]+\s*)?(?:\([^)]*\)\s*)?\(?\bto\s+([A-Za-z0-9,\-'\s()]+?)(?:\)|[.;,，。；\n]|$)",
    re.IGNORECASE,
)
_VIA_INTERMEDIATE_RE = re.compile(
    r"\(\s*via\s+([A-Za-z0-9,\-'\s]+?)\s*\)",
    re.IGNORECASE,
)
_ZH_ENDPOINT_RE = re.compile(
    r"(?:降解至|转化为|终点(?:为|是|[:：])\s*)([^\s,，。；;）)\n]+)"
)
_ROUTE_NAME_LABEL_RE = re.compile(
    r"(?:指定路线|路线名称|路线范围|route(?:_name)?|pathway(?:_name)?)\s*[:=：]\s*([^\n;；]+)",  # [S1_ENTRY_PATCH] 增加「路线范围」
    re.IGNORECASE,
)


def _clean_endpoint_phrase(raw: str) -> Optional[str]:
    val = (raw or "").strip().strip(".,;:()[]\"' ")
    # 剥离尾部非化学说明词
    val = re.split(r"\b(?:under|in|with|using|and\s+recommend|for\s+wastewater)\b", val, maxsplit=1, flags=re.IGNORECASE)[0].strip()
    if not val or len(val) > 80:
        return None
    if val.lower() in {"complete mineralization", "mineralization", "central metabolism"}:
        return None
    return val


def extract_deterministic_prompt_constraints(query: str, preset_route_scope: Optional[dict] = None) -> Dict[str, Any]:
    """从题面原文与预置 route_scope 做零幻觉确定性约束提取（仅提取字面明示信号，绝不读测试金标）。

    [S1_ENTRY_PATCH] 路线名/氧条件优先取「# 任务」任务头明示值（含 mixed 与未指定），仅解析任务头，
    不扫题目模板/示例/枚举；题面明确值原样保留，未指定不补猜。终点/via 提取逻辑保持不变。
    """
    q = query or ""
    header = parse_task_header(q)  # [S1_ENTRY_PATCH] 仅任务头

    # 氧条件：任务头明示值优先（含 mixed / null 未指定）；其次预置；不再扫全文模板关键词
    oxygen: Optional[str] = None
    if header.oxygen_explicit:
        oxygen = header.oxygen_condition  # None 表示题面未指定（不补猜）
    elif isinstance(preset_route_scope, dict) and preset_route_scope.get("oxygen_condition") in ("aerobic", "anaerobic", "mixed"):
        oxygen = preset_route_scope["oxygen_condition"]

    chosen_route: Optional[str] = None
    if header.route_explicit and header.route_scope_name:
        chosen_route = header.route_scope_name  # [S1_ENTRY_PATCH] 题面「路线范围」原样
    elif isinstance(preset_route_scope, dict) and preset_route_scope.get("chosen_route_name"):
        chosen_route = str(preset_route_scope["chosen_route_name"]).strip()

    if not chosen_route:
        m_rn = _ROUTE_NAME_LABEL_RE.search(header.header_text or q)
        if m_rn:
            chosen_route = m_rn.group(1).strip()

    search_space = f"{chosen_route or ''}\n{q}"
    target_endpoint: Optional[str] = None
    if isinstance(preset_route_scope, dict) and preset_route_scope.get("target_endpoint"):
        target_endpoint = str(preset_route_scope["target_endpoint"]).strip()
    if not target_endpoint:
        m_to = _ROUTE_TO_ENDPOINT_RE.search(search_space)
        if m_to:
            target_endpoint = _clean_endpoint_phrase(m_to.group(1))
    if not target_endpoint:
        m_zh = _ZH_ENDPOINT_RE.search(q)
        if m_zh:
            target_endpoint = _clean_endpoint_phrase(m_zh.group(1))

    via_list = []
    for m_via in _VIA_INTERMEDIATE_RE.finditer(search_space):
        v = _clean_endpoint_phrase(m_via.group(1))
        if v and v not in via_list:
            via_list.append(v)

    out: Dict[str, Any] = {}
    if oxygen:
        out["oxygen_condition"] = oxygen
    rs: Dict[str, Any] = {}
    if chosen_route:
        rs["chosen_route_name"] = chosen_route
    if via_list:
        rs["via_intermediates"] = via_list
    if target_endpoint:
        rs["target_endpoint"] = target_endpoint
    if isinstance(preset_route_scope, dict) and preset_route_scope.get("target_endpoint_smiles"):
        rs["target_endpoint_smiles"] = str(preset_route_scope["target_endpoint_smiles"]).strip()
    if rs:
        out["route_scope"] = rs
    return out


def _merge_constraints(
    llm_constraints: Optional[dict],
    det_constraints: Dict[str, Any],
    existing_constraints: Optional[dict],
) -> Dict[str, Any]:
    """合并优先级：调用方显式预置 existing_constraints > 校验通过的 LLM constraints > 确定性字面兜底。"""
    merged: Dict[str, Any] = {}
    for src in (det_constraints, llm_constraints or {}, existing_constraints or {}):
        for k, v in src.items():
            if v is None:
                continue
            if k == "route_scope" and isinstance(v, dict):
                cur_rs = dict(merged.get("route_scope") or {})
                for rk, rv in v.items():
                    if rv is not None and rv != [] and rv != "":
                        cur_rs[rk] = rv
                if cur_rs:
                    merged["route_scope"] = cur_rs
            else:
                merged[k] = v
    return merged


def _parse_llm_json(raw_text: str) -> dict:
    cleaned = re.sub(r"```(?:json)?\s*", "", raw_text or "")
    cleaned = re.sub(r"```\s*$", "", cleaned).strip()
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        parsed = json.loads(cleaned[start : end + 1])
        if isinstance(parsed, dict):
            return parsed
    raise ValueError("LLM 未返回合法 JSON 对象")


def orchestrator_node(state: EnzymeCrewState) -> dict:
    """
    OrchestratorNode: 用户意图分类 + intake 约束抽取 + 路由决策
    
    M3 模式: 跳过 LLM，默认 enzyme_recommendation
    M5 模式: 单次 LLM 调用同时完成意图分类与 pathway_v43.intake 结构化约束校验；
             若调用方已显式指定多步 pathway_scope，绝不因传输异常静默退回单步链。
    """
    if state.pipeline_mode == "m3":
        logger.info("[OrchestratorNode] M3 mode: fixed route (enzyme_recommendation)")
        intent = IntentClassification(
            intent="enzyme_recommendation",
            confidence=1.0,
            extracted_entities={},
        )
        return {"intent": intent}

    logger.info("[OrchestratorNode] M5 mode: classifying intent & intake constraints via LLM...")
    preset_multistep = state.pathway_scope in ("multi_step", "full_pathway")
    det_constraints = extract_deterministic_prompt_constraints(state.user_query, state.route_scope)
    uncertainties = list(state.uncertainty_flags)
    validated_llm_constraints: Optional[dict] = None
    candidate_smiles: Optional[str] = None
    candidate_name: Optional[str] = None

    try:
        llm_response = call_dashscope(
            prompt=f"用户输入: {state.user_query}",
            system_prompt=INTENT_SYSTEM_PROMPT,
            node_name="orchestrator_node",
        )
        result = _parse_llm_json(llm_response)
        extracted_entities = result.get("extracted_entities")
        if not isinstance(extracted_entities, dict):
            sub_blk = result.get("substrate") if isinstance(result.get("substrate"), dict) else {}
            extracted_entities = {k: v for k, v in sub_blk.items() if v is not None}

        intent = IntentClassification(
            intent=result["intent"],
            confidence=float(result.get("confidence", 0.9)),
            extracted_entities=extracted_entities,
        )

        sub_blk = result.get("substrate") if isinstance(result.get("substrate"), dict) else {}
        candidate_smiles = sub_blk.get("smiles") or extracted_entities.get("smiles")
        candidate_name = sub_blk.get("name") or extracted_entities.get("substrate")

        if isinstance(result.get("constraints"), dict):
            intake_res = validate_and_degrade(
                {
                    "intent": intent.intent,
                    "confidence": intent.confidence,
                    "substrate": sub_blk or {
                        "name": candidate_name,
                        "smiles": candidate_smiles,
                        "cas": None,
                    },
                    "constraints": result["constraints"],
                },
                state.user_query,
            )
            if not intake_res.degraded:
                validated_llm_constraints = intake_res.constraints.model_dump(mode="json", exclude_none=True)
            else:
                uncertainties.append(f"orchestrator_intake_degraded:{intake_res.degrade_reason}")
    except Exception as e:
        logger.warning(f"[OrchestratorNode] Intent/intake classification failed: {e}")
        uncertainties.append(f"orchestrator_llm_fallback:{str(e)[:160]}")
        if preset_multistep or _MULTISTEP_HINT_RE.search(state.user_query or ""):
            intent = IntentClassification(
                intent="pathway_prediction",
                confidence=0.6,
                extracted_entities={},
            )
        else:
            intent = IntentClassification(
                intent="enzyme_recommendation",
                confidence=0.5,
                extracted_entities={},
            )

    merged_constraints = _merge_constraints(
        validated_llm_constraints,
        det_constraints,
        state.pathway_constraints,
    )

    # [S1_ENTRY_PATCH] 题面明示字段权威化 + LLM 冲突校验 + 字段来源记录（保留 LLM 节点，仅校正明示字段）
    header = parse_task_header(state.user_query)
    enhanced = enhance_with_face(merged_constraints, header)
    merged_constraints = enhanced["constraints"]
    face_conflicts = enhanced["conflicts"]
    face_provenance = enhanced["provenance"]
    for cf in face_conflicts:
        uncertainties.append(f"face_field_conflict:{cf['field']}:{cf['resolution']}")

    out: Dict[str, Any] = {
        "intent": intent,
    }
    if uncertainties != list(state.uncertainty_flags):
        out["uncertainty_flags"] = uncertainties

    # 多步 scope 判定：调用方预置 > intake output_scope > intent == pathway_prediction
    c_scope = merged_constraints.get("output_scope")
    if preset_multistep:
        effective_scope = state.pathway_scope
    elif c_scope in ("multi_step", "full_pathway"):
        effective_scope = c_scope
    elif intent.intent == "pathway_prediction":
        effective_scope = "full_pathway"
    else:
        effective_scope = state.pathway_scope

    if effective_scope in ("multi_step", "full_pathway"):
        out["pathway_scope"] = effective_scope

    if merged_constraints:
        out["pathway_constraints"] = merged_constraints
        if state.route_scope is None:
            rs = merged_constraints.get("route_scope") or {}
            if merged_constraints.get("oxygen_condition") or rs:
                out["route_scope"] = {
                    # [S1_ENTRY_PATCH] 题面未指定氧时保持 null，不注入题面外 "unknown"
                    "oxygen_condition": merged_constraints.get("oxygen_condition"),
                    "chosen_route_name": rs.get("chosen_route_name"),
                    "is_single_continuous_route": True,
                    "notes": (
                        f"target_endpoint={rs['target_endpoint']}"
                        if rs.get("target_endpoint")
                        else None
                    ),
                }

    # 安全底物预绑定：仅当 state.substrate_info 尚未绑定、且抽取到的起始底物 SMILES
    # 字面出现在原始 user_query 中并通过 RDKit 校验时才直接绑定（严防 LLM 幻觉生成 SMILES）。
    if (
        state.substrate_info is None
        and isinstance(candidate_smiles, str)
        and candidate_smiles.strip()
        and candidate_smiles.strip() in (state.user_query or "")
    ):
        canon_smi = validate_smiles(candidate_smiles.strip())
        if canon_smi:
            out["substrate_info"] = SubstrateInfo(
                substrate_smiles=canon_smi,
                substrate_name=str(candidate_name).strip() if candidate_name else None,
                source="user_smiles",
                raw_substrate_smiles=candidate_smiles.strip(),
                provenance="orchestrator_intake_verified_literal_smiles",
            )

    evidence = EvidenceRecord(
        stage="orchestration",
        action=f"intent_classified_as_{intent.intent}",
        data={
            "intent": intent.intent,
            "confidence": intent.confidence,
            "pathway_scope": out.get("pathway_scope", state.pathway_scope),
            "has_pathway_constraints": bool(merged_constraints),
            # [S1_ENTRY_PATCH] 字段来源与冲突审计
            "face_field_provenance": face_provenance,
            "face_field_conflicts": face_conflicts,
            "face_header_fields": enhanced["header_fields"],
        },
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
    out["evidence_chain"] = state.evidence_chain + [evidence]
    return out