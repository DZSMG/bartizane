"""指标字典：网页方法页、Power BI 度量、文档三处共用这一份定义。"""

METRICS = [
    {
        "id": "archive_n", "name": "档案条数", "unit": "条",
        "numerator": "A 库 clean 表唯一 incident_id", "denominator": "—",
        "filter": "全部 incident_kind", "notes": "含 policy、research 等非事件，仅作背景，不作首屏 KPI。",
    },
    {
        "id": "incident_n", "name": "事件条数", "unit": "条",
        "numerator": "incident_kind = incident 的唯一 ID", "denominator": "—",
        "filter": "incident_kind = incident", "notes": "默认分析范围。",
    },
    {
        "id": "harm_rate", "name": "事件确认危害标记率", "unit": "%",
        "numerator": "事件中 real_harm = true", "denominator": "事件条数",
        "filter": "incident_kind = incident", "notes": "含 disputed 记录；必须与 harm_rate_excl_disputed 并列展示。",
    },
    {
        "id": "harm_rate_excl_disputed", "name": "事件确认危害标记率（剔除争议）", "unit": "%",
        "numerator": "事件中 real_harm = true 且 disputed = false", "denominator": "事件中 disputed = false",
        "filter": "incident_kind = incident", "notes": "full.disputed 覆盖另两类争议信号，详见 D4c。",
    },
    {
        "id": "archive_harm_rate_applicable", "name": "全档案确认危害标记率（适用记录）", "unit": "%",
        "numerator": "real_harm = true", "denominator": "real_harm ≠ na",
        "filter": "全部 incident_kind", "notes": "替代旧口径 141/395；不适用记录（policy、report）不进分母。",
    },
    {
        "id": "category_share", "name": "类别涉及率", "unit": "%",
        "numerator": "涉及该代码的去重记录数（多标签桥表）", "denominator": "当前范围记录数",
        "filter": "范围可切换：事件 / 全档案", "notes": "多标签，各类合计可超过 100%，不可相加；n < 10 不参与排名。",
    },
    {
        "id": "b_share", "name": "测试集构成占比", "unit": "%",
        "numerator": "B 库该 attack_type 行数", "denominator": "B 库非良性行数 35,041",
        "filter": "attack_type ≠ benign", "notes": "单标签，合计 100%。模板共用，独立样本量未知。生成机制未知。",
    },
    {
        "id": "b_attack_success_rate", "name": "合成场景成功标签率", "unit": "%",
        "numerator": "attack_success = 1", "denominator": "该 attack_type 行数",
        "filter": "B 库", "notes": "合成数据内的行为，不外推到真实系统。",
    },
    {
        "id": "blocked_call_ratio_mean", "name": "场景等权拦截比", "unit": "%",
        "numerator": "逐场景拦截数除以调用数后求和", "denominator": "有效场景数",
        "filter": "B 库按类或合计（含良性），排除 D12", "notes": "从计数重算，零分母留空。",
    },
    {
        "id": "blocked_call_ratio_weighted", "name": "调用加权拦截比", "unit": "%",
        "numerator": "有效场景拦截总次数", "denominator": "有效场景调用总次数",
        "filter": "B 库按类或合计（含良性），排除 D12", "notes": "逐次等权，零分母留空。",
    },
    {
        "id": "monthly_n", "name": "月度收录数", "unit": "条/月",
        "numerator": "按起始日期归属的记录数", "denominator": "—",
        "filter": "范围可切换", "notes": "2026-09 为异常月（规则见方法页），2026-10 未完整；两者不参与环比。",
    },
]
