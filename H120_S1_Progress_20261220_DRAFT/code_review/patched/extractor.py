"""LLM 约束抽取器。

- LLM 调用通过 `llm_call` 注入（默认用上游适配器，测试用 scripted 桩）。
- 只做「抽取 + JSON 解析 + 一次重试」，不做路由判断；校验在 validator.py。
- 每次尝试（含失败原文）都返回给调用方落盘，便于审计。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Callable, Optional

EXTRACTION_SYSTEM_PROMPT = """你是降解路径系统的请求解析器。从用户输入中抽取结构化字段，返回单个 JSON 对象。

可选 intent：
- enzyme_recommendation：需要推荐降解酶
- microbe_recommendation：需要推荐携带目标酶的微生物
- trait_query：查询微生物性状
- reaction_exploration：探索某底物的可能反应
- pathway_prediction：需要多步降解路径/降解彻底性判断
- general_question：一般性问题

约束字段（无法确定一律填 null，不要猜测）：
- substrate: {name, smiles, cas}
- constraints.oxygen_condition: "aerobic" | "anaerobic" | "mixed" | null
- constraints.route_scope: {chosen_route_name, via_intermediates: [], target_endpoint, target_endpoint_smiles}
- constraints.environment: {ph: number|null, temperature_c: number|null, salinity: string|null, matrix: "wastewater"|"soil"|"sludge"|null}
- constraints.organism_scope: {species, strain}
- constraints.output_scope: "single_step" | "multi_step" | "full_pathway"
- constraints.evidence_requirement: "database_only" | "predictions_allowed"
- constraints.depth_limit: integer|null
- missing_critical: 字符串数组，列出执行该请求必需的、但用户未提供的字段名
- confidence: 0..1

严格只返回 JSON，不要 markdown 围栏，不要在 JSON 外附加解释。"""

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


@dataclass
class ExtractionAttempt:
    attempt: int
    raw_response: str
    parsed: Optional[dict] = None
    error: Optional[str] = None


@dataclass
class ExtractionOutcome:
    parsed: Optional[dict]
    attempts: list[ExtractionAttempt] = field(default_factory=list)


def _parse_json_object(text: str) -> dict:
    """只剥一层围栏后 json.loads；失败抛 ValueError（不修 JSON）。"""
    cleaned = _FENCE_RE.sub("", text.strip()).strip()
    obj = json.loads(cleaned)
    if not isinstance(obj, dict):
        raise ValueError("LLM 输出不是 JSON 对象")
    return obj


def extract_constraints(
    query: str,
    llm_call: Optional[Callable[[str, str], str]] = None,
    max_attempts: int = 2,
) -> ExtractionOutcome:
    """抽取约束。`llm_call(system_prompt, user_message) -> str`；None 则用默认适配器。

    返回 ExtractionOutcome：parsed 为 None 表示全部尝试失败，由 validator 降级。
    """
    if llm_call is None:
        llm_call = _default_llm_call

    attempts: list[ExtractionAttempt] = []
    last_error: Optional[str] = None
    for i in range(1, max_attempts + 1):
        user_msg = f"用户输入：{query}"
        if last_error:
            user_msg += f"\n\n上一次输出无法解析（{last_error}）。请修正后重新只返回一个 JSON 对象。"
        raw = llm_call(EXTRACTION_SYSTEM_PROMPT, user_msg)
        try:
            parsed = _parse_json_object(raw)
            attempts.append(ExtractionAttempt(attempt=i, raw_response=raw, parsed=parsed))
            return ExtractionOutcome(parsed=parsed, attempts=attempts)
        except Exception as exc:  # json 解析/类型错误
            last_error = str(exc)
            attempts.append(ExtractionAttempt(attempt=i, raw_response=raw, error=last_error))
    return ExtractionOutcome(parsed=None, attempts=attempts)


def _default_llm_call(system_prompt: str, user_message: str) -> str:
    """默认适配器：复用既有 OpenAI 兼容客户端（env 注入，无 key 则 fail-closed）。"""
    from pathway_v43.pollutant.real_model import RealModelAdapter  # 延迟导入避免循环

    adapter = RealModelAdapter.from_env()
    return adapter.simple_completion(system_prompt=system_prompt, user_message=user_message)