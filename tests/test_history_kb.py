"""历史知识库单元测试."""
import sys
import tempfile
import os
from pathlib import Path

# 添加项目根目录到路径，以便使用 src. 包导入
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.history_kb import HistoryKB
from src.models import AuditFinding, Severity


def test_add_and_get_by_department():
    """测试 add_finding + get_by_department."""
    # 使用临时数据库
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    try:
        kb = HistoryKB(db_path)

        # 添加两条查出问题（不同科室）
        finding1 = AuditFinding(
            id="test-001",
            year=2024,
            department="心内科",
            indicator_id="1.1.1",
            question="住院患者死亡率是多少？",
            answer="0.5%",
            severity=Severity.HIGH,
            remediation="已整改",
            status="已整改",
        )
        finding2 = AuditFinding(
            id="test-002",
            year=2024,
            department="骨科",
            indicator_id="1.1.2",
            question="手术并发症发生率？",
            answer="1.2%",
            severity=Severity.MEDIUM,
            remediation="部分整改",
            status="整改中",
        )
        finding3 = AuditFinding(
            id="test-003",
            year=2023,
            department="心内科",
            indicator_id="1.1.1",
            question="上次评审住院死亡率是多少？",
            answer="0.6%",
            severity=Severity.LOW,
        )

        kb.add_finding(finding1)
        kb.add_finding(finding2)
        kb.add_finding(finding3)

        # 按科室查询
        xk_results = kb.get_by_department("心内科")
        assert len(xk_results) == 2, f"心内科应有2条记录，实际{len(xk_results)}条"
        assert all(r.department == "心内科" for r in xk_results)

        gk_results = kb.get_by_department("骨科")
        assert len(gk_results) == 1, f"骨科应有1条记录，实际{len(gk_results)}条"
        assert gk_results[0].department == "骨科"

        # 不存在的科室
        empty_results = kb.get_by_department("不存在的科室")
        assert len(empty_results) == 0, "不存在的科室应返回空列表"
    finally:
        os.unlink(db_path)


def test_bulk_import():
    """测试 bulk_import_findings 批量导入."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    try:
        kb = HistoryKB(db_path)

        findings = []
        for i in range(10):
            finding = AuditFinding(
                id=f"bulk-{i:03d}",
                year=2024,
                department=f"科室{i % 3}",
                indicator_id=f"1.1.{i % 3 + 1}",
                question=f"问题{i}？",
                answer=f"答案{i}",
                severity=Severity.MEDIUM,
            )
            findings.append(finding)

        count = kb.bulk_import_findings(findings)
        assert count == 10, f"应成功导入10条，实际{count}条"

        # 验证导入数量
        all_results = kb.all_findings()
        assert len(all_results) == 10, f"应有10条记录，实际{len(all_results)}条"

        # 测试去重：重复导入应只增加剩余不重复的
        count2 = kb.bulk_import_findings(findings[:5])  # 前5条已存在
        assert count2 == 0, f"重复导入应返回0，实际{count2}"

        all_results2 = kb.all_findings()
        assert len(all_results2) == 10, "去重后仍应为10条"
    finally:
        os.unlink(db_path)


def test_get_by_year():
    """测试 get_by_year 按年份查询."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    try:
        kb = HistoryKB(db_path)

        # 添加不同年份的记录
        for year, dept in [(2022, "ICU"), (2023, "ICU"), (2024, "ICU"), (2024, "手术室")]:
            finding = AuditFinding(
                id=f"year-{year}-{dept}",
                year=year,
                department=dept,
                indicator_id="1.1.1",
                question=f"{year}年问题",
                answer=f"{year}年回答",
                severity=Severity.MEDIUM,
            )
            kb.add_finding(finding)

        # 查询2024年
        results_2024 = kb.get_by_year(2024)
        assert len(results_2024) == 2, f"2024年应有2条，实际{len(results_2024)}条"
        assert all(r.year == 2024 for r in results_2024)

        # 查询2022年
        results_2022 = kb.get_by_year(2022)
        assert len(results_2022) == 1, f"2022年应有1条，实际{len(results_2022)}条"
        assert results_2022[0].year == 2022

        # 查询不存在的年份
        results_empty = kb.get_by_year(2021)
        assert len(results_empty) == 0, "2021年应无记录"
    finally:
        os.unlink(db_path)


def test_keyword_search():
    """测试 keyword_search 关键词搜索."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    try:
        kb = HistoryKB(db_path)

        # 添加测试数据
        findings = [
            AuditFinding(
                id="kw-001",
                year=2024,
                department="手术室",
                indicator_id="1.1.1",
                question="手术部位感染率超标",
                answer="已加强无菌操作培训",
                severity=Severity.HIGH,
            ),
            AuditFinding(
                id="kw-002",
                year=2024,
                department="ICU",
                indicator_id="1.2.1",
                question="呼吸机相关感染病例",
                answer="已调整抗生素使用",
                severity=Severity.HIGH,
            ),
            AuditFinding(
                id="kw-003",
                year=2024,
                department="心内科",
                indicator_id="1.1.2",
                question="药品不良反应上报",
                answer="已完善上报流程",
                severity=Severity.LOW,
            ),
        ]
        for f in findings:
            kb.add_finding(f)

        # 搜索"感染"
        results = kb.keyword_search("感染")
        assert len(results) == 2, f"搜索'感染'应返回2条，实际{len(results)}条"

        # 搜索"手术"
        results2 = kb.keyword_search("手术")
        assert len(results2) == 1, f"搜索'手术'应返回1条，实际{len(results2)}条"
        assert "手术" in results2[0].question

        # 搜索"药品"
        results3 = kb.keyword_search("药品")
        assert len(results3) == 1, f"搜索'药品'应返回1条，实际{len(results3)}条"

        # 搜索不存在的关键词
        results_empty = kb.keyword_search("不存在")
        assert len(results_empty) == 0, "不存在的关键词应返回空列表"

        # 测试大小写不敏感：用带拉丁字母的英文词搜索英文问题
        # 先添加一条带英文关键词的记录
        en_finding = AuditFinding(
            id="kw-en-001",
            year=2024,
            department="检验科",
            indicator_id="2.1.1",
            question="Hand hygiene compliance rate",
            answer="85% compliance achieved",
            severity=Severity.MEDIUM,
        )
        kb.add_finding(en_finding)

        # 大小写不敏感搜索 "hand"
        results_lower = kb.keyword_search("hand")
        assert len(results_lower) == 1, f"搜索'hand'应返回1条，实际{len(results_lower)}条"

        # 大写搜索 "HYGIENE" 应同样匹配（大小写不敏感）
        results_upper = kb.keyword_search("HYGIENE")
        assert len(results_upper) == 1, f"搜索'HYGIENE'应返回1条（大小写不敏感），实际{len(results_upper)}条"
    finally:
        os.unlink(db_path)


def test_get_by_indicator():
    """测试 get_by_indicator 按指标ID查询."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    try:
        kb = HistoryKB(db_path)

        # 添加测试数据
        findings = [
            AuditFinding(
                id="ind-001",
                year=2024,
                department="心内科",
                indicator_id="1.1.1",
                question="住院死亡率？",
                answer="0.5%",
                severity=Severity.HIGH,
            ),
            AuditFinding(
                id="ind-002",
                year=2023,
                department="ICU",
                indicator_id="1.1.1",
                question="住院死亡率2？",
                answer="0.6%",
                severity=Severity.MEDIUM,
            ),
            AuditFinding(
                id="ind-003",
                year=2024,
                department="骨科",
                indicator_id="1.1.2",
                question="手术并发症？",
                answer="1.2%",
                severity=Severity.LOW,
            ),
        ]
        for f in findings:
            kb.add_finding(f)

        # 查询指标 1.1.1
        results = kb.get_by_indicator("1.1.1")
        assert len(results) == 2, f"指标1.1.1应有2条，实际{len(results)}条"
        assert all(r.indicator_id == "1.1.1" for r in results)

        # 查询指标 1.1.2
        results2 = kb.get_by_indicator("1.1.2")
        assert len(results2) == 1, f"指标1.1.2应有1条，实际{len(results2)}条"
        assert results2[0].indicator_id == "1.1.2"

        # 查询不存在的指标
        results_empty = kb.get_by_indicator("9.9.9")
        assert len(results_empty) == 0, "不存在的指标应返回空列表"
    finally:
        os.unlink(db_path)


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v", "--tb=short"])