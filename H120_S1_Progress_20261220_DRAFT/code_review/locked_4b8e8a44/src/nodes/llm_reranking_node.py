# src/nodes/llm_reranking_node.py
# M5: LLM 重排序节点
# 对 EnzymeCAGE Top-N 排序结果结合目标有向反应化学转化类别与冻结库客观催化注释执行上下文重排

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from src.schemas.evidence import EvidenceRecord, RankedEnzyme, RerankedEnzyme
from src.state import EnzymeCrewState
from src.tools.enzyme_pool_builder import FrozenUIDECIndex
from src.utils.llm import call_dashscope

logger = logging.getLogger(__name__)

RERANK_SYSTEM_PROMPT = """你是酶学与环境生物降解催化专家。给定目标化学反应（底物>>产物）以及 EnzymeCAGE 排出的 Top-N 候选酶（附模型几何排序分及本地冻结数据库中已登记的客观 EC 催化分类线索），请对这组候选酶重新排序。

核心判别优先级：
1. 反应催化大类与机理相容性（最高优先级）：核对目标反应的化学键变化类型（EC 1 氧化还原、EC 2 基团转移、EC 3 水解、EC 4 裂合/脱羧、EC 5 异构、EC 6 连接）是否与候选酶已知 EC 功能一致；若原排第 1 的蛋白属于明显冲突的催化大类（例如氧化还原反应混入水解酶 3.x 或转氨酶 2.6.1），必须将其降级并提拔催化类别与底物官能团匹配的候选酶。
2. EnzymeCAGE 模型排序分（口袋-底物几何亲和度）：在催化反应类别相容的候选中，优先尊重高模型分数。
3. 环境降解适用性与稳定性（污水处理/环境微生物背景）。

严格红线：
- 只能对输入给定的 UID 集合重排，严禁新增、修改或删除任何 UID；
- 严禁编造输入与客观生化定义之外的蛋白事实；若某 UID 标注 `known_db_ec=unannotated`，不因其缺号机械置底，按模型分数与已知冲突项综合排序；
- 只输出纯 JSON 数组，不要 markdown 代码块、不要多余文字：
[{"uid": "P12345", "reranked_rank": 1, "rerank_rationale": "...", "confidence": 0.85}, ...]
"""

_default_uid_ec_index: Optional[FrozenUIDECIndex] = None


def _get_uid_ec_index() -> FrozenUIDECIndex:
    global _default_uid_ec_index
    if _default_uid_ec_index is None:
        _default_uid_ec_index = FrozenUIDECIndex()
    return _default_uid_ec_index


def _extract_json_array(text: str) -> list:
    """从 LLM 文本响应中稳健抽取 JSON 数组（容忍 ```json 围栏与前后噪声）。"""
    cleaned = re.sub(r"```(?:json)?", "", text or "").strip()
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, list):
            return parsed
    except json.JSONDecodeError:
        pass
    start = cleaned.find("[")
    end = cleaned.rfind("]")
    if start != -1 and end != -1 and end > start:
        return json.loads(cleaned[start : end + 1])
    raise ValueError("响应中未找到合法 JSON 数组")


def _build_prompt(
    reaction_smiles: str,
    top_n: Sequence[RankedEnzyme],
    *,
    uid_ec_map: Optional[Dict[str, List[str]]] = None,
    reaction_context: Optional[str] = None,
) -> str:
    lines = [f"目标有向反应 SMILES: {reaction_smiles}"]
    if reaction_context:
        lines.append(f"步骤/反应类型上下文: {reaction_context}")
    lines.append("")
    lines.append("候选酶（EnzymeCAGE 初始排序 + 本地冻结库客观 EC 注释）:")
    ec_lookup = uid_ec_map or {}
    for e in top_n:
        ecs = ec_lookup.get(e.uid) or []
        ec_str = ";".join(ecs) if ecs else "unannotated"
        lines.append(
            f"  rank={e.rank}  uid={e.uid}  model_score={e.score:.4f}  known_db_ec={ec_str}"
        )
    lines.append("")
    lines.append(f"请对上述 {len(top_n)} 个酶完成催化相容性核验与重排序，只输出 JSON 数组。")
    return "\n".join(lines)


def _identity_passthrough(top_n: Sequence[RankedEnzyme], reason: str) -> List[RerankedEnzyme]:
    """LLM 不可用时的诚实回退：保持原排序，理由标注回退原因。"""
    return [
        RerankedEnzyme(
            uid=e.uid,
            original_rank=e.rank,
            reranked_rank=e.rank,
            original_score=e.score,
            rerank_rationale=f"[passthrough] {reason}",
            confidence=None,
        )
        for e in top_n
    ]


def rerank_enzyme_candidates(
    reaction_smiles: str,
    ranked_enzymes: Sequence[RankedEnzyme],
    *,
    uid_ec_map: Optional[Dict[str, List[str]]] = None,
    reaction_context: Optional[str] = None,
    llm_call_fn: Optional[Callable[..., str]] = None,
    max_candidates: int = 10,
) -> Tuple[List[RerankedEnzyme], str, List[str]]:
    """单步与多步共用的 Top-N 酶上下文重排纯逻辑。

    返回: (reranked_list, status, new_uncertainty_flags)
    """
    top_n = list(ranked_enzymes[:max_candidates])
    if not top_n:
        return [], "empty", []

    if uid_ec_map is None:
        try:
            uid_ec_map = _get_uid_ec_index().annotate_uids([e.uid for e in top_n])
        except Exception:  # noqa: BLE001
            uid_ec_map = {}

    flags: List[str] = []
    valid_uids = {e.uid for e in top_n}
    orig_by_uid = {e.uid: e for e in top_n}
    status = "llm_reranked"
    call_fn = llm_call_fn or call_dashscope

    try:
        raw = call_fn(
            prompt=_build_prompt(
                reaction_smiles,
                top_n,
                uid_ec_map=uid_ec_map,
                reaction_context=reaction_context,
            ),
            system_prompt=RERANK_SYSTEM_PROMPT,
            node_name="llm_reranking_node",
        )
        items = _extract_json_array(raw)

        reranked: List[RerankedEnzyme] = []
        seen = set()
        for it in items:
            if not isinstance(it, dict):
                continue
            uid = str(it.get("uid", "")).strip()
            if uid not in valid_uids or uid in seen:
                continue
            seen.add(uid)
            src = orig_by_uid[uid]
            reranked.append(
                RerankedEnzyme(
                    uid=uid,
                    original_rank=src.rank,
                    reranked_rank=int(it.get("reranked_rank", src.rank)),
                    original_score=src.score,
                    rerank_rationale=str(it.get("rerank_rationale", "")).strip()[:500]
                    or "(no rationale)",
                    confidence=(
                        float(it["confidence"])
                        if isinstance(it.get("confidence"), (int, float))
                        else None
                    ),
                )
            )

        missing = [e for e in top_n if e.uid not in seen]
        if missing:
            flags.append(
                f"llm_reranking: {len(missing)} 个 UID 未被 LLM 覆盖，已按原序补回"
            )
            next_rank = (max((r.reranked_rank for r in reranked), default=0)) + 1
            for e in missing:
                reranked.append(
                    RerankedEnzyme(
                        uid=e.uid,
                        original_rank=e.rank,
                        reranked_rank=next_rank,
                        original_score=e.score,
                        rerank_rationale="[appended] LLM 未覆盖，按原序补回",
                        confidence=None,
                    )
                )
                next_rank += 1

        if not reranked:
            raise ValueError("LLM 响应未产出任何合法 UID")

        reranked.sort(key=lambda r: r.reranked_rank)
        for i, r in enumerate(reranked, 1):
            r.reranked_rank = i

    except Exception as e:  # noqa: BLE001 — 重排失败优雅降级为原序 passthrough
        logger.warning(f"[LLMRerankingNode] LLM 重排失败，回退原排序: {e}")
        status = "passthrough_llm_unavailable"
        flags.append(f"llm_reranking 回退原排序（原因: {str(e)[:120]}）")
        reranked = _identity_passthrough(top_n, reason=str(e)[:120])

    return reranked, status, flags


def llm_reranking_node(state: EnzymeCrewState) -> dict:
    """
    LLMRerankingNode (M5): 对 EnzymeCAGE Top-N 结果结合冻结库催化注释做 LLM 重排序。
    """
    if not state.ranked_enzymes:
        logger.warning("[LLMRerankingNode] No ranked enzymes to rerank, skipping")
        return {}

    reaction_smiles = (
        state.candidate_reactions[0].reaction_smiles
        if state.candidate_reactions
        else "(reaction context unavailable)"
    )

    reranked, status, new_flags = rerank_enzyme_candidates(
        reaction_smiles=reaction_smiles,
        ranked_enzymes=state.ranked_enzymes,
        llm_call_fn=call_dashscope,
        max_candidates=10,
    )
    uncertainty_flags = list(state.uncertainty_flags) + new_flags

    evidence = EvidenceRecord(
        stage="reranking",
        action="llm_reranking" if status == "llm_reranked" else "llm_reranking_passthrough",
        data={
            "input_count": min(len(state.ranked_enzymes), 10),
            "output_count": len(reranked),
            "status": status,
            "reaction_context": reaction_smiles[:80],
            "top3_after_rerank": [r.uid for r in reranked[:3]],
        },
        timestamp=datetime.now(timezone.utc).isoformat(),
    )

    return {
        "reranked_enzymes": reranked,
        "uncertainty_flags": uncertainty_flags,
        "evidence_chain": state.evidence_chain + [evidence],
    }
