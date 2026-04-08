"""演练引擎单元测试."""
import sys
import tempfile
from pathlib import Path

# 添加项目根目录到路径，以便使用 src. 包导入
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.drill_engine import DrillEngine
from src.indicator_parser import load_indicators, get_all_indicators
from src.models import (
    IndicatorNode,
    AuditFinding,
    DrillSession,
    DrillQuestion,
    Severity,
)


# 测试数据路径
DATA_PATH = PROJECT_ROOT / "data" / "indicators_sample.yaml"


class MockHistoryKB:
    """Mock 历史知识库，用于测试."""

    def __init__(self):
        self._findings = []
        # 预设一些测试数据
        self._findings.append(
            AuditFinding(
                id="f001",
                year=2023,
                department="心内科",
                indicator_id="1.1.1",
                question="住院患者死亡率超标",
                answer="已整改，加强重症监护",
                severity=Severity.HIGH,
            )
        )
        self._findings.append(
            AuditFinding(
                id="f002",
                year=2023,
                department="心内科",
                indicator_id="1.1.2",
                question="院内感染发生率偏高",
                answer="已加强消毒隔离措施",
                severity=Severity.MEDIUM,
            )
        )
        self._findings.append(
            AuditFinding(
                id="f003",
                year=2024,
                department="ICU",
                indicator_id="1.1.1",
                question="ICU住院患者死亡率未达标",
                answer="已优化ICU收治流程",
                severity=Severity.HIGH,
            )
        )

    def get_by_department(self, department: str):
        return [f for f in self._findings if f.department == department]

    def get_by_year(self, year: int):
        return [f for f in self._findings if f.year == year]

    def get_by_indicator(self, indicator_id: str):
        return [f for f in self._findings if f.indicator_id == indicator_id]

    def keyword_search(self, query: str):
        import re
        pattern = re.compile(f".*{re.escape(query)}.*", re.IGNORECASE)
        results = []
        for f in self._findings:
            if pattern.search(f.question) or pattern.search(f.answer):
                results.append(f)
        return results

    def all_findings(self):
        return self._findings


def test_select_indicators_by_department():
    """测试 select_indicators 按科室过滤（有历史问题的排前面）."""
    indicators = load_indicators(str(DATA_PATH))
    mock_kb = MockHistoryKB()
    engine = DrillEngine(indicators, mock_kb)

    # 按科室筛选，有历史问题的指标应排在前面
    selected = engine.select_indicators(department="心内科")
    assert isinstance(selected, list), "应返回列表"

    # 心内科有历史问题的指标是 1.1.1 和 1.1.2
    # 验证这两个在列表中
    ids = [ind.id for ind in selected]
    assert "1.1.1" in ids, "应包含指标 1.1.1"
    assert "1.1.2" in ids, "应包含指标 1.1.2"

    # 1.1.1 的历史问题更严重(3分)，应该排在 1.1.2(2分) 前面
    idx_1_1_1 = ids.index("1.1.1")
    idx_1_1_2 = ids.index("1.1.2")
    assert idx_1_1_1 < idx_1_1_2, "高严重度的历史问题应排在前面"


def test_select_indicators_by_categories():
    """测试 select_indicators 按类别过滤."""
    indicators = load_indicators(str(DATA_PATH))
    mock_kb = MockHistoryKB()
    engine = DrillEngine(indicators, mock_kb)

    # 只选择医疗质量类别
    selected = engine.select_indicators(categories=["医疗质量"])
    assert isinstance(selected, list), "应返回列表"

    # 医疗质量类别有 3*2*3=18 条叶子指标（每章节每节每指标）
    # 但只选"医疗质量"的话只有第一章
    for ind in selected:
        assert "医疗质量" in ind.category, f"指标 {ind.id} 应属于医疗质量类别"


def test_select_indicators_no_filter():
    """测试 select_indicators 不过滤时返回所有指标."""
    indicators = load_indicators(str(DATA_PATH))
    mock_kb = MockHistoryKB()
    engine = DrillEngine(indicators, mock_kb)

    all_indicators = get_all_indicators(indicators)
    selected = engine.select_indicators()

    assert len(selected) == len(all_indicators), "不过滤时应返回所有指标"


def test_generate_questions_count():
    """测试 generate_questions 生成正确数量的问题."""
    indicators = load_indicators(str(DATA_PATH))
    mock_kb = MockHistoryKB()
    engine = DrillEngine(indicators, mock_kb)

    # 获取所有叶子指标
    all_indicators = get_all_indicators(indicators)

    # 选择前3个指标生成问题
    selected = all_indicators[:3]
    questions = engine.generate_questions(selected)

    # 每个指标最多3个问题
    # 第一个指标(1.1.1)有历史问题，会使用指标自带问题
    assert isinstance(questions, list), "应返回列表"

    # 检查返回的每个问题都是 DrillQuestion 类型
    for q in questions:
        assert isinstance(q, DrillQuestion), "应返回 DrillQuestion 对象"
        assert q.indicator_id is not None, "问题应关联指标ID"
        assert q.question_text is not None, "问题应有文本内容"


def test_generate_questions_with_history_hint():
    """测试 generate_questions 包含历史提示."""
    indicators = load_indicators(str(DATA_PATH))
    mock_kb = MockHistoryKB()
    engine = DrillEngine(indicators, mock_kb)

    # 选择有心内科历史问题的指标
    all_indicators = get_all_indicators(indicators)
    indicator_1_1_1 = next(ind for ind in all_indicators if ind.id == "1.1.1")

    questions = engine.generate_questions([indicator_1_1_1])

    # 有关历史问题的指标应包含 history_hint
    has_hint = any(q.history_hint is not None for q in questions)
    assert has_hint, "有历史问题的指标生成的问题应包含历史提示"


def test_score_drill_full_marks():
    """测试 score_drill 满分情况."""
    indicators = load_indicators(str(DATA_PATH))
    mock_kb = MockHistoryKB()
    engine = DrillEngine(indicators, mock_kb, dry_run=True)

    # 创建一个演练 session
    session = DrillSession(
        id="test_session_001",
        department="心内科",
        year=2024,
        indicator_ids=["1.1.1", "1.1.2"],
    )

    # 充分回答（包含关键词且长度足够长）
    answers = {
        "1.1.1": "住院患者死亡率控制措施包括：加强重症监护，严格执行危重患者抢救流程，定期分析死亡率数据，优化诊疗方案，加强院内感染防控。",
        "1.1.2": "院内感染发生率控制措施包括：严格执行消毒隔离制度，加强手卫生依从性监测，定期培训医护人员，加强医疗器械消毒管理。",
    }

    score = engine.score_drill(session, answers)

    # 充分回答应高于基础分40
    assert score > 40, f"充分回答应高于40分基础分，实际: {score}"


def test_score_drill_partial_marks():
    """测试 score_drill 部分得分情况."""
    indicators = load_indicators(str(DATA_PATH))
    mock_kb = MockHistoryKB()
    engine = DrillEngine(indicators, mock_kb, dry_run=True)

    session = DrillSession(
        id="test_session_002",
        department="心内科",
        year=2024,
        indicator_ids=["1.1.1", "1.1.2"],
    )

    # 中等长度回答
    answers = {
        "1.1.1": "住院患者死亡率控制措施包括加强重症监护和感染防控",
        "1.1.2": "院内感染控制主要是加强消毒隔离和手卫生",
    }

    score = engine.score_drill(session, answers)

    # 中等回答应高于40但低于满分
    assert 40 < score < 100, f"中等回答应在40-100之间，实际: {score}"


def test_score_drill_zero_marks():
    """测试 score_drill 零分情况."""
    indicators = load_indicators(str(DATA_PATH))
    mock_kb = MockHistoryKB()
    engine = DrillEngine(indicators, mock_kb, dry_run=True)

    session = DrillSession(
        id="test_session_003",
        department="心内科",
        year=2024,
        indicator_ids=["1.1.1"],
    )

    # 空回答
    answers = {
        "1.1.1": "",
    }

    score = engine.score_drill(session, answers)

    assert score == 0.0, f"空回答应得0分，实际: {score}"


def test_score_drill_empty_answers():
    """测试 score_drill 空答案字典."""
    indicators = load_indicators(str(DATA_PATH))
    mock_kb = MockHistoryKB()
    engine = DrillEngine(indicators, mock_kb, dry_run=True)

    session = DrillSession(
        id="test_session_004",
        department="心内科",
        year=2024,
        indicator_ids=["1.1.1"],
    )

    # 无回答
    answers = {}

    score = engine.score_drill(session, answers)

    assert score == 0.0, f"无回答应得0分，实际: {score}"


def test_dry_run_mode_no_llm_call():
    """测试 dry_run 模式不调用 LLM."""
    indicators = load_indicators(str(DATA_PATH))
    mock_kb = MockHistoryKB()

    # 传入 llm_evaluator 但设置 dry_run=True
    class MockLLMEvaluator:
        called = False

        def evaluate(self, indicator, answer):
            MockLLMEvaluator.called = True
            return None

    mock_llm = MockLLMEvaluator()
    engine = DrillEngine(indicators, mock_kb, llm_evaluator=mock_llm, dry_run=True)

    session = DrillSession(
        id="test_session_005",
        department="心内科",
        year=2024,
        indicator_ids=["1.1.1"],
    )

    answers = {"1.1.1": "测试回答内容"}

    # 运行演练
    engine.run_drill(session, answers)

    # dry_run 模式下不应调用 LLM
    assert not MockLLMEvaluator.called, "dry_run 模式不应调用 LLM"


def test_run_drill_returns_evaluation_results():
    """测试 run_drill 返回评估结果."""
    indicators = load_indicators(str(DATA_PATH))
    mock_kb = MockHistoryKB()
    engine = DrillEngine(indicators, mock_kb, dry_run=True)

    session = DrillSession(
        id="test_session_006",
        department="心内科",
        year=2024,
        indicator_ids=["1.1.1", "1.1.2"],
    )

    answers = {
        "1.1.1": "测试回答1",
        "1.1.2": "测试回答2",
    }

    results = engine.run_drill(session, answers)

    assert isinstance(results, list), "应返回列表"
    assert len(results) == 2, "应有2个评估结果"
    for r in results:
        assert hasattr(r, "indicator_id"), "结果应包含 indicator_id"
        assert hasattr(r, "score"), "结果应包含 score"
        assert hasattr(r, "is_pass"), "结果应包含 is_pass"


def test_get_drill_summary():
    """测试 get_drill_summary 生成演练摘要."""
    indicators = load_indicators(str(DATA_PATH))
    mock_kb = MockHistoryKB()
    engine = DrillEngine(indicators, mock_kb, dry_run=True)

    session = DrillSession(
        id="test_session_007",
        department="心内科",
        year=2024,
        indicator_ids=["1.1.1", "1.1.2"],
    )

    answers = {
        "1.1.1": "测试回答1",
        "1.1.2": "测试回答2",
    }

    results = engine.run_drill(session, answers)
    summary = engine.get_drill_summary(session, results)

    assert hasattr(summary, "session_id"), "摘要应包含 session_id"
    assert hasattr(summary, "department"), "摘要应包含 department"
    assert hasattr(summary, "avg_score"), "摘要应包含 avg_score"
    assert hasattr(summary, "pass_rate"), "摘要应包含 pass_rate"
    assert hasattr(summary, "weak_areas"), "摘要应包含 weak_areas"
    assert hasattr(summary, "suggestions"), "摘要应包含 suggestions"


def test_get_next_recommended_indicators():
    """测试 get_next_recommended_indicators 返回未完成的指标."""
    indicators = load_indicators(str(DATA_PATH))
    mock_kb = MockHistoryKB()
    engine = DrillEngine(indicators, mock_kb, dry_run=True)

    # 创建一个已有部分完成的 session
    session = DrillSession(
        id="test_session_008",
        department="心内科",
        year=2024,
        indicator_ids=["1.1.1", "1.1.2"],
    )
    session.scores = {"1.1.1": 80.0}  # 已完成 1.1.1

    recommended = engine.get_next_recommended_indicators(session, n=5)

    assert isinstance(recommended, list), "应返回列表"
    # 不应包含已完成的 1.1.1
    ids = [ind.id for ind in recommended]
    assert "1.1.1" not in ids, "不应包含已完成的指标"


if __name__ == "__main__":
    # 支持直接运行
    import pytest
    pytest.main([__file__, "-v", "--tb=short"])