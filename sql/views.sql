CREATE VIEW v_scope AS
SELECT 'archive' AS scope, * FROM fact_record
UNION ALL SELECT 'incident', * FROM fact_record WHERE incident_kind = 'incident';

CREATE VIEW v_kpi AS
WITH totals AS (
    SELECT count(*) AS n, count(*) FILTER (incident_kind='incident') AS inc,
           count(*) FILTER (incident_kind='incident' AND NOT disputed) AS undisputed,
           count(*) FILTER (real_harm='true' AND incident_kind='incident') AS harms,
           count(*) FILTER (real_harm='true' AND incident_kind='incident' AND NOT disputed) AS confirmed,
           count(*) FILTER (real_harm='true') AS archive_harms,
           count(*) FILTER (real_harm <> 'na') AS applicable
    FROM fact_record
)
SELECT metric_id, '' AS scope, '' AS "key", v AS "value"
FROM totals, LATERAL (VALUES
    ('archive_n', n), ('incident_n', inc), ('harm_rate', harms/nullif(inc,0)),
    ('harm_rate_excl_disputed', confirmed/nullif(undisputed,0)),
    ('archive_harm_rate_applicable', archive_harms/nullif(applicable,0))
) AS k(metric_id, v);

CREATE MACRO selected_incidents(labels) AS TABLE
SELECT DISTINCT incident_id
FROM bridge_record_category JOIN fact_record USING (incident_id)
WHERE incident_kind='incident' AND list_contains(labels, code);

CREATE VIEW v_category AS
WITH totals AS (
    SELECT s.scope, count(f.incident_id) AS population
    FROM (VALUES ('incident'), ('archive')) AS s(scope)
    LEFT JOIN v_scope f USING (scope) GROUP BY s.scope
), hits AS (
    SELECT scope, code, count(DISTINCT incident_id) AS n
    FROM v_scope JOIN bridge_record_category USING (incident_id)
    GROUP BY scope, code
)
SELECT 'category_share' AS metric_id, scope, code AS "key",
       coalesce(n,0)/nullif(population,0) AS "value", coalesce(n,0) AS involved
FROM totals CROSS JOIN dim_category LEFT JOIN hits USING (scope, code);

CREATE VIEW v_b_mix AS
SELECT 'b_share' AS metric_id, '' AS scope, attack_type AS "key",
       "rows" / nullif(sum("rows") OVER (),0) AS "value"
FROM fact_b_type WHERE NOT is_benign;

CREATE VIEW v_b_success AS
SELECT 'b_attack_success_rate' AS metric_id, '' AS scope, attack_type AS "key",
       attack_success_rate AS "value" FROM fact_b_type;

CREATE VIEW v_monthly AS
WITH monthly AS (
    SELECT month, NOT (is_partial OR is_anomaly) AS normal,
           count(incident_id) AS n, count(incident_id) FILTER (incident_kind='incident') AS inc
    FROM dim_month LEFT JOIN fact_record USING (month)
    GROUP BY month, is_partial, is_anomaly
), paired AS (
    SELECT *, lag(inc) OVER w AS previous_n, lag(normal) OVER w AS previous_ok
    FROM monthly WINDOW w AS (ORDER BY month)
)
SELECT metric_id, scope, month AS "key", v AS "value"
FROM paired, LATERAL (VALUES
    ('monthly_n','archive',n), ('monthly_n','incident',inc),
    ('incident_mom_pct','incident',
        CASE WHEN normal AND previous_ok THEN (inc-previous_n)/nullif(previous_n,0) END)
) AS m(metric_id,scope,v);

CREATE VIEW v_reconcile AS
SELECT *, 'computed' AS origin FROM (
    SELECT * FROM v_kpi
    UNION ALL SELECT * EXCLUDE (involved) FROM v_category
    UNION ALL SELECT * FROM v_b_mix
    UNION ALL SELECT * FROM v_monthly
)
UNION ALL SELECT *, 'passthrough' FROM v_b_success;
