"""演练引擎核心 - 按指标项向科室发起模拟提问，提供点评反馈."""
from datetime import datetime
from typing import Optional

from .models import (
    IndicatorNode,
    AuditFinding,
    DrillSession,
    DrillQuestion,
    DrillSummary,
    EvaluationResult,
    Severity,
)


class DrillEngine:
    """演练引擎核心类."""

    def __init__(
        self,
        indicators: list[IndicatorNode],
        history_kb,  # HistoryKB instance
        llm_evaluator=None,
        dry_run: bool = False,
    ):
        """初始化演练引擎.

        Args:
            indicators: 指标节点列表
            history_kb: 历史知识库实例
            llm_evaluator: LLM 点评模块（可选）
            dry_run: 是否为 dry_run 模式（不调用 LLM）
        """
        self.indicators = indicators
        self.history_kb = history_kb
        self.llm_evaluator = llm_evaluator
        self.dry_run = dry_run

    def select_indicators(
        self,
        department: Optional[str] = None,
        year: Optional[int] = None,
        categories: Optional[list[str]] = None,
    ) -> list[IndicatorNode]:
        """按条件筛选指标.

        Args:
            department: 科室名称（用于查找相关历史问题）
            year: 年份（用于查找相关历史问题）
            categories: 类别列表（如 ["医疗质量", "护理质量"]）

        Returns:
            筛选后的指标节点列表
        """
        from .indicator_parser import get_all_indicators

        all_indicators = get_all_indicators(self.indicators)

        if not categories:
            categories = []

        filtered = []
        for ind in all_indicators:
            # 按类别筛选
            if categories:
                matched = any(cat in ind.category for cat in categories)
                if not matched:
                    continue
            filtered.append(ind)

        # 如果指定了科室或年份，按相关性排序（有历史问题的排前面）
        if department or year:
            filtered = self._sort_by_relevance(filtered, department, year)

        return filtered

    def _sort_by_relevance(
        self,
        indicators: list[IndicatorNode],
        department: Optional[str],
        year: Optional[int],
    ) -> list[IndicatorNode]:
        """按历史问题相关性排序.

        Args:
            indicators: 指标列表
            department: 科室
            year: 年份

        Returns:
            排序后的指标列表
        """
        scored = []
        for ind in indicators:
            findings = self.history_kb.get_by_indicator(ind.id)
            if department:
                findings = [f for f in findings if f.department == department]
            if year:
                findings = [f for f in findings if f.year == year]
            # 分数 = 历史问题数量 * 严重程度权重
            score = 0
            for f in findings:
                if f.severity == Severity.HIGH:
                    score += 3
                elif f.severity == Severity.MEDIUM:
                    score += 2
                else:
                    score += 1
            scored.append((score, ind))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [ind for _, ind in scored]

    def generate_questions(self, indicators: list[IndicatorNode]) -> list[DrillQuestion]:
        """为指标生成演练问题.

        Args:
            indicators: 指标节点列表

        Returns:
            演练问答对列表
        """
        questions = []
        for ind in indicators:
            # 获取该指标的历史查出问题
            findings = self.history_kb.get_by_indicator(ind.id)

            # 获取指标自带的模拟问题
            indicator_questions = ind.questions if ind.questions else []

            # 如果没有自带问题，生成默认问题
            if not indicator_questions:
                indicator_questions = [
                    f"请说明如何确保{ind.name}指标达到评审标准？",
                    f"针对{ind.name}，科室有哪些改进措施？",
                ]

            for q_text in indicator_questions[:3]:  # 最多3个问题
                # 获取历史提示
                history_hint = None
                severity = Severity.MEDIUM
                if findings:
                    # 使用最新的一条作为提示
                    latest = findings[0]
                    history_hint = f"历史查出问题：{latest.question}"
                    severity = latest.severity

                # 获取参考答案提示
                answer_hint = None
                if findings:
                    answer_hint = findings[0].answer[:100] + "..." if len(findings[0].answer) > 100 else findings[0].answer

                questions.append(
                    DrillQuestion(
                        indicator_id=ind.id,
                        question_text=q_text,
                        history_hint=history_hint,
                        severity=severity,
                        answer_hint=answer_hint,
                    )
                )

        return questions

    def run_drill(
        self, session: DrillSession, answers: dict[str, str]
    ) -> list[EvaluationResult]:
        """运行演练，评估用户作答.

        Args:
            session: 演练会话
            answers: 用户作答 dict[indicator_id, answer]

        Returns:
            每指标的评估结果列表
        """
        from .indicator_parser import find_by_id

        results = []
        for indicator_id, answer in answers.items():
            indicator = find_by_id(indicator_id, self.indicators)
            if not indicator:
                continue

            # 计算分数
            score = self._evaluate_answer(indicator, answer)

            # 生成点评反馈
            feedback = self._generate_feedback(indicator, answer, score)

            # 判断是否通过（60分及格）
            is_pass = score >= 60

            result = EvaluationResult(
                indicator_id=indicator_id,
                score=score,
                max_score=100.0,
                feedback=feedback,
                is_pass=is_pass,
            )
            results.append(result)

            # 更新 session 的分数
            session.add_score(indicator_id, score)

        return results

    def _evaluate_answer(self, indicator: IndicatorNode, answer: str) -> float:
        """评估作答质量.

        Args:
            indicator: 指标节点
            answer: 用户作答

        Returns:
            分数（0-100）
        """
        if not answer or not answer.strip():
            return 0.0

        answer = answer.strip()
        score = 0.0

        # 基础分：回答是否为空（40分）
        score += 40.0

        # 关键词匹配（最多30分）
        keywords = self._extract_keywords(indicator)
        matched = sum(1 for kw in keywords if kw in answer)
        if keywords:
            keyword_score = min(30.0, (matched / len(keywords)) * 30.0)
            score += keyword_score

        # 历史问题参考（最多30分）
        findings = self.history_kb.get_by_indicator(indicator.id)
        if findings:
            # 检查回答是否覆盖了历史问题的整改要点
            history_text = " ".join([f.answer for f in findings])
            history_keywords = self._extract_keywords_from_text(history_text)
            matched_history = sum(1 for kw in history_keywords if kw in answer)
            if history_keywords:
                history_score = min(30.0, (matched_history / len(history_keywords)) * 30.0)
                score += history_score
        else:
            # 无历史问题时，检查回答长度和完整性
            if len(answer) >= 50:
                score += 15.0
            if len(answer) >= 100:
                score += 15.0

        return min(100.0, score)

    def _extract_keywords(self, indicator: IndicatorNode) -> list[str]:
        """从指标中提取关键词."""
        text = f"{indicator.name} {indicator.category}"
        if indicator.questions:
            text += " " + " ".join(indicator.questions)
        return self._extract_keywords_from_text(text)

    def _extract_keywords_from_text(self, text: str) -> list[str]:
        """从文本中提取关键词（2-4字词）."""
        # 简单的中文分词（按标点和空格分割）
        import re
        words = re.findall(r'[\u4e00-\u9fa5]{2,4}', text)
        # 过滤停用词
        stopwords = {"的", "了", "和", "是", "在", "有", "与", "或", "等", "及", "为", "对", "以", "可", "能", "要"}
        return [w for w in set(words) if w not in stopwords]

    def _generate_feedback(
        self, indicator: IndicatorNode, answer: str, score: float
    ) -> str:
        """生成点评反馈.

        Args:
            indicator: 指标节点
            answer: 用户作答
            score: 评分

        Returns:
            点评反馈文本
        """
        strengths = []
        weaknesses = []
        suggestions = []

        if score >= 80:
            strengths.append("回答较为完整，能涵盖主要要点")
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

        # 根据指标类别提供建议
        if "医疗质量" in indicator.category:
            suggestions.append("建议结合最新临床指南和质控要求准备")
        elif "护理质量" in indicator.category:
            suggestions.append("建议熟悉护理操作规程和评价标准")
        elif "感染管理" in indicator.category:
            suggestions.append("建议掌握院感防控要点和监测指标")

        # 构建反馈文本
        feedback_parts = []
        if strengths:
            feedback_parts.append("优点：" + "、".join(strengths))
        if weaknesses:
            feedback_parts.append("不足：" + "、".join(weaknesses))
        if suggestions:
            feedback_parts.append("建议：" + "、".join(suggestions))

        return "；".join(feedback_parts) if feedback_parts else "请继续完善回答"

    def score_drill(self, session: DrillSession, answers: dict[str, str]) -> float:
        """计算演练总分.

        Args:
            session: 演练会话
            answers: 用户作答

        Returns:
            总分（0-100）
        """
        if not answers:
            return 0.0

        # 先运行演练
        self.run_drill(session, answers)

        # 返回平均分
        if not session.scores:
            return 0.0

        return session.get_total_score()

    def get_drill_summary(
        self, session: DrillSession, results: list[EvaluationResult]
    ) -> DrillSummary:
        """生成演练摘要.

        Args:
            session: 演练会话
            results: 评估结果列表

        Returns:
            演练摘要
        """
        from .indicator_parser import find_by_id

        total = len(results)
        if total == 0:
            return DrillSummary(
                session_id=session.id,
                department=session.department,
                year=session.year,
                total_indicators=0,
                answered_count=0,
                pass_rate=0.0,
                avg_score=0.0,
                weak_areas=[],
                suggestions=["请先完成演练题目"],
            )

        passed = sum(1 for r in results if r.is_pass)
        avg_score = sum(r.score for r in results) / total
        pass_rate = passed / total

        # 找出薄弱环节
        weak_areas = []
        for r in results:
            if r.score < 60:
                indicator = find_by_id(r.indicator_id, self.indicators)
                if indicator:
                    weak_areas.append(f"{indicator.name}({r.score}分)")

        # 生成改进建议
        suggestions = []
        if weak_areas:
            suggestions.append(f"薄弱环节：{'、'.join(weak_areas[:3])}")
        if avg_score < 60:
            suggestions.append("总体准备不足，建议加强学习和演练")
        elif avg_score < 80:
            suggestions.append("总体基本达标，建议针对薄弱环节继续改进")
        else:
            suggestions.append("准备充分，望继续保持")

        # 根据年份和科室添加个性化建议
        findings = self.history_kb.get_by_department(session.department)
        if findings:
            high_severity = [f for f in findings if f.severity == Severity.HIGH]
            if high_severity:
                suggestions.append(f"注意：{session.department}历史上有关键问题，需重点关注")

        return DrillSummary(
            session_id=session.id,
            department=session.department,
            year=session.year,
            total_indicators=len(session.indicator_ids) if session.indicator_ids else total,
            answered_count=total,
            pass_rate=pass_rate,
            avg_score=avg_score,
            weak_areas=weak_areas,
            suggestions=suggestions,
        )

    def get_next_recommended_indicators(
        self, session: DrillSession, n: int = 5
    ) -> list[IndicatorNode]:
        """获取下一步推荐的指标.

        Args:
            session: 演练会话
            n: 返回数量

        Returns:
            推荐的指标列表
        """
        from .indicator_parser import get_all_indicators

        # 已完成演练的指标
        completed = set(session.scores.keys())

        # 获取所有指标
        all_indicators = get_all_indicators(self.indicators)

        # 过滤未完成的
        remaining = [ind for ind in all_indicators if ind.id not in completed]

        # 如果有历史问题，按相关性排序
        if session.department:
            remaining = self._sort_by_relevance(remaining, session.department, session.year)

        return remaining[:n]
