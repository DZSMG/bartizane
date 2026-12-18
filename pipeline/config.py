"""路径、常量与口径参数。定义见 metrics.py，规则变动同步核对实现与验收基线。"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "dataset"  # 原始数据，不进仓库（见 .gitignore）

A_DIR = DATASET / "AI Agent Security & Real-World Incidents (2024-26)"
A_CLEAN = A_DIR / "ai_agent_incidents_clean.csv"
A_FULL = A_DIR / "ai_agent_incidents_full.csv"
A_MONTHLY = A_DIR / "monthly_incident_trends.csv"
A_TAXONOMY = A_DIR / "taxonomy_attack_types.csv"
B_FILE = DATASET / "AgentShield_AI Agent Security Dataset" / "AgentShield_50000_Rows_Feature_Enhanced.csv"
C_MCP = DATASET / "AI Agent Cybersecurity Dataset 2026" / "data" / "agent_security" / "mcp_security_incidents.csv"

PROCESSED = ROOT / "data" / "processed"      # 本地中间表，Power BI 也从这里读，不进仓库
REPORTS = ROOT / "reports"                   # checks 输出，进仓库
MAPPING = ROOT / "mapping" / "category_bridge.csv"
SITE = ROOT / "site"
SITE_DATA = SITE / "data"                    # 公开聚合 JSON，进仓库
SITE_VARS = SITE / "_variables.yml"          # 供 Quarto {{< var >}} 静态插值

# ---- 口径参数 ----
SNAPSHOT_DATE = "2026-10-09"       # A 库最后一条记录日期
PARTIAL_MONTHS = {"2026-10"}       # 未完整月份：不参与环比
ANOMALY_RATIO = 2.0                # 月计数 > 前后各最多 3 个可用月中位数 × 该倍数 → 标记异常
ANOMALY_WINDOW = 3
GAP_PAGE_MIN_COMPARABLE = 6        # 满足样本量的可比类别达到此值时仅触发复审
SMALL_N = 10                       # 涉及数小于该值的类别不参与排名
SITE_DATA_MAX_BYTES = 500_000      # 公开 JSON 总量上限

# 本版公开范围：A 按署名要求展示选定字段，B 仅汇总，C 不发布分析数据。
A_ATTRIBUTION = (
    "Continuum AI Corp — Orca AI Incident Archive；Kaggle 版本 "
    "“AI Agent Security & Real-World Incidents (2024–2026)”；CC BY 4.0"
)
A_REPO = "https://github.com/Continuum-AI-Corp/Orca-AI-Incident-Archive"
B_URL = "https://www.kaggle.com/datasets/dataset066/agentshield-ai-agent-security-dataset"
C_URL = "https://www.kaggle.com/datasets/chuneeb/ai-agent-cybersecurity-dataset-2026"
A_URL = "https://www.kaggle.com/datasets/muhammadahmerkhan/ai-agent-security-and-real-world-incidents-2024-26"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
