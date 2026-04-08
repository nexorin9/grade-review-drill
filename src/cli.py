"""CLI主入口 - 等级评审演练系统的命令行接口."""
import argparse
import csv
import json
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from .models import AuditFinding, DrillSession, Severity
from .drill_engine import DrillEngine
from .history_kb import HistoryKB
from .indicator_parser import load_indicators, find_by_id
from .llm_evaluator import LLMEvaluator


def main():
    """CLI主入口函数."""
    parser = argparse.ArgumentParser(
        description="等级评审准备演练系统",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", help="子命令")

    # drill 子命令
    drill_parser = subparsers.add_parser("drill", help="按科室+年份运行演练")
    drill_parser.add_argument("--department", type=str, required=True, help="科室名称")
    drill_parser.add_argument("--year", type=int, required=True, help="演练年份")
    drill_parser.add_argument(
        "--categories", type=str, nargs="*", help="指标类别（可选）"
    )
    drill_parser.add_argument("--output", type=str, help="HTML报告输出路径")
    drill_parser.add_argument(
        "--dry-run", action="store_true", help="使用mock模式，不调用LLM"
    )

    # import-findings 子命令
    import_parser = subparsers.add_parser(
        "import-findings", help="批量导入历史查出问题"
    )
    import_parser.add_argument("--file", type=str, required=True, help="CSV或JSON文件路径")
    import_parser.add_argument(
        "--dry-run", action="store_true", help="模拟导入，不实际写入数据库"
    )

    # search 子命令
    search_parser = subparsers.add_parser("search", help="查询历史查出问题")
    search_parser.add_argument("--query", type=str, required=True, help="搜索关键词")
    search_parser.add_argument("--department", type=str, help="科室名称")
    search_parser.add_argument("--year", type=int, help="年份")
    search_parser.add_argument("--top-k", type=int, default=10, help="返回结果数量")

    # report 子命令
    report_parser = subparsers.add_parser("report", help="生成演练报告")
    report_parser.add_argument("--session-id", type=str, help="演练会话ID")
    report_parser.add_argument("--output", type=str, help="报告输出路径")
    report_parser.add_argument(
        "--format", dest="output_format", type=str, choices=["html", "csv"], default="html", help="报告格式"
    )

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    try:
        if args.command == "drill":
            run_drill(args)
        elif args.command == "import-findings":
            run_import_findings(args)
        elif args.command == "search":
            run_search(args)
        elif args.command == "report":
            run_report(args)
    except KeyboardInterrupt:
        print("\n操作已取消")
        sys.exit(0)
    except Exception as e:
        print(f"错误: {e}", file=sys.stderr)
        sys.exit(1)


def _init_components(dry_run: bool = False):
    """初始化组件.

    Args:
        dry_run: 是否为dry_run模式

    Returns:
        (indicators, history_kb, drill_engine)
    """
    # 加载指标数据
    yaml_path = Path(__file__).parent.parent / "data" / "indicators_sample.yaml"
    indicators = load_indicators(str(yaml_path))

    # 初始化知识库
    db_path = Path(__file__).parent.parent / "data" / "history_kb.db"
    history_kb = HistoryKB(str(db_path))

    # 初始化LLM评估器
    llm_evaluator = LLMEvaluator(dry_run=dry_run)

    # 初始化演练引擎
    drill_engine = DrillEngine(
        indicators=indicators, history_kb=history_kb, llm_evaluator=llm_evaluator
    )

    return indicators, history_kb, drill_engine


def run_drill(args):
    """运行演练.

    Args:
        args: 命令行参数
    """
    _, _, drill_engine = _init_components(dry_run=args.dry_run)

    # 选择指标
    indicators = drill_engine.select_indicators(
        department=args.department, year=args.year, categories=args.categories
    )

    if not indicators:
        print(f"未找到匹配的指标: 科室={args.department}, 年份={args.year}")
        return

    print(f"\n{'='*60}")
    print(f"等级评审演练 - 科室: {args.department} | 年份: {args.year}")
    print(f"{'='*60}")
    print(f"共选择 {len(indicators)} 条指标\n")

    # 生成问题
    questions = drill_engine.generate_questions(indicators)

    # 创建演练会话
    session = DrillSession(
        id=str(uuid.uuid4())[:8],
        department=args.department,
        year=args.year,
        indicator_ids=[ind.id for ind in indicators],
    )

    # 收集用户回答
    answers = {}
    print("请回答以下问题（输入空行结束当前回答，按Ctrl+D结束所有问题）:\n")

    current_indicator = None
    current_answer_lines = []

    # 检查是否为 dry_run 模式或非TTY输入，自动提供模拟回答
    import sys
    is_batch_mode = args.dry_run or not sys.stdin.isatty()

    for i, q in enumerate(questions):
        if current_indicator != q.indicator_id:
            # 保存上一个回答
            if current_indicator and current_answer_lines:
                answers[current_indicator] = "\n".join(current_answer_lines)

            current_indicator = q.indicator_id
            current_answer_lines = []

            # 显示指标信息
            indicator = find_by_id(q.indicator_id, drill_engine.indicators)
            if indicator:
                key_marker = "【关键指标】" if indicator.is_key else ""
                print(f"\n[{i+1}/{len(questions)}] {key_marker}{indicator.name}")
                print(f"    类别: {indicator.category}")
                print(f"    权重: {indicator.weight}")

                # 显示历史提示
                if q.history_hint:
                    print(f"    参考: {q.history_hint}")

        # 显示问题
        print(f"\n  问题: {q.question_text}")

        # 收集回答
        if is_batch_mode:
            # dry_run 或非交互模式：自动生成模拟回答
            auto_answer = _generate_auto_answer(q, indicator if 'indicator' in locals() else None)
            print(f"  您的回答（输入空行结束）: {auto_answer}")
            if auto_answer:
                current_answer_lines.append(auto_answer)
        else:
            try:
                lines = []
                while True:
                    line = input("  您的回答（输入空行结束）: ").strip()
                    if not line:
                        break
                    lines.append(line)
                if lines:
                    current_answer_lines.extend(lines)
            except EOFError:
                break

    # 保存最后一个回答
    if current_indicator and current_answer_lines:
        answers[current_indicator] = "\n".join(current_answer_lines)

    if not answers:
        print("\n未提供任何回答，演练结束")
        return

    print(f"\n{'='*60}")
    print("演练评估结果")
    print(f"{'='*60}\n")

    # 运行评估
    results = drill_engine.run_drill(session, answers)

    # 打印结果
    _print_drill_result(results, drill_engine)

    # 生成摘要
    summary = drill_engine.get_drill_summary(session, results)

    print(f"\n{'='*60}")
    print("演练摘要")
    print(f"{'='*60}")
    print(f"总分: {summary.avg_score:.1f}/100")
    print(f"通过率: {summary.pass_rate*100:.1f}%")
    print(f"完成指标数: {summary.answered_count}/{summary.total_indicators}")

    if summary.weak_areas:
        print(f"\n薄弱环节:")
        for area in summary.weak_areas:
            print(f"  - {area}")

    if summary.suggestions:
        print(f"\n改进建议:")
        for s in summary.suggestions:
            print(f"  - {s}")

    # 输出报告
    if args.output:
        output_fmt = getattr(args, "output_format", "html")
        _write_report(args.output, session, results, summary, drill_engine.indicators, output_fmt)


def _print_drill_result(results, drill_engine):
    """打印演练结果.

    Args:
        results: 评估结果列表
        drill_engine: 演练引擎
    """
    for result in results:
        indicator = find_by_id(result.indicator_id, drill_engine.indicators)
        if not indicator:
            continue

        status = "✓ 通过" if result.is_pass else "✗ 未通过"
        status_color = "\033[92m" if result.is_pass else "\033[91m"
        reset_color = "\033[0m"

        print(f"{indicator.name} [{status_color}{status}{reset_color}]")
        print(f"  得分: {result.score:.1f}/100")
        print(f"  点评: {result.feedback}")
        print()


def _generate_auto_answer(question, indicator=None):
    """为dry_run模式生成自动回答.

    Args:
        question: DrillQuestion对象
        indicator: IndicatorNode对象（可选）

    Returns:
        模拟回答文本
    """
    if indicator:
        return f"针对{indicator.name}，我科室已建立完善的质控体系，严格按照评审标准执行，各项指标持续改进中。"
    return "该指标已按要求执行，有完整的记录和持续改进措施。"


def run_import_findings(args):
    """导入历史查出问题.

    Args:
        args: 命令行参数
    """
    _, history_kb, _ = _init_components()

    file_path = Path(args.file)
    if not file_path.exists():
        print(f"文件不存在: {args.file}")
        return

    findings = []

    if file_path.suffix.lower() == ".csv":
        findings = _import_csv(file_path)
    elif file_path.suffix.lower() == ".json":
        findings = _import_json(file_path)
    else:
        print("不支持的文件格式，请使用 CSV 或 JSON")
        return

    if args.dry_run:
        print(f"[DRY-RUN] 模拟导入 {len(findings)} 条记录")
        for f in findings[:5]:
            print(f"  - {f.department}/{f.indicator_id}: {f.question[:50]}...")
        if len(findings) > 5:
            print(f"  ... 还有 {len(findings) - 5} 条")
        return

    # 实际导入
    count = history_kb.bulk_import_findings(findings)
    print(f"成功导入 {count} 条历史查出问题")


def _import_csv(file_path: Path) -> list[AuditFinding]:
    """从CSV导入.

    Args:
        file_path: CSV文件路径

    Returns:
        AuditFinding列表
    """
    findings = []
    with open(file_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            severity_str = row.get("severity", "中")
            try:
                severity = Severity(severity_str)
            except ValueError:
                severity = Severity.MEDIUM

            finding = AuditFinding(
                id=row.get("id") or str(uuid.uuid4())[:8],
                year=int(row["year"]),
                department=row["department"],
                indicator_id=row["indicator_id"],
                question=row["question"],
                answer=row["answer"],
                severity=severity,
                remediation=row.get("remediation"),
                status=row.get("status", "待整改"),
            )
            findings.append(finding)
    return findings


def _import_json(file_path: Path) -> list[AuditFinding]:
    """从JSON导入.

    Args:
        file_path: JSON文件路径

    Returns:
        AuditFinding列表
    """
    with open(file_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    findings = []
    for row in data:
        severity_str = row.get("severity", "中")
        try:
            severity = Severity(severity_str)
        except ValueError:
            severity = Severity.MEDIUM

        finding = AuditFinding(
            id=row.get("id") or str(uuid.uuid4())[:8],
            year=int(row["year"]),
            department=row["department"],
            indicator_id=row["indicator_id"],
            question=row["question"],
            answer=row["answer"],
            severity=severity,
            remediation=row.get("remediation"),
            status=row.get("status", "待整改"),
        )
        findings.append(finding)
    return findings


def run_search(args):
    """搜索历史查出问题.

    Args:
        args: 命令行参数
    """
    _, history_kb, _ = _init_components()

    results = history_kb.keyword_search(args.query)

    # 按科室过滤
    if args.department:
        results = [f for f in results if f.department == args.department]

    # 按年份过滤
    if args.year:
        results = [f for f in results if f.year == args.year]

    # 限制数量
    results = results[: args.top_k]

    if not results:
        print("未找到匹配的历史查出问题")
        return

    print(f"\n找到 {len(results)} 条相关历史查出问题:\n")

    for i, f in enumerate(results, 1):
        severity_marker = {
            Severity.HIGH: "🔴 高",
            Severity.MEDIUM: "🟡 中",
            Severity.LOW: "🟢 低",
        }.get(f.severity, "")

        print(f"{i}. [{severity_marker}] {f.department} | {f.year}年")
        print(f"   指标: {f.indicator_id}")
        print(f"   问题: {f.question}")
        print(f"   回答: {f.answer[:100]}..." if len(f.answer) > 100 else f"   回答: {f.answer}")
        print(f"   整改: {f.status}")
        print()


def run_report(args):
    """生成演练报告.

    Args:
        args: 命令行参数
    """
    if not args.session_id:
        print("请提供 --session-id")
        return

    session = _load_session(args.session_id)
    if not session:
        print(f"未找到会话: {args.session_id}")
        return

    _, _, drill_engine = _init_components()

    # 重新运行评估获取结果
    results = drill_engine.run_drill(session, session.answers)
    summary = drill_engine.get_drill_summary(session, results)

    output_path = args.output or f"report_{args.session_id}.{args.output_format}"

    _write_report(output_path, session, results, summary, drill_engine.indicators, args.output_format)
    print(f"报告已生成: {output_path}")


def _load_session(session_id: str) -> Optional[DrillSession]:
    """加载演练会话.

    Args:
        session_id: 会话ID

    Returns:
        DrillSession或None
    """
    # 从会话存储文件加载
    sessions_dir = Path(__file__).parent.parent / "data" / "sessions"
    session_file = sessions_dir / f"{session_id}.json"

    if not session_file.exists():
        return None

    with open(session_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    session = DrillSession(
        id=data["id"],
        department=data["department"],
        year=data["year"],
        indicator_ids=data.get("indicator_ids", []),
        answers=data.get("answers", {}),
        scores=data.get("scores", {}),
    )
    session.created_at = datetime.fromisoformat(data.get("created_at", datetime.now().isoformat()))

    return session


def _save_session(session: DrillSession):
    """保存演练会话.

    Args:
        session: 演练会话
    """
    sessions_dir = Path(__file__).parent.parent / "data" / "sessions"
    sessions_dir.mkdir(parents=True, exist_ok=True)

    session_file = sessions_dir / f"{session.id}.json"

    with open(session_file, "w", encoding="utf-8") as f:
        json.dump(
            {
                "id": session.id,
                "department": session.department,
                "year": session.year,
                "indicator_ids": session.indicator_ids,
                "answers": session.answers,
                "scores": session.scores,
                "created_at": session.created_at.isoformat(),
            },
            f,
            ensure_ascii=False,
            indent=2,
        )


def _write_report(
    output_path: str,
    session: DrillSession,
    results: list,
    summary,
    indicators,
    format: str = "html",
):
    """写入报告.

    Args:
        output_path: 输出路径
        session: 演练会话
        results: 评估结果列表
        summary: 演练摘要
        indicators: 指标节点列表
        format: 报告格式
    """
    output_file = Path(output_path)

    if format == "html":
        _write_html_report(output_file, session, results, summary, indicators)
    elif format == "csv":
        _write_csv_report(output_file, session, results, indicators)


def _write_html_report(output_file: Path, session: DrillSession, results: list, summary, indicators):
    """写入HTML报告.

    Args:
        output_file: 输出文件
        session: 演练会话
        results: 评估结果列表
        summary: 演练摘要
        indicators: 指标节点列表
    """
    from .indicator_parser import find_by_id

    rows = []
    for result in results:
        indicator = find_by_id(result.indicator_id, indicators)
        rows.append(
            f"""
            <tr>
                <td>{result.indicator_id}</td>
                <td>{indicator.name if indicator else result.indicator_id}</td>
                <td>{result.score:.1f}</td>
                <td class="{'pass' if result.is_pass else 'fail'}">{'通过' if result.is_pass else '未通过'}</td>
                <td>{result.feedback}</td>
            </tr>
            """
        )

    html = f"""
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>等级评审演练报告</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 20px; }}
        h1 {{ color: #333; }}
        .summary {{ background: #f5f5f5; padding: 15px; border-radius: 5px; margin: 20px 0; }}
        table {{ width: 100%; border-collapse: collapse; margin: 20px 0; }}
        th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
        th {{ background: #4CAF50; color: white; }}
        .pass {{ color: green; }}
        .fail {{ color: red; }}
    </style>
</head>
<body>
    <h1>等级评审演练报告</h1>
    <div class="summary">
        <p><strong>科室:</strong> {session.department}</p>
        <p><strong>年份:</strong> {session.year}</p>
        <p><strong>总分:</strong> {summary.avg_score:.1f}/100</p>
        <p><strong>通过率:</strong> {summary.pass_rate*100:.1f}%</p>
        <p><strong>完成指标数:</strong> {summary.answered_count}/{summary.total_indicators}</p>
    </div>

    <h2>评估详情</h2>
    <table>
        <tr>
            <th>指标ID</th>
            <th>指标名称</th>
            <th>得分</th>
            <th>状态</th>
            <th>点评</th>
        </tr>
        {''.join(rows)}
    </table>

    <h2>改进建议</h2>
    <ul>
        {''.join(f'<li>{s}</li>' for s in summary.suggestions)}
    </ul>

    <p style="color: #666; margin-top: 30px;">
        报告生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
    </p>
</body>
</html>
    """

    with open(output_file, "w", encoding="utf-8") as f:
        f.write(html)


def _write_csv_report(output_file: Path, session: DrillSession, results: list, indicators):
    """写入CSV报告.

    Args:
        output_file: 输出文件
        session: 演练会话
        results: 评估结果列表
        indicators: 指标节点列表
    """
    with open(output_file, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["指标ID", "指标名称", "得分", "是否通过", "点评"])

        from .indicator_parser import find_by_id

        for result in results:
            indicator = find_by_id(result.indicator_id, indicators)
            writer.writerow([
                result.indicator_id,
                indicator.name if indicator else result.indicator_id,
                f"{result.score:.1f}",
                "通过" if result.is_pass else "未通过",
                result.feedback,
            ])


if __name__ == "__main__":
    main()