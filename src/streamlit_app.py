"""等级评审演练系统 - Streamlit Web 应用."""
import streamlit as st
import sys
from pathlib import Path
from datetime import datetime
import uuid

# 添加 src 目录到路径
sys.path.insert(0, str(Path(__file__).parent))

from src.indicator_parser import load_indicators, get_all_indicators, find_by_id
from src.history_kb import HistoryKB
from src.drill_engine import DrillEngine
from src.llm_evaluator import LLMEvaluator
from src.models import DrillSession, Severity

# 页面配置
st.set_page_config(
    page_title="等级评审演练系统",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="expanded",
)


def init_session_state():
    """初始化 session state."""
    if "drill_session" not in st.session_state:
        st.session_state.drill_session = None
    if "drill_results" not in st.session_state:
        st.session_state.drill_results = None
    if "drill_summary" not in st.session_state:
        st.session_state.drill_summary = None
    if "indicators" not in st.session_state:
        st.session_state.indicators = None
    if "history_kb" not in st.session_state:
        st.session_state.history_kb = None
    if "drill_engine" not in st.session_state:
        st.session_state.drill_engine = None
    if "dry_run" not in st.session_state:
        st.session_state.dry_run = True


@st.cache_data
def load_indicator_data():
    """加载指标数据（带缓存）."""
    yaml_path = Path(__file__).parent.parent / "data" / "indicators_sample.yaml"
    return load_indicators(str(yaml_path))


def init_components(dry_run: bool = True):
    """初始化组件并缓存到 session state."""
    if st.session_state.indicators is None:
        yaml_path = Path(__file__).parent.parent / "data" / "indicators_sample.yaml"
        st.session_state.indicators = load_indicators(str(yaml_path))

    if st.session_state.history_kb is None:
        db_path = Path(__file__).parent.parent / "data" / "history_kb.db"
        st.session_state.history_kb = HistoryKB(str(db_path))

    if st.session_state.drill_engine is None:
        llm_evaluator = LLMEvaluator(dry_run=dry_run)
        st.session_state.drill_engine = DrillEngine(
            indicators=st.session_state.indicators,
            history_kb=st.session_state.history_kb,
            llm_evaluator=llm_evaluator,
            dry_run=dry_run,
        )


def get_chapters_and_indicators(roots):
    """获取章节和指标的结构化数据."""
    chapters = []
    for root in roots:
        chapter = {
            "id": root.id,
            "name": root.name,
            "category": root.category,
            "weight": root.weight,
            "sections": [],
        }
        for section in root.children:
            section_data = {
                "id": section.id,
                "name": section.name,
                "category": section.category,
                "indicators": [],
            }
            for indicator in section.children:
                section_data["indicators"].append({
                    "id": indicator.id,
                    "name": indicator.name,
                    "category": indicator.category,
                    "is_key": indicator.is_key,
                    "weight": indicator.weight,
                    "methods": indicator.methods,
                    "questions": indicator.questions,
                })
            chapter["sections"].append(section_data)
        chapters.append(chapter)
    return chapters


def get_departments():
    """获取所有科室列表."""
    return [
        "心内科", "骨科", "ICU", "手术室", "急诊科", "儿科", "妇产科",
        "神经内科", "呼吸内科", "消化内科", "普外科", "泌尿外科", "五官科",
        "感染科", "肿瘤科", "康复科", "麻醉科", "放射科", "检验科", "药剂科",
    ]


def get_years():
    """获取年份列表."""
    return [2024, 2023, 2022, 2021, 2020]


def get_status_color(avg_score):
    """根据平均分返回状态颜色."""
    if avg_score is None:
        return "gray"
    if avg_score >= 80:
        return "green"
    elif avg_score >= 60:
        return "yellow"
    else:
        return "red"


def render_header():
    """渲染页头."""
    st.markdown("""
    <div style="background: linear-gradient(90deg, #1a5276 0%, #2980b9 100%); padding: 20px; border-radius: 10px; margin-bottom: 20px;">
        <h1 style="color: white; margin: 0; font-size: 28px;">🏥 等级评审准备演练系统</h1>
        <p style="color: #d5d8dc; margin: 5px 0 0 0; font-size: 14px;">
            模拟评审专家提问 · 历史问题回顾 · 实时点评反馈
        </p>
    </div>
    """, unsafe_allow_html=True)


def render_sidebar():
    """渲染侧边栏."""
    with st.sidebar:
        st.markdown("### 📋 导航")
        page = st.radio(
            "选择功能",
            ["📊 仪表盘概览", "🎯 开始演练", "🔍 历史问题查询", "📝 自测报告"],
            label_visibility="collapsed",
        )
        st.markdown("---")
        st.markdown("### ⚙️ 设置")
        dry_run = st.checkbox("Mock 模式（不调用 LLM）", value=True)
        st.session_state.dry_run = dry_run

        st.markdown("---")
        st.markdown("### ℹ️ 关于")
        st.info(
            "本系统依据中国三级医院评审标准框架设计，"
            "帮助科室模拟评审专家进行自检和准备。"
        )
    return page


def render_dashboard():
    """渲染仪表盘页面."""
    st.markdown("## 📊 仪表盘概览")

    if st.session_state.indicators is None:
        st.warning("请在侧边栏启用组件初始化")
        return

    chapters = get_chapters_and_indicators(st.session_state.indicators)

    # 统计信息
    total_indicators = sum(
        sum(len(s["indicators"]) for s in ch["sections"])
        for ch in chapters
    )
    key_indicators = sum(
        sum(sum(1 for i in s["indicators"] if i["is_key"]) for s in ch["sections"])
        for ch in chapters
    )

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("章节总数", len(chapters))
    col2.metric("指标总数", total_indicators)
    col3.metric("关键指标", key_indicators)
    col4.metric("历史问题", len(st.session_state.history_kb.all_findings()) if st.session_state.history_kb else 0)

    st.markdown("---")

    # 按章节展示指标状态
    st.markdown("### 📑 各章节指标状态")

    for chapter in chapters:
        with st.expander(f"📂 {chapter['name']} ({len(chapter['sections'])} 个小节)", expanded=True):
            # 章节统计
            total_in_chapter = sum(len(s["indicators"]) for s in chapter["sections"])
            key_in_chapter = sum(
                sum(1 for i in s["indicators"] if i["is_key"])
                for s in chapter["sections"]
            )

            col_info = st.columns([1, 1, 1, 4])
            with col_info[0]:
                st.markdown(f"**指标数:** {total_in_chapter}")
            with col_info[1]:
                st.markdown(f"**关键指标:** {key_in_chapter}")
            with col_info[2]:
                st.markdown(f"**权重:** {chapter['weight']}")

            # 获取历史查出问题统计
            all_findings = st.session_state.history_kb.all_findings() if st.session_state.history_kb else []
            chapter_findings = [
                f for f in all_findings
                if any(
                    ind["id"] == f.indicator_id
                    for s in chapter["sections"]
                    for ind in s["indicators"]
                )
            ]

            # 按严重程度分类
            high_severity = [f for f in chapter_findings if f.severity == Severity.HIGH]
            medium_severity = [f for f in chapter_findings if f.severity == Severity.MEDIUM]

            col_severity = st.columns([1, 1, 1])
            with col_severity[0]:
                st.markdown(f"🔴 重大问题: **{len(high_severity)}**")
            with col_severity[1]:
                st.markdown(f"🟡 中等问题: **{len(medium_severity)}**")
            with col_severity[2]:
                st.markdown(f"📋 历史问题总数: **{len(chapter_findings)}**")

            # 进度条（模拟完成度）
            progress = min(100, len(chapter_findings) * 5 + 30)  # 模拟数据
            st.progress(progress/100, text=f"准备进度: {progress}%")

            # 展示各小节指标卡片
            st.markdown("**指标详情:**")
            cols = st.columns(3)
            idx = 0
            for section in chapter["sections"]:
                for indicator in section["indicators"]:
                    with cols[idx % 3]:
                        indicator_findings = [
                            f for f in all_findings
                            if f.indicator_id == indicator["id"]
                        ]
                        finding_count = len(indicator_findings)

                        # 计算模拟评分（基于历史问题）
                        if indicator["is_key"]:
                            base_score = 60 if finding_count == 0 else 45
                        else:
                            base_score = 70 if finding_count == 0 else 55

                        color = get_status_color(base_score)
                        emoji = "🟢" if color == "green" else "🟡" if color == "yellow" else "🔴"

                        key_tag = "⭐" if indicator["is_key"] else ""
                        st.markdown(
                            f"""
                            <div style="padding: 8px; border-left: 4px solid {'#27ae60' if color=='green' else '#f39c12' if color=='yellow' else '#e74c3c'};
                            background: #f8f9fa; margin: 5px 0; border-radius: 4px;">
                                <div style="font-weight: bold;">{emoji} {indicator['id']} {indicator['name']} {key_tag}</div>
                                <div style="font-size: 12px; color: #666;">
                                    权重: {indicator['weight']} | 历史问题: {finding_count} | 预估: {base_score}分
                                </div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
                    idx += 1


def render_drill_page():
    """渲染演练页面."""
    st.markdown("## 🎯 等级评审演练")

    if st.session_state.drill_engine is None:
        st.warning("演练引擎未初始化，请检查配置")
        return

    # 初始化演练会话
    if "drill_started" not in st.session_state:
        st.session_state.drill_started = False
        st.session_state.drill_questions = []
        st.session_state.current_step = "setup"

    # 步骤1: 选择科室和年份
    if st.session_state.current_step == "setup":
        col1, col2 = st.columns(2)
        with col1:
            department = st.selectbox("选择科室", get_departments(), index=0)
        with col2:
            year = st.selectbox("选择年份", get_years(), index=0)

        # 章节选择
        chapters = get_chapters_and_indicators(st.session_state.indicators)
        selected_categories = st.multiselect(
            "选择演练章节（可多选）",
            options=[ch["category"] for ch in chapters],
            default=[ch["category"] for ch in chapters],
        )

        if st.button("🚀 开始演练", type="primary", use_container_width=True):
            # 选择指标
            indicators = st.session_state.drill_engine.select_indicators(
                department=department,
                year=year,
                categories=selected_categories if selected_categories else None,
            )

            if not indicators:
                st.error("没有找到匹配的指标")
                return

            # 生成问题
            questions = st.session_state.drill_engine.generate_questions(indicators)

            # 创建演练会话
            session = DrillSession(
                id=str(uuid.uuid4())[:8],
                department=department,
                year=year,
                indicator_ids=[ind.id for ind in indicators],
            )

            st.session_state.drill_session = session
            st.session_state.drill_questions = questions
            st.session_state.drill_answers = {}
            st.session_state.drill_started = True
            st.session_state.current_step = "answer"
            st.rerun()

    # 步骤2: 作答
    elif st.session_state.current_step == "answer":
        session = st.session_state.drill_session
        questions = st.session_state.drill_questions

        st.markdown(f"### 📋 演练进行中: **{session.department}** - {session.year}年")
        st.markdown(f"共 **{len(questions)}** 道题目，请依次作答")

        # 按指标分组显示问题
        current_indicator_id = None
        for i, q in enumerate(questions):
            if q.indicator_id != current_indicator_id:
                current_indicator_id = q.indicator_id
                indicator = find_by_id(q.indicator_id, st.session_state.indicators)
                st.markdown(f"#### 📌 {indicator.name if indicator else q.indicator_id}")

            # 历史提示
            if q.history_hint:
                st.info(f"💡 历史查出: {q.history_hint}")

            # 问题
            st.markdown(f"**Q{i+1}:** {q.question_text}")

            # 回答输入
            answer_key = f"answer_{q.indicator_id}_{i}"
            if answer_key not in st.session_state.drill_answers:
                st.session_state.drill_answers[answer_key] = ""

            user_answer = st.text_area(
                "请输入您的回答",
                value=st.session_state.drill_answers[answer_key],
                key=answer_key,
                height=80,
                placeholder="输入您的回答...",
            )
            st.session_state.drill_answers[answer_key] = user_answer
            st.markdown("---")

        col1, col2 = st.columns(2)
        with col1:
            if st.button("⬅️ 返回重新选择", use_container_width=True):
                st.session_state.current_step = "setup"
                st.session_state.drill_started = False
                st.rerun()
        with col2:
            if st.button("📤 提交演练", type="primary", use_container_width=True):
                # 收集所有回答
                answers_dict = {}
                for i, q in enumerate(questions):
                    answer_key = f"answer_{q.indicator_id}_{i}"
                    answer = st.session_state.drill_answers.get(answer_key, "")
                    answers_dict[q.indicator_id] = answer

                # 运行演练评分
                results = st.session_state.drill_engine.run_drill(session, answers_dict)
                summary = st.session_state.drill_engine.get_drill_summary(session, results)

                st.session_state.drill_results = results
                st.session_state.drill_summary = summary
                st.session_state.current_step = "result"
                st.rerun()

    # 步骤3: 显示结果
    elif st.session_state.current_step == "result":
        summary = st.session_state.drill_summary
        results = st.session_state.drill_results

        st.markdown("### 📊 演练结果")

        # 总体评分
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("科室", summary.department)
        col2.metric("年份", summary.year)
        col3.metric("总分", f"{summary.avg_score:.1f}分")
        col4.metric("通过率", f"{summary.pass_rate*100:.0f}%")

        # 状态指示
        if summary.avg_score >= 80:
            st.success("🎉 演练通过！准备充分，继续保持。")
        elif summary.avg_score >= 60:
            st.warning("⚠️ 基本达标，建议针对薄弱环节继续改进。")
        else:
            st.error("🔴 需要加强准备，建议认真学习相关指标要求。")

        st.markdown("---")

        # 薄弱环节
        if summary.weak_areas:
            st.markdown("#### 🎯 薄弱环节")
            for area in summary.weak_areas:
                st.markdown(f"- {area}")

        # 改进建议
        if summary.suggestions:
            st.markdown("#### 💡 改进建议")
            for suggestion in summary.suggestions:
                st.markdown(f"- {suggestion}")

        st.markdown("---")

        # 详细评分
        st.markdown("#### 📋 各指标评分详情")
        for result in results:
            indicator = find_by_id(result.indicator_id, st.session_state.indicators)
            indicator_name = indicator.name if indicator else result.indicator_id

            col_score = st.columns([3, 1, 1])
            with col_score[0]:
                st.markdown(f"**{indicator_name}**")
            with col_score[1]:
                score_color = "green" if result.score >= 60 else "red"
                st.markdown(f"<span style='color: {score_color}; font-weight: bold;'>{result.score:.0f}分</span>",
                          unsafe_allow_html=True)
            with col_score[2]:
                status = "✅ 通过" if result.is_pass else "❌ 未通过"
                st.markdown(status)

            if result.feedback:
                st.markdown(f"📝 {result.feedback}")
            st.markdown("---")

        # 重新开始
        if st.button("🔄 重新开始演练", type="primary"):
            st.session_state.current_step = "setup"
            st.session_state.drill_started = False
            st.session_state.drill_session = None
            st.session_state.drill_questions = []
            st.session_state.drill_answers = {}
            st.session_state.drill_results = None
            st.session_state.drill_summary = None
            st.rerun()


def render_history_page():
    """渲染历史问题查询页面."""
    st.markdown("## 🔍 历史查出问题查询")

    if st.session_state.history_kb is None:
        st.warning("历史知识库未初始化")
        return

    # 搜索框
    col1, col2 = st.columns([3, 1])
    with col1:
        query = st.text_input("搜索关键词", placeholder="输入科室、指标或问题描述...")
    with col2:
        search_type = st.selectbox("搜索方式", ["关键词匹配", "语义检索"])

    col_filter1, col_filter2 = st.columns(2)
    with col_filter1:
        dept_filter = st.selectbox(
            "按科室筛选",
            ["全部"] + get_departments(),
        )
    with col_filter2:
        year_filter = st.selectbox(
            "按年份筛选",
            ["全部"] + [str(y) for y in get_years()],
        )

    # 执行搜索
    if query or dept_filter != "全部" or year_filter != "全部":
        findings = []

        if query:
            if search_type == "关键词匹配":
                findings = st.session_state.history_kb.keyword_search(query)
            else:
                findings = st.session_state.history_kb.llm_semantic_search(
                    query, top_k=10, dry_run=st.session_state.dry_run
                )

        if dept_filter != "全部":
            dept_findings = st.session_state.history_kb.get_by_department(dept_filter)
            if query:
                findings = [f for f in findings if f in dept_findings]
            else:
                findings = dept_findings

        if year_filter != "全部":
            year_findings = st.session_state.history_kb.get_by_year(int(year_filter))
            if query or dept_filter != "全部":
                findings = [f for f in findings if f in year_findings]
            else:
                findings = year_findings

        # 去重
        seen = set()
        unique_findings = []
        for f in findings:
            if f.id not in seen:
                seen.add(f.id)
                unique_findings.append(f)

        st.markdown(f"### 找到 **{len(unique_findings)}** 条相关记录")

        if unique_findings:
            for finding in unique_findings:
                # 严重程度颜色
                severity_color = {
                    Severity.HIGH: "#e74c3c",
                    Severity.MEDIUM: "#f39c12",
                    Severity.LOW: "#27ae60",
                }.get(finding.severity, "#95a5a6")

                severity_label = {
                    Severity.HIGH: "🔴 重大",
                    Severity.MEDIUM: "🟡 中等",
                    Severity.LOW: "🟢 轻微",
                }.get(finding.severity, "⚪ 未知")

                with st.expander(f"{severity_label} [{finding.year}] {finding.department} - {finding.indicator_id}"):
                    st.markdown(f"**指标ID:** {finding.indicator_id}")
                    st.markdown(f"**科室:** {finding.department}")
                    st.markdown(f"**年份:** {finding.year}")
                    st.markdown(f"**严重程度:** {severity_label}")

                    st.markdown("**查出问题:**")
                    st.info(finding.question)

                    st.markdown("**整改情况:**")
                    st.success(finding.answer if finding.answer else "暂无整改说明")

                    if finding.remediation:
                        st.markdown(f"**补充说明:** {finding.remediation}")
        else:
            st.info("未找到匹配的记录")
    else:
        # 显示最近的问题
        st.markdown("### 最近的历史查出问题")
        all_findings = st.session_state.history_kb.all_findings()[:20]

        if all_findings:
            for finding in all_findings:
                severity_label = {
                    Severity.HIGH: "🔴",
                    Severity.MEDIUM: "🟡",
                    Severity.LOW: "🟢",
                }.get(finding.severity, "⚪")

                st.markdown(
                    f"{severity_label} **[{finding.year}] {finding.department}** - "
                    f"`{finding.indicator_id}`: {finding.question[:60]}..."
                )
        else:
            st.info("暂无历史查出问题数据")


def render_report_page():
    """渲染自测报告页面."""
    st.markdown("## 📝 自测报告")

    if st.session_state.drill_summary is None:
        st.info("暂无演练记录，请先完成一次演练")

        st.markdown("### 📌 如何开始演练")
        st.markdown("""
        1. 在左侧导航栏选择 **🎯 开始演练**
        2. 选择您的科室和年份
        3. 选择要演练的章节
        4. 按题目要求输入回答
        5. 提交后查看详细评分和反馈
        """)

        if st.session_state.history_kb:
            total_findings = len(st.session_state.history_kb.all_findings())
            st.metric("已有历史问题记录", total_findings)
    else:
        summary = st.session_state.drill_summary
        results = st.session_state.drill_results

        # 报告头部
        st.markdown(f"""
        <div style="background: #f8f9fa; padding: 20px; border-radius: 10px; margin-bottom: 20px;">
            <h3 style="margin: 0;">📋 演练报告</h3>
            <p style="margin: 5px 0; color: #666;">
                科室: <strong>{summary.department}</strong> |
                年份: <strong>{summary.year}</strong> |
                生成时间: <strong>{datetime.now().strftime('%Y-%m-%d %H:%M')}</strong>
            </p>
        </div>
        """, unsafe_allow_html=True)

        # 总体评分卡片
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("总分", f"{summary.avg_score:.1f}", delta="分")
        col2.metric("通过率", f"{summary.pass_rate*100:.0f}%",
                   delta="通过" if summary.pass_rate >= 0.6 else "需改进")
        col3.metric("答题数", summary.answered_count)
        col4.metric("总指标数", summary.total_indicators)

        # 状态
        if summary.avg_score >= 80:
            st.success("🎉 总体评价: 优秀 - 准备充分，望继续保持")
        elif summary.avg_score >= 60:
            st.warning("⚠️ 总体评价: 合格 - 基本达标，建议继续改进")
        else:
            st.error("🔴 总体评价: 不合格 - 需要加强学习和准备")

        st.markdown("---")

        # 薄弱环节分析
        if summary.weak_areas:
            st.markdown("### 🎯 薄弱环节分析")
            for area in summary.weak_areas:
                st.markdown(f"- {area}")

        # 改进建议
        if summary.suggestions:
            st.markdown("### 💡 改进建议")
            for suggestion in summary.suggestions:
                st.markdown(f"- {suggestion}")

        st.markdown("---")

        # 详细评分表格
        st.markdown("### 📊 详细评分")
        import pandas as pd
        df_data = []
        for result in results:
            indicator = find_by_id(result.indicator_id, st.session_state.indicators)
            indicator_name = indicator.name if indicator else result.indicator_id
            is_key = "⭐" if indicator and indicator.is_key else ""

            df_data.append({
                "指标ID": result.indicator_id,
                "指标名称": indicator_name,
                "是否关键": is_key,
                "得分": f"{result.score:.0f}",
                "状态": "✅ 通过" if result.is_pass else "❌ 未通过",
            })

        if df_data:
            df = pd.DataFrame(df_data)
            st.dataframe(df, use_container_width=True, hide_index=True)

        # 导出报告
        st.markdown("---")
        if st.button("📥 导出报告 (HTML)", type="primary"):
            from pathlib import Path
            report_path = Path(__file__).parent.parent / "data" / f"drill_report_{summary.session_id}.html"

            html_content = f"""
            <html>
            <head>
                <meta charset="utf-8">
                <title>等级评审演练报告 - {summary.department} {summary.year}</title>
                <style>
                    body {{ font-family: Arial, sans-serif; margin: 20px; }}
                    .header {{ background: #1a5276; color: white; padding: 20px; border-radius: 10px; }}
                    .metric {{ display: inline-block; margin: 10px 20px; }}
                    table {{ width: 100%; border-collapse: collapse; margin: 20px 0; }}
                    th, td {{ border: 1px solid #ddd; padding: 12px; text-align: left; }}
                    th {{ background: #2980b9; color: white; }}
                    .pass {{ color: green; }} .fail {{ color: red; }}
                </style>
            </head>
            <body>
                <div class="header">
                    <h1>等级评审演练报告</h1>
                    <p>科室: {summary.department} | 年份: {summary.year}</p>
                </div>
                <div class="metrics">
                    <div class="metric"><strong>总分:</strong> {summary.avg_score:.1f}</div>
                    <div class="metric"><strong>通过率:</strong> {summary.pass_rate*100:.0f}%</div>
                </div>
                <h2>评分详情</h2>
                <table>
                    <tr><th>指标ID</th><th>指标名称</th><th>得分</th><th>状态</th></tr>
                    {''.join(f"<tr><td>{r.indicator_id}</td><td>{find_by_id(r.indicator_id, st.session_state.indicators).name if find_by_id(r.indicator_id, st.session_state.indicators) else r.indicator_id}</td><td>{r.score:.0f}</td><td class='{'pass' if r.is_pass else 'fail'}'>{'通过' if r.is_pass else '未通过'}</td></tr>" for r in results)}
                </table>
                <h2>薄弱环节</h2>
                <ul>
                    {''.join(f"<li>{w}</li>" for w in summary.weak_areas)}
                </ul>
                <h2>改进建议</h2>
                <ul>
                    {''.join(f"<li>{s}</li>" for s in summary.suggestions)}
                </ul>
            </body>
            </html>
            """

            with open(report_path, "w", encoding="utf-8") as f:
                f.write(html_content)

            st.success(f"报告已导出到: {report_path}")


def main():
    """主入口."""
    init_session_state()
    init_components(dry_run=st.session_state.get("dry_run", True))

    render_header()
    page = render_sidebar()

    if page == "📊 仪表盘概览":
        render_dashboard()
    elif page == "🎯 开始演练":
        render_drill_page()
    elif page == "🔍 历史问题查询":
        render_history_page()
    elif page == "📝 自测报告":
        render_report_page()


if __name__ == "__main__":
    main()
