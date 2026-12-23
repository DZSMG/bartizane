# Bartizane · AI 智能体安全观测台

[English](README.md) · **简体中文**　|　数据分析与报告设计 [@DZSMG](https://github.com/DZSMG)

Bartizane 是一份交互式数据报告，研究公开记录的 AI 智能体安全事件。

**如果安全团队只能先复核少数几类 AI 智能体事件，应该从哪类开始？现有的合成测试数据能否支撑这个选择？**

[查看中文报告](https://dzsmg.github.io/bartizane/zh/index.html) · [中文 PDF](site/downloads/Bartizane-zh.pdf) · [Power BI 模型](powerbi/README.zh-CN.md) · [本地运行](#本地运行)

![中文看板演示。按 2026 年 9 月和凭据窃取筛选，事件从 162 条缩小到 32 条、再到 9 条，展开案例核对出处后重置筛选。](reports/portfolio/demo-zh.gif)

**技术栈**　Python · pandas · Power BI · DAX · Quarto · Apache ECharts

## 页面

网站提供中英文各四页，默认进入英文版。右上角可切换语言和明暗主题。点击**完整 PDF** 可下载当前语言的六页报告，内容覆盖完整快照，不随看板筛选变化。

| 页面 | 内容 | 中文路径 |
|---|---|---|
| 看板 | 一屏查看全部收录事件。悬停看数字，点击联动筛选并查看摘要。 | `zh/dashboard.html` |
| 结论 | 建议、关键数字和落地方法。 | `zh/index.html` |
| 证据 | 危害标记率、不同样本下的稳健性、与合成测试集的可比范围。点击柱子可看详情。 | `zh/evidence.html` |
| 方法与局限 | 数据来源、指标定义、数据问题、类别映射、核对过的案例和局限。 | `zh/methodology.html` |

## Power BI

[总览截图](reports/powerbi/overview-zh.jpg) · [类别截图](reports/powerbi/categories-zh.jpg) · [模型关系图](reports/powerbi/model-zh.png)

凭据窃取涉及 45 条事件，间接提示注入涉及 10 条。其中 2 条同时属于这两类，因此同时选中两类时，共有 **53 条不同事件**。[建模说明](powerbi/README.zh-CN.md)展示了如何通过类别桥表去重。

可查看[9 张表、3 条关系及 Power Query 转换步骤](powerbi/model.bim)，或直接阅读[全部 33 个 DAX 度量值](powerbi/measures.dax)。完整 Power BI 工程和数据导出文件仅保留在本地。

## 研究范围

- **数据：** 三个公开数据集的固定快照（最新记录 2026-10-09）。A 为 Orca AI 事件档案（395 条，其中事件 162 条，逐条使用）；B 为 AgentShield 合成测试集（50,000 个场景，只公开按类型及合计的汇总）；C 为 AI Agent Cybersecurity Dataset 2026，只做一致性核查，不发布分析数据。
- **研究内容：** 各攻击类别在收录事件中出现的频次，这一排序在四组样本（全部、去掉争议、去掉 2026 年 9 月异常收录、两者都去掉）中是否稳定，以及按审定映射哪些类别能与合成测试集对照。
- **不研究：** 攻击的真实发生频率、任何防御的效果、安全投入回报。这些需要组织自己的暴露、测试和成本数据。
- **核查：** 完整复算执行 33 项原始数据核查，公开构建核对留存结果与快照。同一批数字也在中英双语 Power BI 模型中重建，并逐项对账 115 个数值。

## 本地运行

需要 Python 3.12+ 和 [Quarto](https://quarto.org) 1.6。在项目根目录用现有快照运行以下命令。

```bash
python -m pip install -r requirements.txt
python -m pipeline.validate_site
python -m pipeline.evidence_pages
python -m pipeline.dashboard_pages
quarto render site
python -m http.server 8790 --bind 127.0.0.1 -d site/_site
```

打开[中文报告](http://127.0.0.1:8790/zh/index.html)。按 Ctrl+C 停止预览。

- **完整复算**需另备原始数据。按 [配置文件](pipeline/config.py) 将数据放入 `dataset/`，在渲染前运行 `python -m pipeline.run_all`。仅预览时使用 `site/data/` 中的快照即可。

## v1.5 本地验证

[DuckDB 数据集市](sql/schema.sql)按显式字段类型从 CSV 重建六张表。[SQL 视图](sql/views.sql)根据清洗数据计算 106 项结果，另核对 9 项已有成功率的传递。网站仍采用审定的 Python 快照，Power BI 数据连接保持不变。

公开检查使用 Python 3.12、Node.js 26.13.1 和 Quarto 1.6.42。运行浏览器测试前先按上节渲染网站。

```bash
python -m pip install -r requirements-dev.txt
python -m ruff check ci/release.py pipeline/mart.py pipeline/compare_mart.py tests
python -m pytest -q tests
npm --prefix tests ci --ignore-scripts
npm --prefix tests exec -- playwright install chromium
python ci/release.py --revision local --run preview
npm --prefix tests test
```

测试在临时目录生成合成记录。浏览器覆盖中英文，拦截案例外链。[工作流](.github/workflows/deploy.yml)在公开构建通过后才允许部署，并按构建清单复测线上文件。私有验收需要原始输入、审定映射及刷新后的桌面模型导出，包含 33 项原始检查和 115 项三方对账。公开 CI 跳过私有验收。

## 许可

- **代码**（`pipeline/`、`site/assets/*.js`、构建配置）：MIT 许可，见 [LICENSE](LICENSE)。
- **报告文字与图表**：CC BY 4.0，转载请注明“Bartizane”并附链接。
- **A 库**：Continuum AI Corp，Orca AI Incident Archive，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。本站重命名了字段，把危害标记拆为是 / 否 / 不适用，摘要截短到 280 字符。
- **B、C 库**：许可未确认，B 只公开按类型及合计的汇总，C 仅公开来源、核查范围和一致性核查状态。
- **随附的第三方文件**：ECharts 6.1.0（[Apache-2.0](site/assets/echarts.LICENSE.txt)、[NOTICE](site/assets/echarts.NOTICE.txt)、[d3 许可](site/assets/echarts.LICENSE-d3.txt)）；Tone UI 1.2.0 样式表（[MIT 全文](site/assets/tone/LICENSE.txt)，[原仓库](https://github.com/realchendahuang/tonenote/blob/main/LICENSE)）；[Inter](site/assets/tone/fonts/Inter-OFL.txt) 与 [Instrument Sans](site/assets/tone/fonts/InstrumentSans-OFL.txt) 字体（SIL OFL）。

## 免责声明

本项目是基于公开数据的独立分析，按“现状”提供，仅供研究和学习使用，不构成安全、法律或投资建议。统计结果反映的是单一档案的收录选择，可能不完整或有偏差；单条事件未经独立核实；合成测试数据不代表任何真实系统。事件记录中提到的组织和产品均引自公开来源，出现在数据中不代表其存在来源所述之外的过错。作者与数据发布方及数据中提及的任何组织均无关联。
