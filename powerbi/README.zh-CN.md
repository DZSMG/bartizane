# 角楼哨 · Power BI 模型

[English](README.md) · **简体中文** · [项目概览](../README.zh-CN.md)

[模型定义](model.bim) · [33 个 DAX 度量值](measures.dax) · [模型关系图](../reports/powerbi/model-zh.png)

## 为什么 45 条和 10 条合起来只有 53 条事件？

在 2026 年 10 月 9 日的快照中，45 条事件涉及凭据窃取（`CRED`），10 条涉及间接提示注入（`IPI`），其中 2 条同时涉及两类。桥表中每行记录一个事件与一个类别的关联。55 条关联对应 **53 条不同事件，占全部 162 条事件的 32.7%**。

模型有 3 条单向关系，箭头表示筛选传递方向。

```text
Dim_Month ──month──▶ Fact_Record ──incident_id──▶ Bridge_RecordCategory
Dim_Category ────────────────code────────────────▶ Bridge_RecordCategory
```

同时选中两类时，`cat_k_incident` 只保留事件记录，再对桥表中的 ID 去重。类别筛选只传到桥表，直接在 `Fact_Record` 中统计事件仍会得到 162 条。分母 `scope_n_incident` 保留月份筛选，移除类别筛选。

## 其余 5 张表的用途

- `Dim_Scope` 用于切换仅事件和全档案两种范围。`_Measures` 集中存放 33 个度量值。
- `Fact_BType` 按攻击类型汇总合成测试。`b_share_for_a_code` 通过 `TREATAS` 和 `Map_Category` 中的[审定映射](../mapping/category_bridge.csv)计算可比类型的占比。没有可比类型时返回空值。
- `Reconcile` 按指标、范围和键汇集结果。原始模型验收时，115 个数值均与 Python 计算结果一致。

## 复核示例

[measures.dax](measures.dax) 末尾的查询同时选中上述两个类别。加载该快照并保留全部月份后，预期得到 53 条不同事件，事件总数为 162 条。

公开的模型定义包含 Power Query 转换步骤。刷新兼容模型时，需将 `ProjectDir` 设为以反斜杠结尾的项目绝对路径，并提供查询引用的 5 个 `data/processed/` 下的 CSV 文件。仓库已包含映射表。PBIX、PBIP、数据导出文件和缓存仅保留在本地。[网页报告](../README.zh-CN.md#本地运行)可独立运行。
