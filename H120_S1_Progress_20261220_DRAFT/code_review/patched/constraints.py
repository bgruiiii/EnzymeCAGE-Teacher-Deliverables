"""Intake 结构化契约 —— LLM 抽取的目标 schema，也是调度器唯一消费的数据形态。

字段设计原则：
- 只放"可被下游确定性消费"的字段（枚举/数值/字符串），不放自由文本推理；
- 未识别的字段一律 None/空列表，不用默认值假装已知；
- `missing_critical` 显式列出下游执行必需的缺失项，供调度器决定"先追问"还是"带缺口执行"。
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class IntentType(str, Enum):
    ENZYME_RECOMMENDATION = "enzyme_recommendation"
    MICROBE_RECOMMENDATION = "microbe_recommendation"
    TRAIT_QUERY = "trait_query"
    REACTION_EXPLORATION = "reaction_exploration"
    PATHWAY_PREDICTION = "pathway_prediction"
    GENERAL_QUESTION = "general_question"


class OxygenCondition(str, Enum):
    AEROBIC = "aerobic"
    ANAEROBIC = "anaerobic"
    MIXED = "mixed"  # [S1_ENTRY_PATCH] 兼容题面 mixed（兼性/兼氧）


class OutputScope(str, Enum):
    SINGLE_STEP = "single_step"
    MULTI_STEP = "multi_step"
    FULL_PATHWAY = "full_pathway"


class EvidenceRequirement(str, Enum):
    DATABASE_ONLY = "database_only"
    PREDICTIONS_ALLOWED = "predictions_allowed"


class EnvironmentMatrix(str, Enum):
    WASTEWATER = "wastewater"
    SOIL = "soil"
    SLUDGE = "sludge"


class SubstrateRef(BaseModel):
    name: Optional[str] = None
    smiles: Optional[str] = None
    cas: Optional[str] = None


class RouteScope(BaseModel):
    chosen_route_name: Optional[str] = None
    via_intermediates: list[str] = Field(default_factory=list)
    target_endpoint: Optional[str] = None
    target_endpoint_smiles: Optional[str] = None


class Environment(BaseModel):
    ph: Optional[float] = Field(default=None, ge=0.0, le=14.0)
    temperature_c: Optional[float] = Field(default=None, ge=-20.0, le=120.0)
    salinity: Optional[str] = None
    matrix: Optional[EnvironmentMatrix] = None


class OrganismScope(BaseModel):
    species: Optional[str] = None
    strain: Optional[str] = None


class Constraints(BaseModel):
    oxygen_condition: Optional[OxygenCondition] = None
    route_scope: RouteScope = Field(default_factory=RouteScope)
    environment: Environment = Field(default_factory=Environment)
    organism_scope: OrganismScope = Field(default_factory=OrganismScope)
    output_scope: OutputScope = OutputScope.SINGLE_STEP
    evidence_requirement: EvidenceRequirement = EvidenceRequirement.PREDICTIONS_ALLOWED
    depth_limit: Optional[int] = Field(default=None, ge=1, le=20)


class IntakeResult(BaseModel):
    """一次 intake 的最终产物；`degraded=True` 表示抽取失败后的兜底结果。"""

    intent: IntentType
    confidence: float = Field(ge=0.0, le=1.0)
    substrate: SubstrateRef = Field(default_factory=SubstrateRef)
    constraints: Constraints = Field(default_factory=Constraints)
    missing_critical: list[str] = Field(default_factory=list)
    raw_query: str = ""
    degraded: bool = False
    degrade_reason: Optional[str] = None