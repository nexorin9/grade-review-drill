"""LLM点评模块 - 使用LLM生成指标点评反馈（支持mock和真实API调用）."""
import os
import logging
import hashlib
import time
from dataclasses import dataclass
from typing import Optional, Any

from .models import IndicatorNode, EvaluationResult

logger = logging.getLogger(__name__)


@dataclass
class LLMConfig:
    """LLM配置."""
    model: str = "gpt-3.5-turbo"
    temperature: float = 0.3
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    timeout: int = 30
    max_retries: int = 2


def load_config() -> LLMConfig:
    """从环境变量加载LLM配置.

    Returns:
        LLMConfig配置对象
    """
    api_key = os.environ.get("OPENAI_API_KEY", os.environ.get("OPENAI_API_KEY_KEY", ""))
    base_url = os.environ.get("OPENAI_BASE_URL", None)
    model = os.environ.get("OPENAI_MODEL", "gpt-3.5-turbo")
    temperature = float(os.environ.get("OPENAI_TEMPERATURE", "0.3"))
    timeout = int(os.environ.get("OPENAI_TIMEOUT", "30"))
    max_retries = int(os.environ.get("OPENAI_MAX_RETRIES", "2"))

    return LLMConfig(
        model=model,
        temperature=temperature,
        api_key=api_key,
        base_url=base_url,
        timeout=timeout,
        max_retries=max_retries,
    )


def is_available() -> bool:
    """检测API key是否配置.

    Returns:
        True if API key is available
    """
    config = load_config()
    return bool(config.api_key and config.api_key.strip())


class LRUCache:
    """简单LRU缓存实现."""

    def __init__(self, max_size: int = 100):
        self.max_size = max_size
        self._cache: dict[str, Any] = {}
        self._order: list[str] = []

    def get(self, key: str) -> Optional[Any]:
        if key not in self._cache:
            return None
        # 移动到末尾（最近使用）
        self._order.remove(key)
        self._order.append(key)
        return self._cache[key]

    def set(self, key: str, value: Any) -> None:
        if key in self._cache:
            self._order.remove(key)
        elif len(self._cache) >= self.max_size:
            # 驱逐最旧的
            oldest = self._order.pop(0)
            del self._cache[oldest]
        self._cache[key] = value
        self._order.append(key)

    def clear(self) -> None:
        self._cache.clear()
        self._order.clear()


def _make_cache_key(indicator_id: str, answer: str) -> str:
    """生成缓存键."""
    content = f"{indicator_id}:{answer[:200]}"
    return hashlib.md5(content.encode("utf-8")).hexdigest()


class LLMEvaluator:
    """LLM点评评估器."""

    def __init__(self, config: Optional[LLMConfig] = None, dry_run: bool = False):
        """初始化LLM评估器.

        Args:
            config: LLM配置（None时自动加载）
            dry_run: 是否为dry_run模式（使用mock评估）
        """
        self.config = config or load_config()
        self.dry_run = dry_run
        self._cache = LRUCache(max_size=100)

    def is_available(self) -> bool:
        """检测LLM是否可用（API key配置且非dry_run模式）.

        Returns:
            True if real LLM calls can be made
        """
        return not self.dry_run and is_available()

    def evaluate(self, indicator: IndicatorNode, answer: str) -> EvaluationResult:
        """评估用户作答，生成点评反馈.

        Args:
            indicator: 指标节点
            answer: 用户作答文本

        Returns:
            评估结果（含点评）
        """
        if not answer or not answer.strip():
            return EvaluationResult(
                indicator_id=indicator.id,
                score=0.0,
                max_score=100.0,
                feedback="回答为空，请补充内容后重新提交。",
                is_pass=False,
            )

        # 检查缓存
        cache_key = _make_cache_key(indicator.id, answer)
        cached = self._cache.get(cache_key)
        if cached is not None:
            logger.debug(f"缓存命中: {indicator.id}")
            return cached

        # dry_run 或 API 不可用时使用 mock
        if self.dry_run or not self.is_available():
            result = self._mock_evaluate(indicator, answer)
            self._cache.set(cache_key, result)
            return result

        # 真实API调用
        try:
            result = self._real_evaluate(indicator, answer)
            self._cache.set(cache_key, result)
            return result
        except Exception as e:
            logger.warning(f"LLM调用失败，降级到mock: {e}")
            result = self._mock_evaluate(indicator, answer)
            self._cache.set(cache_key, result)
            return result

    def _mock_evaluate(self, indicator: IndicatorNode, answer: str) -> EvaluationResult:
        """Mock评估（dry_run模式使用）.

        Args:
            indicator: 指标节点
            answer: 用户作答

        Returns:
            基于规则的评估结果
        """
        # 计算基础分
        score = 40.0  # 基础分
        answer = answer.strip()

        # 关键词匹配（最多30分）
        keywords = self._extract_keywords(indicator)
        matched = sum(1 for kw in keywords if kw in answer)
        if keywords:
            keyword_score = min(30.0, (matched / len(keywords)) * 30.0)
            score += keyword_score

        # 回答长度（最多30分）
        if len(answer) >= 50:
            score += 15.0
        if len(answer) >= 100:
            score += 15.0

        score = min(100.0, score)

        # 生成点评
        strengths, weaknesses, suggestions = self._generate_feedback(indicator, answer, score)

        # 构建feedback文本
        feedback_parts = []
        if strengths:
            feedback_parts.append("优点：" + "、".join(strengths))
        if weaknesses:
            feedback_parts.append("不足：" + "、".join(weaknesses))
        if suggestions:
            feedback_parts.append("建议：" + "、".join(suggestions))

        feedback = "；".join(feedback_parts) if feedback_parts else "请继续完善回答"

        return EvaluationResult(
            indicator_id=indicator.id,
            score=score,
            max_score=100.0,
            feedback=feedback,
            is_pass=score >= 60,
            strengths=strengths,
            weaknesses=weaknesses,
            suggestions=suggestions,
        )

    def _real_evaluate(self, indicator: IndicatorNode, answer: str) -> EvaluationResult:
        """真实LLM评估.

        Args:
            indicator: 指标节点
            answer: 用户作答

        Returns:
            LLM生成的评估结果
        """
        prompt = self._build_prompt(indicator, answer)
        response = self._call_llm(prompt)
        return self._parse_llm_response(indicator, answer, response)

    def _build_prompt(self, indicator: IndicatorNode, answer: str) -> str:
        """构建评估prompt.

        Args:
            indicator: 指标节点
            answer: 用户作答

        Returns:
            完整的prompt文本
        """
        category_hint = ""
        if "医疗质量" in indicator.category:
            category_hint = "该指标属于医疗质量类别，建议从临床路径、质量控制、指标监测等方面评价。"
        elif "护理质量" in indicator.category:
            category_hint = "该指标属于护理质量类别，建议从护理操作、病房管理、患者安全等方面评价。"
        elif "感染管理" in indicator.category:
            category_hint = "该指标属于感染管理类别，建议从防控措施、监测数据、手卫生等方面评价。"
        elif "医政管理" in indicator.category:
            category_hint = "该指标属于医政管理类别，建议从制度建设、流程规范、监管执行等方面评价。"

        prompt = f"""你是一位医院等级评审专家，请对以下指标的自查回答进行点评。

指标ID：{indicator.id}
指标名称：{indicator.name}
指标类别：{indicator.category}
是否关键指标：{"是" if indicator.is_key else "否"}
权重：{indicator.weight}

{category_hint}

请根据以下维度进行评价：
1. 回答的完整性和准确性（是否涵盖了指标要求的主要内容）
2. 具体措施的可操作性（是否有具体的执行方案和数据支撑）
3. 与历史查出问题的关联性（是否避免了往年评审中出现的典型问题）

用户作答：
{answer}

请生成JSON格式的点评，包含以下字段：
- score: 评分（0-100，60分为及格线）
- strengths: 优点列表（字符串数组，最多3条）
- weaknesses: 不足列表（字符串数组，最多3条）
- suggestions: 改进建议列表（字符串数组，最多3条）
- is_pass: 是否及格（boolean）

请直接输出JSON，不要包含其他内容。"""
        return prompt

    def _call_llm(self, prompt: str) -> str:
        """调用LLM API.

        Args:
            prompt: 评估prompt

        Returns:
            LLM响应文本

        Raises:
            Exception: 调用失败时抛出异常
        """
        import json

        # 优先使用 openai SDK
        try:
            import openai
            client = openai.OpenAI(
                api_key=self.config.api_key,
                base_url=self.config.base_url,
                timeout=self.config.timeout,
            )

            response = client.chat.completions.create(
                model=self.config.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=self.config.temperature,
            )
            return response.choices[0].message.content or ""
        except ImportError:
            # SDK不可用，使用requests
            pass

        # 使用requests调用
        try:
            import requests

            url = (self.config.base_url or "https://api.openai.com/v1") + "/chat/completions"
            headers = {
                "Authorization": f"Bearer {self.config.api_key}",
                "Content-Type": "application/json",
            }
            payload = {
                "model": self.config.model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": self.config.temperature,
            }

            last_error = None
            for attempt in range(self.config.max_retries + 1):
                try:
                    resp = requests.post(url, headers=headers, json=payload, timeout=self.config.timeout)
                    resp.raise_for_status()
                    data = resp.json()
                    return data["choices"][0]["message"]["content"]
                except Exception as e:
                    last_error = e
                    if attempt < self.config.max_retries:
                        time.sleep(1 * (attempt + 1))
                    continue

            raise last_error or Exception("LLM API调用失败")
        except Exception as e:
            logger.error(f"LLM调用异常: {e}")
            raise

    def _parse_llm_response(
        self, indicator: IndicatorNode, answer: str, response: str
    ) -> EvaluationResult:
        """解析LLM响应.

        Args:
            indicator: 指标节点
            answer: 用户作答
            response: LLM响应文本

        Returns:
            解析后的评估结果
        """
        import json, re

        # 提取JSON
        json_match = re.search(r"\{[\s\S]*\}", response)
        if not json_match:
            # 解析失败，降级到mock
            logger.warning("LLM响应无法解析JSON，降级到mock")
            return self._mock_evaluate(indicator, answer)

        try:
            data = json.loads(json_match.group())
        except json.JSONDecodeError:
            logger.warning("JSON解析失败，降级到mock")
            return self._mock_evaluate(indicator, answer)

        score = float(data.get("score", 0))
        score = max(0.0, min(100.0, score))

        strengths = data.get("strengths", [])
        weaknesses = data.get("weaknesses", [])
        suggestions = data.get("suggestions", [])
        is_pass = bool(data.get("is_pass", score >= 60))

        # 构建feedback文本
        feedback_parts = []
        if strengths:
            feedback_parts.append("优点：" + "、".join(strengths[:3]))
        if weaknesses:
            feedback_parts.append("不足：" + "、".join(weaknesses[:3]))
        if suggestions:
            feedback_parts.append("建议：" + "、".join(suggestions[:3]))

        feedback = "；".join(feedback_parts) if feedback_parts else "请继续完善回答"

        return EvaluationResult(
            indicator_id=indicator.id,
            score=score,
            max_score=100.0,
            feedback=feedback,
            is_pass=is_pass,
            strengths=strengths[:3],
            weaknesses=weaknesses[:3],
            suggestions=suggestions[:3],
        )

    def _extract_keywords(self, indicator: IndicatorNode) -> list[str]:
        """从指标中提取关键词.

        Args:
            indicator: 指标节点

        Returns:
            关键词列表
        """
        import re

        text = f"{indicator.name} {indicator.category}"
        if indicator.questions:
            text += " " + " ".join(indicator.questions)

        words = re.findall(r"[\u4e00-\u9fa5]{2,4}", text)
        stopwords = {"的", "了", "和", "是", "在", "有", "与", "或", "等", "及", "为", "对", "以", "可", "能", "要"}
        return [w for w in set(words) if w not in stopwords]

    def _generate_feedback(
        self, indicator: IndicatorNode, answer: str, score: float
    ) -> tuple[list[str], list[str], list[str]]:
        """生成点评反馈（mock模式）.

        Args:
            indicator: 指标节点
            answer: 用户作答
            score: 评分

        Returns:
            (优点列表, 不足列表, 建议列表)
        """
        strengths = []
        weaknesses = []
        suggestions = []

        answer = answer.strip()

        if score >= 80:
            strengths.append("回答较为完整，能涵盖主要要点")
            if len(answer) >= 100:
                strengths.append("回答详细，有具体措施说明")
        elif score >= 60:
            weaknesses.append("回答基本达标，但仍有完善空间")
            suggestions.append("建议补充更多具体措施和数据支撑")
        else:
            weaknesses.append("回答不够充分，需要重点改进")
            suggestions.append("建议认真学习指标要求，熟悉相关制度和流程")

        # 针对关键指标的额外建议
        if indicator.is_key:
            if score < 80:
                suggestions.append("该指标为关键指标，建议重点准备")

        # 根据指标类别调整建议
        if "医疗质量" in indicator.category:
            if not any("临床" in s or "指南" in s for s in suggestions):
                suggestions.append("建议结合最新临床指南和质控要求准备")
        elif "护理质量" in indicator.category:
            if not any("护理" in s for s in suggestions):
                suggestions.append("建议熟悉护理操作规程和评价标准")
        elif "感染管理" in indicator.category:
            if not any("感染" in s or "防控" in s for s in suggestions):
                suggestions.append("建议掌握院感防控要点和监测指标")
        elif "医政管理" in indicator.category:
            if not any("制度" in s or "流程" in s for s in suggestions):
                suggestions.append("建议完善制度建设，明确流程规范")

        return strengths, weaknesses, suggestions
