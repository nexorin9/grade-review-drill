"""核心数据模型定义."""
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional


class Severity(Enum):
    """问题严重程度."""
    HIGH = "高"
    MEDIUM = "中"
    LOW = "低"


@dataclass
class IndicatorNode:
    """指标节点."""
    id: str
    name: str
    category: str
    weight: float = 1.0
    is_key: bool = False  # 是否关键指标
    methods: list[str] = field(default_factory=list)  # 评审方式
    children: list["IndicatorNode"] = field(default_factory=list)
    parent_id: Optional[str] = None
    questions: list[str] = field(default_factory=list)  # 模拟评审问题

    def __post_init__(self):
        if not self.id:
            raise ValueError("指标ID不能为空")
        if self.weight < 0:
            raise ValueError("权重不能为负")

    def add_child(self, child: "IndicatorNode"):
        child.parent_id = self.id
        self.children.append(child)

    def is_leaf(self) -> bool:
        return len(self.children) == 0


@dataclass
class AuditFinding:
    """查出问题记录."""
    id: str
    year: int
    department: str
    indicator_id: str
    question: str
    answer: str
    severity: Severity = Severity.MEDIUM
    remediation: Optional[str] = None  # 整改情况
    status: str = "待整改"  # 整改状态

    def __post_init__(self):
        if not self.id:
            raise ValueError("问题ID不能为空")
        if not isinstance(self.year, int) or self.year < 2000 or self.year > 2100:
            raise ValueError(f"年份不合法: {self.year}")


@dataclass
class DrillSession:
    """演练会话."""
    id: str
    department: str
    year: int
    indicator_ids: list[str] = field(default_factory=list)
    questions: list[str] = field(default_factory=list)  # 演练问题
    answers: dict[str, str] = field(default_factory=dict)  # indicator_id -> answer
    scores: dict[str, float] = field(default_factory=dict)  # indicator_id -> score
    created_at: datetime = field(default_factory=datetime.now)

    def __post_init__(self):
        if not self.id:
            raise ValueError("会话ID不能为空")
        if not self.department:
            raise ValueError("科室不能为空")

    def add_answer(self, indicator_id: str, answer: str):
        self.answers[indicator_id] = answer

    def add_score(self, indicator_id: str, score: float):
        if score < 0 or score > 100:
            raise ValueError(f"分数必须在0-100之间: {score}")
        self.scores[indicator_id] = score

    def get_total_score(self) -> float:
        if not self.scores:
            return 0.0
        return sum(self.scores.values()) / len(self.scores)


@dataclass
class EvaluationResult:
    """评估结果."""
    indicator_id: str
    score: float
    max_score: float = 100.0
    feedback: str = ""
    is_pass: bool = False
    strengths: list[str] = field(default_factory=list)
    weaknesses: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)

    def __post_init__(self):
        if self.score < 0 or self.score > self.max_score:
            raise ValueError(f"分数必须在0-{self.max_score}之间")


@dataclass
class DrillQuestion:
    """演练问答对."""
    indicator_id: str
    question_text: str
    history_hint: Optional[str] = None
    severity: Severity = Severity.MEDIUM
    answer_hint: Optional[str] = None

    def __post_init__(self):
        if not self.question_text:
            raise ValueError("问题文本不能为空")


@dataclass
class DrillSummary:
    """演练摘要."""
    session_id: str
    department: str
    year: int
    total_indicators: int
    answered_count: int
    pass_rate: float
    avg_score: float
    weak_areas: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.now)

    def __post_init__(self):
        if self.pass_rate < 0 or self.pass_rate > 1:
            raise ValueError("通过率必须在0-1之间")
