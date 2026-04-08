"""指标解析器单元测试."""
import sys
from pathlib import Path

# 添加项目根目录到路径，以便使用 src. 包导入
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.indicator_parser import (
    load_indicators,
    find_by_id,
    find_by_category,
    get_all_indicators,
)
from src.models import IndicatorNode


# 测试数据路径
DATA_PATH = PROJECT_ROOT / "data" / "indicators_sample.yaml"


def test_load_indicators_returns_list():
    """测试 load_indicators 返回列表."""
    indicators = load_indicators(str(DATA_PATH))
    assert isinstance(indicators, list), "应返回列表"
    assert len(indicators) > 0, "应至少返回一个章节"


def test_load_indicators_returns_chapters():
    """测试 load_indicators 返回章节根节点."""
    indicators = load_indicators(str(DATA_PATH))
    # 应返回 4 个章节
    assert len(indicators) == 4, f"应返回4个章节，实际返回{len(indicators)}个"
    # 每个章节应该有 name 和 category 属性
    for chapter in indicators:
        assert hasattr(chapter, "name"), "章节应有 name 属性"
        assert hasattr(chapter, "category"), "章节应有 category 属性"
        assert hasattr(chapter, "children"), "章节应有 children 属性"


def test_find_by_id_found():
    """测试 find_by_id 找到存在的指标."""
    indicators = load_indicators(str(DATA_PATH))
    # 测试找第一章的叶子指标
    node = find_by_id("1.1.1", indicators)
    assert node is not None, "应找到指标 1.1.1"
    assert node.id == "1.1.1"
    assert node.name == "住院患者死亡率"
    assert node.is_key is True
    assert len(node.questions) > 0, "指标应有评审问题"


def test_find_by_id_not_found():
    """测试 find_by_id 对不存在指标的返回值."""
    indicators = load_indicators(str(DATA_PATH))
    node = find_by_id("99.99.99", indicators)
    assert node is None, "不存在的指标应返回 None"


def test_find_by_id_chapter_level():
    """测试 find_by_id 能找到章节层级节点."""
    indicators = load_indicators(str(DATA_PATH))
    node = find_by_id("ch1", indicators)
    assert node is not None, "应找到章节 ch1"
    assert node.id == "ch1"
    assert "医疗质量" in node.name


def test_find_by_id_section_level():
    """测试 find_by_id 能找到节层级节点."""
    indicators = load_indicators(str(DATA_PATH))
    node = find_by_id("ch1s1", indicators)
    assert node is not None, "应找到节 ch1s1"
    assert node.id == "ch1s1"


def test_get_all_indicators_count():
    """测试 get_all_indicators 返回正确的叶子指标数量."""
    indicators = load_indicators(str(DATA_PATH))
    all_leaf = get_all_indicators(indicators)
    # 4章节 × 2节 × 3指标 = 24 条叶子指标
    assert len(all_leaf) == 24, f"应有24条叶子指标，实际有{len(all_leaf)}条"
    # 验证都是叶子节点
    for node in all_leaf:
        assert node.is_leaf(), f"节点 {node.id} 应为叶子节点"


def test_get_all_indicators_returns_list():
    """测试 get_all_indicators 返回列表类型."""
    indicators = load_indicators(str(DATA_PATH))
    all_leaf = get_all_indicators(indicators)
    assert isinstance(all_leaf, list), "应返回列表"


def test_find_by_category_filter():
    """测试 find_by_category 按类别筛选."""
    indicators = load_indicators(str(DATA_PATH))
    # 查找医疗质量类别（应包含章节、节和指标）
    results = find_by_category("医疗质量", indicators)
    assert len(results) > 0, "应找到医疗质量相关的节点"
    # 验证至少包含章节和叶子指标
    categories = [r.category for r in results]
    assert any("医疗质量" in c for c in categories), "结果应包含医疗质量类别"


def test_find_by_category_returns_list():
    """测试 find_by_category 返回列表."""
    indicators = load_indicators(str(DATA_PATH))
    results = find_by_category("护理", indicators)
    assert isinstance(results, list), "应返回列表"


def test_find_by_category_no_match():
    """测试 find_by_category 无匹配时返回空列表."""
    indicators = load_indicators(str(DATA_PATH))
    results = find_by_category("不存在的类别", indicators)
    assert results == [], "不存在的类别应返回空列表"


def test_indicator_tree_structure():
    """测试指标树结构完整性."""
    indicators = load_indicators(str(DATA_PATH))
    assert len(indicators) == 4, "应有4个章节"

    # 检查第一章结构
    ch1 = find_by_id("ch1", indicators)
    assert ch1 is not None
    assert len(ch1.children) == 2, "第一章应有2个节"

    # 检查第一节
    s1 = find_by_id("ch1s1", indicators)
    assert s1 is not None
    assert len(s1.children) == 3, "第一节应有3个指标"

    # 检查指标节点属性
    ind = find_by_id("1.1.1", indicators)
    assert ind is not None
    assert ind.weight > 0, "指标权重应大于0"
    assert isinstance(ind.methods, list), "methods 应为列表"
    assert isinstance(ind.questions, list), "questions 应为列表"
    assert ind.parent_id == "ch1s1", "指标的父节点应正确设置"


def test_indicator_node_leaf_detection():
    """测试叶子节点检测."""
    indicators = load_indicators(str(DATA_PATH))
    all_leaf = get_all_indicators(indicators)

    for node in all_leaf:
        assert node.is_leaf() is True, f"节点 {node.id} 应该是叶子节点"

    # 章节和节不是叶子节点
    ch1 = find_by_id("ch1", indicators)
    assert ch1.is_leaf() is False, "章节不是叶子节点"

    ch1s1 = find_by_id("ch1s1", indicators)
    assert ch1s1.is_leaf() is False, "节不是叶子节点"


def test_indicator_questions_not_empty():
    """测试叶子指标都包含评审问题."""
    indicators = load_indicators(str(DATA_PATH))
    all_leaf = get_all_indicators(indicators)

    for node in all_leaf:
        assert len(node.questions) > 0, f"指标 {node.id} ({node.name}) 应包含评审问题"


def test_chapter_categories():
    """测试章节类别正确."""
    indicators = load_indicators(str(DATA_PATH))
    categories = [ch.category for ch in indicators]
    assert "医疗质量" in categories
    assert "护理质量" in categories
    assert "感染管理" in categories
    assert "医政管理" in categories


if __name__ == "__main__":
    # 支持直接运行
    import pytest
    pytest.main([__file__, "-v", "--tb=short"])