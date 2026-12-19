# Bartizane · Power BI model

**English** · [简体中文](README.zh-CN.md) · [Project overview](../README.md)

[Model definition](model.bim) · [33 DAX measures](measures.dax) · [Relationship diagram](../reports/powerbi/model-en.png)

## Why 45 + 10 gives 53 distinct incidents

In the 9 October 2026 snapshot, 45 incidents involve credential theft (`CRED`) and 10 involve indirect prompt injection (`IPI`). Two appear in both groups. The bridge stores one row per incident–category pair, so the 55 matching rows represent **53 of 162 incidents (32.7%)**.

The model has three one-way relationships. Each arrow points in the direction of filter propagation.

```text
Dim_Month ──month──▶ Fact_Record ──incident_id──▶ Bridge_RecordCategory
Dim_Category ────────────────code────────────────▶ Bridge_RecordCategory
```

With both categories selected, `cat_k_incident` counts distinct IDs in the bridge and keeps only incidents. The category filter stops at the bridge. Counting IDs in `Fact_Record` alone would still give 162 incidents. The denominator, `scope_n_incident`, keeps the month filter and removes the category filter.

## Reading the other five tables

- `Dim_Scope` switches between incidents and all archive records. `_Measures` holds the 33 measures.
- `Fact_BType` contains synthetic test totals by attack type. The measure `b_share_for_a_code` uses `TREATAS` and [reviewed mappings](../mapping/category_bridge.csv) in `Map_Category`. It returns a blank when no comparable type exists.
- `Reconcile` collects results by metric, scope and key. All 115 values in the original model check matched the Python calculations.

## Checking the example

The query at the end of [measures.dax](measures.dax) selects both codes. With the snapshot loaded and all months included, expect 53 distinct incidents and 162 total incidents.

The public definition includes the Power Query steps. To refresh a compatible model, set `ProjectDir` to the absolute project path with a trailing backslash and supply the five CSV files referenced under `data/processed/`. The repository includes the mapping CSV. The PBIX, PBIP, data extracts and cache stay private. The [web report](../README.md#run-locally) runs independently.
