# Bartizane · AI Agent Security Observatory

**English** · [简体中文](README.zh-CN.md)　|　Analysis and report design by [@DZSMG](https://github.com/DZSMG)

Bartizane is an interactive report on publicly documented AI agent security incidents.

**Which types of incidents should a security team review first if time is limited? Does synthetic test data support that choice?**

[View the English report](https://dzsmg.github.io/bartizane/en/index.html) · [English PDF](site/downloads/Bartizane-en.pdf) · [Power BI model](powerbi/README.md) · [Run locally](#run-locally)

![English dashboard demo. Filtering by September 2026 and credential theft narrows 162 incidents to 32, then 9. A reviewer opens a case, checks its source and resets the filters.](reports/portfolio/demo-en.gif)

**Tools**　Python · pandas · Power BI · DAX · Quarto · Apache ECharts

## Pages

The site opens in English and offers four pages in each language. Use the top right controls to change languages or themes. **Full PDF** downloads the six-page report in the current language. It covers the full snapshot regardless of dashboard filters.

| Page | What you can explore | English path |
|---|---|---|
| Dashboard | Hover for counts. Select a chart item to filter the dashboard and see a summary. | `en/dashboard.html` |
| Overview | The recommendation, key figures and next steps. | `en/index.html` |
| Evidence | Harm flags, ranking stability and comparable synthetic tests. Select a bar for details. | `en/evidence.html` |
| Methods and limitations | Sources, metrics, data issues, category mapping, reviewed cases and limitations. | `en/methodology.html` |

## Power BI

[Overview](reports/powerbi/overview-en.jpg) · [Categories](reports/powerbi/categories-en.jpg) · [Model relationships](reports/powerbi/model-en.png)

Credential theft and indirect prompt injection account for 45 and 10 incidents respectively. Two incidents carry both labels, so selecting both categories returns **53 distinct incidents**. The [model guide](powerbi/README.md) shows how the category bridge handles this overlap.

Explore the [9 tables, 3 relationships and Power Query transformations](powerbi/model.bim) or inspect all [33 DAX measures](powerbi/measures.dax). The screenshots show the English report in a Chinese desktop interface. The full Power BI project and data exports stay private.

## Research scope

- **Data.** The 9 October 2026 snapshot covers three datasets. A, the Orca AI Incident Archive, contains 395 records including 162 incidents. B, AgentShield, contains 50,000 synthetic scenarios. C, the AI Agent Cybersecurity Dataset 2026, serves only as a consistency check.
- **Analysis.** We count incidents by category and compare rankings across four samples, excluding disputed records, the September 2026 spike, both or neither. A reviewed mapping identifies comparable synthetic tests.
- **Limits.** Estimating real-world attack rates, defense effectiveness or return on spending requires internal exposure, test and cost data.
- **Checks.** A full rebuild runs 33 raw-data checks. The public build verifies the saved results and snapshot. All 115 values matched the bilingual Power BI model.

## Run locally

With Python 3.12+ and [Quarto](https://quarto.org) 1.6, run these commands from the project root using the saved snapshot.

```bash
python -m pip install -r requirements.txt
python -m pipeline.validate_site
python -m pipeline.evidence_pages
python -m pipeline.dashboard_pages
quarto render site
python -m http.server 8790 --bind 127.0.0.1 -d site/_site
```

Open the [English report](http://127.0.0.1:8790/en/index.html). Press Ctrl+C to stop the server.

- **Full recalculation** requires separate raw inputs. Place them under `dataset/` as specified in [config.py](pipeline/config.py) and run `python -m pipeline.run_all` before rendering. The preview needs only the snapshot in `site/data/`.

## v1.5 local verification

The [DuckDB mart](sql/schema.sql) rebuilds six tables from typed CSV inputs. [SQL views](sql/views.sql) calculate 106 results from cleaned data and carry through nine pre-aggregated success rates. The website still uses the reviewed Python snapshot. Power BI retains its existing data connections.

To run the public checks, use Python 3.12, Node.js 26.13.1 and Quarto 1.6.42. Render the site as above before the browser tests.

```bash
python -m pip install -r requirements-dev.txt
python -m ruff check ci/release.py pipeline/mart.py pipeline/compare_mart.py tests
python -m pytest -q tests
npm --prefix tests ci --ignore-scripts
npm --prefix tests exec -- playwright install chromium
python ci/release.py --revision local --run preview
npm --prefix tests test
```

Tests generate synthetic records in temporary directories. The browser suite checks both languages and intercepts outbound case links. The [workflow](.github/workflows/deploy.yml) gates deployment on the public build and compares deployed files with its manifest. Private verification requires the original inputs, approved mapping and a fresh Desktop export. It covers 33 raw checks and 115 three-way comparisons. Public CI skips that private work.

## License

- **Code** uses the [MIT License](LICENSE).
- **Report text and charts** use CC BY 4.0. Credit Bartizane and link to the report.
- **Dataset A** comes from Continuum AI Corp’s Orca AI Incident Archive under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We renamed fields, separated harm flags into yes, no and not applicable, and shortened summaries to 280 characters.
- **Datasets B and C** have unconfirmed licenses. We share only totals and per-type aggregates for B. For C, we share the source, scope and consistency check status.
- **Third-party assets** include ECharts 6.1.0 ([Apache-2.0](site/assets/echarts.LICENSE.txt), [NOTICE](site/assets/echarts.NOTICE.txt), [d3 license](site/assets/echarts.LICENSE-d3.txt)), Tone UI 1.2.0 CSS ([MIT](site/assets/tone/LICENSE.txt), [upstream](https://github.com/realchendahuang/tonenote/blob/main/LICENSE)) and the SIL OFL fonts [Inter](site/assets/tone/fonts/Inter-OFL.txt) and [Instrument Sans](site/assets/tone/fonts/InstrumentSans-OFL.txt).

## Disclaimer

This independent analysis is provided as is for research and education. It offers no security, legal or investment advice. One archive’s selection may be incomplete or biased. Individual records have not been independently verified. Synthetic tests represent no real system. Names come from public sources and imply no wrongdoing beyond what those sources report. The author has no affiliation with the data publishers or named organizations.
