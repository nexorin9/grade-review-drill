# Hospital Grade Review Preparation Drill System

## Project Overview

The Grade Review Preparation Drill System (Grade-Review-Preparation-Drill-System) is a simulation and drill tool for hospital grade review preparation. The system acts as a review expert, conducting simulated Q&A sessions with departments based on indicator items, providing feedback to help departments identify gaps in their preparation in advance.

## Core Features

- **Indicator Parsing**: Reads the hospital grade review indicator system and builds an indicator tree
- **Drill Engine**: Filters indicators by department/year/chapter, generating simulated Q&A sessions
- **Historical Knowledge Base**: Stores historical findings, supports search and reference
- **LLM Evaluation**: Generates evaluation feedback on responses (mock mode supported)
- **Multi-Platform Interface**: CLI command line + Streamlit Web interface

## Tech Stack

- Python 3.10+
- Streamlit (Web interface)
- Pandas (Data processing)
- SQLite (Knowledge base storage)
- Scikit-learn (Auxiliary analysis)
- PyYAML (Indicator configuration)
- SQLAlchemy (Database ORM)

## Project Structure

```
grade-review-drill/
├── src/
│   ├── __init__.py
│   ├── models.py          # Data models
│   ├── indicator_parser.py # Indicator parsing engine
│   ├── history_kb.py       # Historical knowledge base
│   ├── drill_engine.py     # Drill engine
│   ├── llm_evaluator.py    # LLM evaluation module
│   ├── cli.py              # CLI main entry
│   ├── main.py             # Main entry
│   └── streamlit_app.py   # Streamlit application
├── data/
│   ├── indicators_sample.yaml  # Sample indicator data
│   └── sample_findings.csv    # Sample historical findings
├── tests/
│   └── ...
├── requirements.txt
├── README.md
└── buymeacoffee.png
```

## Quick Start

### Install Dependencies

```bash
pip install -r requirements.txt
```

### Use CLI

```bash
# Run drill (dry-run mode, no LLM calls)
python -m src.cli drill --department 心内科 --year 2024 --dry-run

# Import historical findings
python -m src.cli import-findings --file data/sample_findings.csv

# Search historical findings
python -m src.cli search --query 手术室 --department 手术室

# Generate report
python -m src.cli report --session-id <session_id> --output report.html
```

### Use Streamlit Web Interface

```bash
streamlit run src/streamlit_app.py
```

## Indicator System

The system is designed based on the Chinese tertiary hospital review standards framework, covering the following chapters:

1. **Medical Quality**: Inpatient mortality rate, nosocomial infection rate, surgical complication rate
2. **Nursing Quality**: Nursing document compliance rate, nursing adverse event reporting rate, nursing satisfaction
3. **Infection Management**: Nosocomial infection underreporting rate, hand hygiene compliance rate, ICU device-related infection rate
4. **Medical Administration**: Critical value response time limit, blood transfusion safety check rate, adverse drug reaction reporting rate

## Use Cases

- **Department Daily Self-Assessment**: Department staff use the system for self-evaluation
- **Pre-Exam Drill**: Full department simulation drill before grade review
- **Knowledge Review**: Query historical findings to understand review focus areas

## License

MIT License
