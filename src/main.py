"""主入口 - 等级评审演练系统的统一入口点."""
import argparse
import logging
import sys
from pathlib import Path
from typing import Optional, Tuple

from .indicator_parser import load_indicators
from .history_kb import HistoryKB
from .drill_engine import DrillEngine
from .llm_evaluator import LLMEvaluator


def setup_logging(log_level: str = "INFO") -> None:
    """配置日志.

    Args:
        log_level: 日志级别 (DEBUG, INFO, WARNING, ERROR, CRITICAL)
    """
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)
    logging.basicConfig(
        level=numeric_level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def init_components(
    dry_run: bool = False,
) -> Tuple[list, HistoryKB, DrillEngine]:
    """初始化所有组件.

    Args:
        dry_run: 是否为dry_run模式（不调用LLM）

    Returns:
        (indicators, history_kb, drill_engine) 元组
    """
    logger = logging.getLogger(__name__)
    logger.info("开始初始化组件...")

    # 加载指标数据
    yaml_path = Path(__file__).parent.parent / "data" / "indicators_sample.yaml"
    logger.info(f"加载指标数据: {yaml_path}")

    try:
        indicators = load_indicators(str(yaml_path))
        logger.info(f"成功加载 {len(indicators)} 个章节根节点")
    except Exception as e:
        logger.error(f"加载指标数据失败: {e}")
        raise

    # 初始化知识库
    db_path = Path(__file__).parent.parent / "data" / "history_kb.db"
    logger.info(f"初始化知识库: {db_path}")

    try:
        history_kb = HistoryKB(str(db_path))
        logger.info("知识库初始化成功")
    except Exception as e:
        logger.error(f"初始化知识库失败: {e}")
        raise

    # 初始化LLM评估器
    logger.info(f"初始化LLM评估器 (dry_run={dry_run})")

    try:
        llm_evaluator = LLMEvaluator(dry_run=dry_run)
        logger.info("LLM评估器初始化成功")
    except Exception as e:
        logger.warning(f"LLM评估器初始化失败，使用降级模式: {e}")
        llm_evaluator = None

    # 初始化演练引擎
    logger.info("初始化演练引擎...")

    try:
        drill_engine = DrillEngine(
            indicators=indicators,
            history_kb=history_kb,
            llm_evaluator=llm_evaluator,
        )
        logger.info("演练引擎初始化成功")
    except Exception as e:
        logger.error(f"初始化演练引擎失败: {e}")
        raise

    return indicators, history_kb, drill_engine


def main():
    """主入口函数.

    自动选择 CLI 或 Streamlit 模式运行。
    """
    parser = argparse.ArgumentParser(
        description="等级评审准备演练系统",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--log-level",
        type=str,
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
        help="日志级别",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="使用mock模式，不调用LLM API",
    )
    parser.add_argument(
        "--mode",
        type=str,
        choices=["cli", "streamlit", "auto"],
        default="auto",
        help="运行模式: cli=命令行, streamlit=Web界面, auto=自动选择(默认)",
    )

    # 使用 parse_known_args 解析主入口参数，剩余参数传给 CLI
    args, unknown_args = parser.parse_known_args()

    # 配置日志
    setup_logging(args.log_level)
    logger = logging.getLogger(__name__)
    logger.info("等级评审演练系统启动")

    try:
        # 根据模式选择运行方式
        if args.mode == "cli":
            # CLI 模式
            logger.info("运行模式: CLI")
            # 将剩余参数传递给 CLI 模块
            if unknown_args:
                sys.argv[1:] = unknown_args
            from .cli import main as cli_main
            sys.exit(cli_main())

        elif args.mode == "streamlit":
            # Streamlit 模式
            logger.info("运行模式: Streamlit")
            _run_streamlit(args.dry_run, args.log_level)

        else:
            # 自动选择模式
            # 如果有子命令或 stdin 非终端，使用 CLI
            if unknown_args or sys.stdin.isatty():
                logger.info("自动选择: CLI 模式")
                if unknown_args:
                    sys.argv[1:] = unknown_args
                from .cli import main as cli_main
                sys.exit(cli_main())
            else:
                logger.info("自动选择: Streamlit 模式")
                _run_streamlit(args.dry_run, args.log_level)

    except KeyboardInterrupt:
        logger.info("用户中断操作")
        print("\n操作已取消")
        sys.exit(0)
    except ImportError as e:
        logger.error(f"模块导入失败: {e}")
        print(f"错误: 缺少必要的模块 - {e}", file=sys.stderr)
        print("请确保已安装所有依赖: pip install -r requirements.txt", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        logger.exception(f"系统错误: {e}")
        print(f"错误: {e}", file=sys.stderr)
        sys.exit(1)


def _run_streamlit(dry_run: bool, log_level: str) -> None:
    """运行 Streamlit 应用.

    Args:
        dry_run: 是否为dry_run模式
        log_level: 日志级别
    """
    logger = logging.getLogger(__name__)

    try:
        import streamlit as st
    except ImportError:
        logger.error("Streamlit 未安装，请运行: pip install streamlit")
        print("错误: Streamlit 未安装", file=sys.stderr)
        print("请运行: pip install streamlit", file=sys.stderr)
        sys.exit(1)

    # 检查 streamlit_app 是否存在
    streamlit_app_path = Path(__file__).parent / "streamlit_app.py"
    if not streamlit_app_path.exists():
        logger.error(f"Streamlit 应用文件不存在: {streamlit_app_path}")
        print(f"错误: Streamlit 应用文件不存在 - {streamlit_app_path}", file=sys.stderr)
        print("请先完成 Task 9: 实现 Streamlit 应用入口和仪表盘", file=sys.stderr)
        sys.exit(1)

    # 构建 streamlit 运行命令
    import subprocess

    cmd = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(streamlit_app_path),
        "--server.headless",
        "true",
        "--server.port",
        "8501",
    ]

    logger.info(f"启动 Streamlit: {' '.join(cmd)}")

    try:
        subprocess.run(cmd, check=True)
    except subprocess.CalledProcessError as e:
        logger.error(f"Streamlit 启动失败: {e}")
        sys.exit(1)
    except KeyboardInterrupt:
        logger.info("Streamlit 已关闭")
        sys.exit(0)


if __name__ == "__main__":
    main()