# 等级评审准备演练系统

## 项目简介

等级评审准备演练系统（Grade-Review-Preparation-Drill-System）是一个用于医院等级评审准备的模拟演练工具。系统扮演评审专家，按指标项向科室发起模拟提问，提供点评反馈，帮助科室提前发现准备不足之处。

## 核心功能

- **指标解析**：读取等级评审指标体系，构建指标树
- **演练引擎**：按科室/年份/章节筛选指标，生成模拟问答
- **历史知识库**：存储历史查出问题，支持检索和参考
- **LLM 点评**：对作答内容生成点评反馈（支持 mock 模式）
- **多端界面**：CLI 命令行 + Streamlit Web 界面

## 技术栈

- Python 3.10+
- Streamlit（Web 界面）
- Pandas（数据处理）
- SQLite（知识库存储）
- Scikit-learn（辅助分析）
- PyYAML（指标配置）
- SQLAlchemy（数据库 ORM）

## 项目结构

```
grade-review-drill/
├── src/
│   ├── __init__.py
│   ├── models.py          # 数据模型
│   ├── indicator_parser.py # 指标解析引擎
│   ├── history_kb.py       # 历史知识库
│   ├── drill_engine.py     # 演练引擎
│   ├── llm_evaluator.py    # LLM 点评模块
│   ├── cli.py              # CLI 主入口
│   ├── main.py             # 主入口
│   └── streamlit_app.py   # Streamlit 应用
├── data/
│   ├── indicators_sample.yaml  # 示例指标数据
│   └── sample_findings.csv    # 示例历史问题
├── tests/
│   └── ...
├── requirements.txt
├── README.md
└── buymeacoffee.png
```

## 快速开始

### 安装依赖

```bash
pip install -r requirements.txt
```

### 使用 CLI

```bash
# 运行演练（dry-run 模式，不调用 LLM）
python -m src.cli drill --department 心内科 --year 2024 --dry-run

# 导入历史问题
python -m src.cli import-findings --file data/sample_findings.csv

# 查询历史问题
python -m src.cli search --query 手术室 --department 手术室

# 生成报告
python -m src.cli report --session-id <session_id> --output report.html
```

### 使用 Streamlit Web 界面

```bash
streamlit run src/streamlit_app.py
```

## 指标体系

系统参照中国三级医院评审标准框架设计，包含以下章节：

1. **医疗质量**：住院死亡率、院内感染发生率、手术并发症率
2. **护理质量**：护理文书合格率、护理不良事件上报率、护理满意度
3. **感染管理**：院感漏报率、手卫生依从率、ICU器械相关感染率
4. **医政管理**：危急值响应时限、输血安全核查率、药品不良反应上报率

## 使用场景

- 科室日常自测：科室人员使用系统进行自我评估
- 考前演练：等级评审前进行全科模拟演练
- 知识复习：查询历史查出问题，了解评审重点

## License

MIT License

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8qaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
