"""历史查出问题知识库 - 使用 SQLite 存储 AuditFinding，支持关键词匹配和 LLM 语义检索."""
import re
import sqlite3
from pathlib import Path
from typing import Optional

from .models import AuditFinding, Severity


class HistoryKB:
    """历史查出问题知识库."""

    def __init__(self, db_path: str = "data/history_kb.db"):
        """初始化知识库.

        Args:
            db_path: SQLite 数据库路径
        """
        self.db_path = db_path
        self._ensure_db_path()
        self._init_db()

    def _ensure_db_path(self):
        """确保数据库目录存在."""
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

    def _init_db(self):
        """初始化数据库表结构."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS audit_findings (
                    id TEXT PRIMARY KEY,
                    year INTEGER NOT NULL,
                    department TEXT NOT NULL,
                    indicator_id TEXT NOT NULL,
                    question TEXT NOT NULL,
                    answer TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    remediation TEXT,
                    status TEXT DEFAULT '待整改'
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_department ON audit_findings(department)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_year ON audit_findings(year)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_indicator_id ON audit_findings(indicator_id)
            """)
            conn.commit()

    def add_finding(self, finding: AuditFinding) -> None:
        """插入单条查出问题.

        Args:
            finding: AuditFinding 实例
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO audit_findings
                (id, year, department, indicator_id, question, answer, severity, remediation, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    finding.id,
                    finding.year,
                    finding.department,
                    finding.indicator_id,
                    finding.question,
                    finding.answer,
                    finding.severity.value,
                    finding.remediation,
                    finding.status,
                ),
            )
            conn.commit()

    def bulk_import_findings(self, findings: list[AuditFinding]) -> int:
        """批量导入查出问题.

        Args:
            findings: AuditFinding 列表

        Returns:
            成功导入的数量
        """
        count = 0
        with sqlite3.connect(self.db_path) as conn:
            for finding in findings:
                try:
                    conn.execute(
                        """
                        INSERT INTO audit_findings
                        (id, year, department, indicator_id, question, answer, severity, remediation, status)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            finding.id,
                            finding.year,
                            finding.department,
                            finding.indicator_id,
                            finding.question,
                            finding.answer,
                            finding.severity.value,
                            finding.remediation,
                            finding.status,
                        ),
                    )
                    count += 1
                except sqlite3.IntegrityError:
                    # 已存在则跳过
                    continue
            conn.commit()
        return count

    def get_by_department(self, department: str) -> list[AuditFinding]:
        """根据科室查询查出问题.

        Args:
            department: 科室名称

        Returns:
            AuditFinding 列表
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                "SELECT * FROM audit_findings WHERE department = ? ORDER BY year DESC",
                (department,),
            )
            rows = cursor.fetchall()
            return [self._row_to_finding(row) for row in rows]

    def get_by_year(self, year: int) -> list[AuditFinding]:
        """根据年份查询查出问题.

        Args:
            year: 年份

        Returns:
            AuditFinding 列表
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                "SELECT * FROM audit_findings WHERE year = ? ORDER BY department",
                (year,),
            )
            rows = cursor.fetchall()
            return [self._row_to_finding(row) for row in rows]

    def get_by_indicator(self, indicator_id: str) -> list[AuditFinding]:
        """根据指标ID查询查出问题.

        Args:
            indicator_id: 指标ID

        Returns:
            AuditFinding 列表
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                "SELECT * FROM audit_findings WHERE indicator_id = ? ORDER BY year DESC",
                (indicator_id,),
            )
            rows = cursor.fetchall()
            return [self._row_to_finding(row) for row in rows]

    def keyword_search(self, query: str) -> list[AuditFinding]:
        """使用正则表达式进行关键词匹配搜索.

        Args:
            query: 搜索关键词

        Returns:
            匹配的 AuditFinding 列表
        """
        pattern = re.compile(f".*{re.escape(query)}.*", re.IGNORECASE)
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("SELECT * FROM audit_findings")
            rows = cursor.fetchall()
            results = []
            for row in rows:
                # 搜索 question 和 answer 字段
                if pattern.search(row["question"]) or pattern.search(row["answer"]):
                    results.append(self._row_to_finding(row))
            return results

    def llm_semantic_search(
        self, query: str, top_k: int = 5, dry_run: bool = False
    ) -> list[AuditFinding]:
        """使用 LLM 语义检索（支持 mock 模式）.

        Args:
            query: 搜索查询
            top_k: 返回结果数量
            dry_run: 是否跳过真实 LLM 调用

        Returns:
            语义相关的 AuditFinding 列表
        """
        if dry_run:
            return self._mock_semantic_search(query, top_k)

        try:
            from .llm_evaluator import load_config, is_llm_available

            if not is_llm_available():
                return self._mock_semantic_search(query, top_k)

            config = load_config()
            all_findings = self.all_findings()

            if not all_findings:
                return []

            # 构建上下文文本
            context_texts = []
            for i, f in enumerate(all_findings):
                context_texts.append(
                    f"[{i}] 科室:{f.department} | 指标:{f.indicator_id} | "
                    f"问题:{f.question} | 回答:{f.answer}"
                )

            prompt = (
                f"用户查询: {query}\n\n"
                "现有历史查出问题:\n"
                + "\n".join(context_texts)
                + "\n\n"
                "请找出与用户查询最相关的Top-{top_k}条问题序号，用逗号分隔返回。"
                "如果没有相关信息，返回空字符串。"
            )

            import openai

            client = openai.OpenAI(
                api_key=config.get("api_key"),
                base_url=config.get("base_url"),
            )
            response = client.chat.completions.create(
                model=config.get("model", "gpt-3.5-turbo"),
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
                max_tokens=100,
            )

            content = response.choices[0].message.content.strip()
            if not content:
                return []

            indices = []
            for part in content.split(","):
                try:
                    idx = int(part.strip().strip("[]"))
                    if 0 <= idx < len(all_findings):
                        indices.append(idx)
                except ValueError:
                    continue

            return [all_findings[i] for i in indices[:top_k]]

        except Exception:
            # 出错时降级到 mock
            return self._mock_semantic_search(query, top_k)

    def _mock_semantic_search(self, query: str, top_k: int = 5) -> list[AuditFinding]:
        """Mock 语义搜索：基于关键词相关性评分.

        Args:
            query: 搜索查询
            top_k: 返回结果数量

        Returns:
            相关性最高的 AuditFinding 列表
        """
        all_findings = self.all_findings()
        if not all_findings:
            return []

        query_lower = query.lower()
        scored = []
        for f in all_findings:
            score = 0
            q_lower = f.question.lower()
            a_lower = f.answer.lower()
            # 计算词重叠分数
            query_words = query_lower.split()
            for word in query_words:
                if word in q_lower:
                    score += 2
                if word in a_lower:
                    score += 1
            # 科室/指标匹配额外加分
            if query_lower in f.department.lower():
                score += 3
            if query_lower in f.indicator_id:
                score += 3
            scored.append((score, f))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [f for _, f in scored[:top_k]]

    def all_findings(self) -> list[AuditFinding]:
        """获取所有查出问题.

        Returns:
            所有 AuditFinding 列表
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("SELECT * FROM audit_findings ORDER BY year DESC")
            rows = cursor.fetchall()
            return [self._row_to_finding(row) for row in rows]

    def _row_to_finding(self, row: sqlite3.Row) -> AuditFinding:
        """将数据库行转换为 AuditFinding 对象."""
        severity_str = row["severity"]
        try:
            severity = Severity(severity_str)
        except ValueError:
            severity = Severity.MEDIUM

        return AuditFinding(
            id=row["id"],
            year=row["year"],
            department=row["department"],
            indicator_id=row["indicator_id"],
            question=row["question"],
            answer=row["answer"],
            severity=severity,
            remediation=row["remediation"],
            status=row["status"],
        )


def is_llm_available() -> bool:
    """检测 LLM 是否可用（API key 是否配置）."""
    import os

    return bool(os.environ.get("OPENAI_API_KEY"))


def load_config() -> dict:
    """从环境变量加载 LLM 配置."""
    import os

    return {
        "api_key": os.environ.get("OPENAI_API_KEY", ""),
        "base_url": os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"),
        "model": os.environ.get("OPENAI_MODEL", "gpt-3.5-turbo"),
    }
