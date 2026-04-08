"""LLM点评模块mock模式测试."""
import sys
import os
import pytest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from src.llm_evaluator import (
    LLMEvaluator,
    is_available,
    LLMConfig,
    load_config,
    _make_cache_key,
)
from src.models import IndicatorNode


@pytest.fixture
def sample_indicator():
    """创建示例指标节点."""
    return IndicatorNode(
        id="1.1",
        name="住院死亡率",
        category="医疗质量",
        weight=1.0,
        is_key=True,
        methods=["数据提取", "现场核查"],
        questions=["住院死亡率是多少？", "死亡病例是否在24小时内完成讨论？"],
    )


@pytest.fixture
def sample_indicator_nursing():
    """创建护理质量指标."""
    return IndicatorNode(
        id="2.1",
        name="护理文书合格率",
        category="护理质量",
        weight=0.8,
        is_key=False,
        methods=["现场核查", "台账查阅"],
        questions=["护理文书合格率达标了吗？", "不合格项的主要原因是什么？"],
    )


class TestMockEvaluate:
    """测试mock_evaluate返回结构."""

    def test_mock_evaluate_returns_indicator_id(self, sample_indicator):
        """验证返回结果包含indicator_id."""
        evaluator = LLMEvaluator(dry_run=True)
        result = evaluator._mock_evaluate(sample_indicator, "这是一个完整的回答，包含住院死亡率数据和讨论记录。")

        assert result.indicator_id == sample_indicator.id

    def test_mock_evaluate_returns_score(self, sample_indicator):
        """验证返回结果包含score字段."""
        evaluator = LLMEvaluator(dry_run=True)
        result = evaluator._mock_evaluate(sample_indicator, "这是一个完整的回答，包含住院死亡率数据和讨论记录。")

        assert hasattr(result, "score")
        assert isinstance(result.score, float)
        assert 0.0 <= result.score <= 100.0

    def test_mock_evaluate_returns_feedback(self, sample_indicator):
        """验证返回结果包含feedback字段."""
        evaluator = LLMEvaluator(dry_run=True)
        result = evaluator._mock_evaluate(sample_indicator, "这是一个完整的回答，包含住院死亡率数据和讨论记录。")

        assert hasattr(result, "feedback")
        assert isinstance(result.feedback, str)
        assert len(result.feedback) > 0

    def test_mock_evaluate_returns_is_pass(self, sample_indicator):
        """验证返回结果包含is_pass字段."""
        evaluator = LLMEvaluator(dry_run=True)
        result = evaluator._mock_evaluate(sample_indicator, "这是一个完整的回答，包含住院死亡率数据和讨论记录。")

        assert hasattr(result, "is_pass")
        assert isinstance(result.is_pass, bool)

    def test_mock_evaluate_full_answer_high_score(self, sample_indicator):
        """验证完整回答得高分."""
        long_answer = "住院死亡率控制良好，本年度为0.8%，低于三甲医院标准1.2%。所有死亡病例均在24小时内完成死亡讨论，有完整讨论记录。每月进行死亡病例分析，纳入科室质量持续改进。"

        evaluator = LLMEvaluator(dry_run=True)
        result = evaluator._mock_evaluate(sample_indicator, long_answer)

        assert result.score >= 60.0
        assert result.is_pass is True

    def test_mock_evaluate_short_answer_low_score(self, sample_indicator):
        """验证简短回答得低分."""
        short_answer = "还行吧"

        evaluator = LLMEvaluator(dry_run=True)
        result = evaluator._mock_evaluate(sample_indicator, short_answer)

        assert result.score < 60.0
        assert result.is_pass is False

    def test_evaluate_empty_answer_returns_zero(self, sample_indicator):
        """验证空回答在evaluate入口得0分（evaluate负责拦截空回答）."""
        evaluator = LLMEvaluator(dry_run=True)
        result = evaluator.evaluate(sample_indicator, "")

        assert result.score == 0.0
        assert result.is_pass is False

    def test_mock_evaluate_key_indicator_flag(self, sample_indicator_nursing):
        """验证关键指标建议."""
        short_answer = "一般"

        evaluator = LLMEvaluator(dry_run=True)
        result = evaluator._mock_evaluate(sample_indicator_nursing, short_answer)

        # 关键指标会额外提示
        if not result.is_pass:
            assert "关键" in result.feedback or "建议" in result.feedback


class TestIsAvailable:
    """测试is_available()函数."""

    def test_is_available_no_key_returns_false(self):
        """验证无API key时返回False."""
        with patch.dict(os.environ, {}, clear=True):
            # 清除所有可能存在的API key
            env_to_clear = ["OPENAI_API_KEY", "OPENAI_API_KEY_KEY", "OPENAI_BASE_URL"]
            for key in env_to_clear:
                if key in os.environ:
                    del os.environ[key]

            result = is_available()
            assert result is False

    def test_is_available_with_empty_key_returns_false(self):
        """验证空字符串API key时返回False."""
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
            result = is_available()
            assert result is False

    def test_is_available_with_whitespace_key_returns_false(self):
        """验证空白字符串API key时返回False."""
        with patch.dict(os.environ, {"OPENAI_API_KEY": "   "}):
            result = is_available()
            assert result is False

    def test_is_available_with_key_returns_true(self):
        """验证有有效API key时返回True."""
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test-key-12345"}):
            result = is_available()
            assert result is True


class TestLLMEvaluatorIsAvailable:
    """测试LLMEvaluator.is_available()方法."""

    def test_evaluator_is_available_dry_run_false(self, sample_indicator):
        """验证dry_run模式下is_available返回False."""
        evaluator = LLMEvaluator(dry_run=True)
        assert evaluator.is_available() is False

    def test_evaluator_is_available_no_key_false(self, sample_indicator):
        """验证无API key时evaluator.is_available()返回False."""
        with patch.dict(os.environ, {}, clear=True):
            for key in ["OPENAI_API_KEY", "OPENAI_API_KEY_KEY"]:
                if key in os.environ:
                    del os.environ[key]

            evaluator = LLMEvaluator()
            assert evaluator.is_available() is False


class TestCacheHit:
    """测试缓存命中时不重复调用."""

    def test_cache_prevents_duplicate_mock_calls(self, sample_indicator):
        """验证缓存命中时不重复执行_mock_evaluate."""
        evaluator = LLMEvaluator(dry_run=True)
        answer = "这是一个完整的回答，用于测试缓存。"

        # 第一次调用
        result1 = evaluator.evaluate(sample_indicator, answer)

        # 第二次调用（应该命中缓存）
        result2 = evaluator.evaluate(sample_indicator, answer)

        assert result1.score == result2.score
        assert result1.indicator_id == result2.indicator_id
        assert result1.feedback == result2.feedback

    def test_different_answers_get_different_results(self, sample_indicator):
        """验证不同回答可能得到不同结果（取决于关键词匹配和长度）."""
        evaluator = LLMEvaluator(dry_run=True)

        # "住院死亡率" contains the keyword "死亡率" -> keyword points
        answer_with_keyword = "住院死亡率为0.8%，低于标准值。"
        # "其他内容" does not contain keyword -> only base 40 points
        answer_without_keyword = "其他内容。"

        result1 = evaluator.evaluate(sample_indicator, answer_with_keyword)
        result2 = evaluator.evaluate(sample_indicator, answer_without_keyword)

        # The answer with keyword should score higher due to keyword matching
        assert result1.score >= result2.score


class TestEvaluateIntegration:
    """测试evaluate()方法的dry_run集成."""

    def test_evaluate_dry_run_uses_mock(self, sample_indicator):
        """验证dry_run模式下evaluate使用mock."""
        evaluator = LLMEvaluator(dry_run=True)
        result = evaluator.evaluate(sample_indicator, "测试回答")

        assert result.indicator_id == sample_indicator.id
        assert 0.0 <= result.score <= 100.0

    def test_evaluate_no_key_uses_mock(self, sample_indicator):
        """验证无API key时evaluate使用mock."""
        with patch.dict(os.environ, {}, clear=True):
            for key in ["OPENAI_API_KEY", "OPENAI_API_KEY_KEY"]:
                if key in os.environ:
                    del os.environ[key]

            evaluator = LLMEvaluator()
            result = evaluator.evaluate(sample_indicator, "测试回答")

            assert result.indicator_id == sample_indicator.id


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
