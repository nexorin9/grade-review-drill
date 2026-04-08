"""指标解析引擎 - 读取等级评审指标体系，构建指标树."""
import yaml
from pathlib import Path
from typing import Any, Optional

from .models import IndicatorNode


class YAMLLoader:
    """YAML 文件加载器."""

    @staticmethod
    def load(yaml_path: str) -> dict:
        """加载 YAML 文件并返回字典."""
        path = Path(yaml_path)
        if not path.exists():
            raise FileNotFoundError(f"YAML 文件不存在: {yaml_path}")
        with open(path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)


class IndicatorTreeBuilder:
    """指标树构建器."""

    @staticmethod
    def build(nodes_dict: dict) -> list[IndicatorNode]:
        """从字典构建指标节点树.

        Args:
            nodes_dict: 包含章节和指标的字典结构

        Returns:
            IndicatorNode 根节点列表
        """
        roots = []
        chapters = nodes_dict.get("chapters", [])

        for chapter_data in chapters:
            chapter_node = IndicatorNode(
                id=chapter_data["id"],
                name=chapter_data["name"],
                category=chapter_data["category"],
                weight=chapter_data.get("weight", 1.0),
                is_key=False,
                methods=chapter_data.get("methods", []),
                questions=chapter_data.get("questions", []),
            )

            # 构建节节点
            sections = chapter_data.get("sections", [])
            for section_data in sections:
                section_node = IndicatorNode(
                    id=section_data["id"],
                    name=section_data["name"],
                    category=section_data["category"],
                    weight=section_data.get("weight", 1.0),
                    is_key=False,
                    methods=section_data.get("methods", []),
                    questions=section_data.get("questions", []),
                )

                # 构建指标节点
                indicators = section_data.get("indicators", [])
                for indicator_data in indicators:
                    indicator_node = IndicatorNode(
                        id=indicator_data["id"],
                        name=indicator_data["name"],
                        category=indicator_data["category"],
                        weight=indicator_data.get("weight", 1.0),
                        is_key=indicator_data.get("is_key", False),
                        methods=indicator_data.get("methods", []),
                        questions=indicator_data.get("questions", []),
                    )
                    section_node.add_child(indicator_node)

                chapter_node.add_child(section_node)

            roots.append(chapter_node)

        return roots


def load_indicators(yaml_path: str) -> list[IndicatorNode]:
    """加载指标数据的主入口.

    Args:
        yaml_path: YAML 文件路径

    Returns:
        IndicatorNode 根节点列表
    """
    data = YAMLLoader.load(yaml_path)
    return IndicatorTreeBuilder.build(data)


def find_by_id(indicator_id: str, roots: list[IndicatorNode]) -> Optional[IndicatorNode]:
    """根据 ID 查找指标节点.

    Args:
        indicator_id: 指标 ID
        roots: 根节点列表

    Returns:
        找到的 IndicatorNode 或 None
    """
    for root in roots:
        result = _find_by_id_recursive(root, indicator_id)
        if result:
            return result
    return None


def _find_by_id_recursive(node: IndicatorNode, indicator_id: str) -> Optional[IndicatorNode]:
    """递归查找指标节点."""
    if node.id == indicator_id:
        return node
    for child in node.children:
        result = _find_by_id_recursive(child, indicator_id)
        if result:
            return result
    return None


def find_by_category(category: str, roots: list[IndicatorNode]) -> list[IndicatorNode]:
    """根据类别查找指标节点.

    Args:
        category: 类别名称
        roots: 根节点列表

    Returns:
        匹配的 IndicatorNode 列表
    """
    results = []
    for root in roots:
        _find_by_category_recursive(root, category, results)
    return results


def _find_by_category_recursive(node: IndicatorNode, category: str, results: list):
    """递归按类别查找指标节点（包含所有层级）."""
    if category in node.category:
        results.append(node)
    for child in node.children:
        _find_by_category_recursive(child, category, results)


def get_all_indicators(roots: list[IndicatorNode]) -> list[IndicatorNode]:
    """获取所有指标节点的扁平化列表.

    Args:
        roots: 根节点列表

    Returns:
        所有 IndicatorNode 列表
    """
    results = []
    for root in roots:
        _collect_all_indicators(root, results)
    return results


def _collect_all_indicators(node: IndicatorNode, results: list):
    """递归收集所有指标节点（只收集叶子指标节点）."""
    if node.is_leaf():
        results.append(node)
    for child in node.children:
        _collect_all_indicators(child, results)