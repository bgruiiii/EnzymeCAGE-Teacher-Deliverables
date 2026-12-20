"""S1 入口增强：原始题面任务头的确定性字段解析 + 冲突校验 + 字段来源记录。

设计红线（与 WINDOW_PLAN 本地 A 段一致）：
- 保留黄老师的大模型理解节点；本层只做「明示字段补齐 + 冲突校验 + 来源记录」，不替代 LLM。
- 仅解析原题「# 任务」任务头（key:value 块），绝不扫后面的题目模板、示例与枚举。
- 兼容「路线范围」与「氧条件」，含 mixed 与未指定；题面明确值原样保留，原文未指定不补猜。
- 不提供答案、步数、已知产物或外部路线知识；不含 case_id 特判；不改搜索/终点逻辑/预算。
- 纯字段直读版（绕过 LLM）留作以后独立方案，本模块不接入该模式。

本模块为纯函数（re/json/dataclass），作用于 constraints dict，可离线单测，不依赖 pydantic/网络。
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

# 任务头起始标记与终止标记（终止后即为题目模板/示例/枚举，不再解析）
_HEADER_START_RE = re.compile(r"^\s*#\s*任务\s*$", re.MULTILINE)
_HEADER_STOP_RE = re.compile(r"^\s*(?:题目\s*[:：]|#\s*回答要求|#\s*)")
_KV_RE = re.compile(r"^\s*([^:：#][^:：]*?)\s*[:：]\s*(.*?)\s*$")

# 氧条件取值归一（仅认题面明示词；不猜测）
_OXYGEN_MAP = {
    "aerobic": "aerobic", "好氧": "aerobic",
    "anaerobic": "anaerobic", "厌氧": "anaerobic",
    "mixed": "mixed", "兼性": "mixed", "兼氧": "mixed", "兼气": "mixed",
}
_UNSPECIFIED_TOKENS = {"null", "none", "未指定", "未知", "unspecified", "unknown", ""}


@dataclass
class TaskHeader:
    case_id: Optional[str] = None
    pollutant_name_zh: Optional[str] = None
    pollutant_name_en: Optional[str] = None
    oxygen_condition: Optional[str] = None      # aerobic / anaerobic / mixed / None
    oxygen_explicit: bool = False               # 题面是否出现「氧条件」行
    oxygen_unspecified: bool = False            # 题面明示 null/未指定
    oxygen_raw: Optional[str] = None            # 题面氧条件原始值（含括号注释）
    route_scope_name: Optional[str] = None      # 「路线范围」原样值
    route_explicit: bool = False
    header_text: str = ""
    fields_present: List[str] = field(default_factory=list)


def _normalize_oxygen(raw: str) -> tuple[Optional[str], bool]:
    """把题面氧条件值归一为 enum；返回 (oxygen, unspecified)。仅认明示词，未指定不补猜。"""
    val = (raw or "").strip()
    # 剥离括号注释： "aerobic（好氧）" -> "aerobic"；"mixed（兼性）" -> "mixed"
    head = re.split(r"[（(]", val, maxsplit=1)[0].strip()
    low = head.lower()
    if low in _UNSPECIFIED_TOKENS or val.lower() in _UNSPECIFIED_TOKENS:
        return None, True
    if low in _OXYGEN_MAP:
        return _OXYGEN_MAP[low], False
    if head in _OXYGEN_MAP:
        return _OXYGEN_MAP[head], False
    # 括号内中文兜底（仅当头部无法识别时）
    inner = re.search(r"[（(]([^）)]*)[）)]", val)
    if inner:
        zh = inner.group(1).strip()
        if zh in _OXYGEN_MAP:
            return _OXYGEN_MAP[zh], False
    # 无法识别为明示枚举：不猜测，按未指定处理（但保留 raw 供审计）
    return None, True


def parse_task_header(query: str) -> TaskHeader:
    """仅解析「# 任务」任务头 key:value 块；遇到题目/回答要求/空行即停。通用，无 case_id 特判。"""
    h = TaskHeader()
    q = query or ""
    m_start = _HEADER_START_RE.search(q)
    if not m_start:
        return h  # 无任务头：不解析（不扫全文模板）
    body = q[m_start.end():].lstrip("\n")  # 去掉「# 任务」行后的前导换行
    header_lines: List[str] = []
    for line in body.splitlines():
        if not line.strip():
            break  # 空行结束任务头
        if _HEADER_STOP_RE.match(line):
            break  # 题目/回答要求/下一标题：停止
        header_lines.append(line)
    h.header_text = "\n".join(header_lines)
    for line in header_lines:
        m = _KV_RE.match(line)
        if not m:
            continue
        key, val = m.group(1).strip(), m.group(2).strip()
        if key == "case_id":
            h.case_id = val or None
            h.fields_present.append("case_id")
        elif key == "污染物中文名":
            h.pollutant_name_zh = val or None
            h.fields_present.append("pollutant_name_zh")
        elif key == "污染物英文名":
            h.pollutant_name_en = val or None
            h.fields_present.append("pollutant_name_en")
        elif key == "氧条件":
            h.oxygen_explicit = True
            h.oxygen_raw = val
            ox, unspec = _normalize_oxygen(val)
            h.oxygen_condition = ox
            h.oxygen_unspecified = unspec
            h.fields_present.append("oxygen_condition")
        elif key == "路线范围":
            h.route_explicit = True
            h.route_scope_name = val or None  # 原样保留（含 II / to X，不拆分）
            h.fields_present.append("route_scope_name")
    return h


def enhance_with_face(
    merged_constraints: Optional[Dict[str, Any]],
    header: TaskHeader,
) -> Dict[str, Any]:
    """在已合并 constraints 上强制题面明示字段（路线名/氧条件）原样权威，校验 LLM 冲突，记录来源。

    返回 {constraints, conflicts, provenance, header_fields}。不改 target_endpoint/via/搜索/预算。
    氧未指定时不补猜（移除任何 LLM 猜测值），并记录冲突。
    """
    merged: Dict[str, Any] = copy.deepcopy(merged_constraints or {})
    conflicts: List[Dict[str, Any]] = []
    provenance: Dict[str, str] = {}

    # 路线范围：题面明示值原样权威
    if header.route_explicit and header.route_scope_name:
        rs = dict(merged.get("route_scope") or {})
        llm_route = rs.get("chosen_route_name")
        if llm_route is not None and llm_route != header.route_scope_name:
            conflicts.append({
                "field": "route_scope.chosen_route_name",
                "face_value": header.route_scope_name,
                "llm_value": llm_route,
                "resolution": "face_verbatim_authoritative",
            })
            provenance["route_scope.chosen_route_name"] = "conflict_resolved_to_face"
        else:
            provenance["route_scope.chosen_route_name"] = "face_header_verbatim"
        rs["chosen_route_name"] = header.route_scope_name
        merged["route_scope"] = rs

    # 氧条件：题面明示值原样权威；未指定不补猜
    if header.oxygen_explicit:
        llm_ox = merged.get("oxygen_condition")
        if header.oxygen_unspecified or header.oxygen_condition is None:
            if llm_ox is not None:
                conflicts.append({
                    "field": "oxygen_condition",
                    "face_value": "unspecified",
                    "llm_value": llm_ox,
                    "resolution": "face_unspecified_no_guess",
                })
            merged["oxygen_condition"] = None
            provenance["oxygen_condition"] = "face_header_unspecified"
        else:
            face_ox = header.oxygen_condition
            if llm_ox is not None and llm_ox != face_ox:
                conflicts.append({
                    "field": "oxygen_condition",
                    "face_value": face_ox,
                    "llm_value": llm_ox,
                    "resolution": "face_verbatim_authoritative",
                })
                provenance["oxygen_condition"] = "conflict_resolved_to_face"
            else:
                provenance["oxygen_condition"] = "face_header_verbatim"
            merged["oxygen_condition"] = face_ox

    return {
        "constraints": merged,
        "conflicts": conflicts,
        "provenance": provenance,
        "header_fields": {
            "case_id": header.case_id,
            "pollutant_name_en": header.pollutant_name_en,
            "pollutant_name_zh": header.pollutant_name_zh,
            "route_scope_name": header.route_scope_name,
            "oxygen_condition": header.oxygen_condition,
            "oxygen_unspecified": header.oxygen_unspecified,
            "fields_present": header.fields_present,
        },
    }