CREATE TABLE dim_month (
    month VARCHAR PRIMARY KEY CHECK (strftime(strptime(month, '%Y-%m'), '%Y-%m') = month),
    is_partial BOOLEAN NOT NULL, is_anomaly BOOLEAN NOT NULL
);
CREATE TABLE dim_category (
    code VARCHAR PRIMARY KEY, name VARCHAR NOT NULL,
    map_status VARCHAR NOT NULL CHECK (map_status IN ('comparable','pending','out_of_scope'))
);
CREATE TABLE fact_record (
    incident_id VARCHAR PRIMARY KEY, month VARCHAR NOT NULL REFERENCES dim_month(month),
    incident_kind VARCHAR NOT NULL CHECK (incident_kind IN ('incident','report','research','policy','vulnerability')),
    real_harm VARCHAR NOT NULL CHECK (real_harm IN ('true','false','na')),
    disputed BOOLEAN NOT NULL
);
CREATE TABLE bridge_record_category (
    incident_id VARCHAR REFERENCES fact_record(incident_id),
    code VARCHAR REFERENCES dim_category(code), PRIMARY KEY (incident_id, code)
);
CREATE TABLE fact_b_type (
    attack_type VARCHAR PRIMARY KEY, "rows" BIGINT NOT NULL CHECK ("rows" > 0),
    is_benign BOOLEAN NOT NULL CHECK (is_benign = (attack_type = 'benign')),
    attack_success_rate DOUBLE CHECK (attack_success_rate BETWEEN 0 AND 1)
);
CREATE TABLE map_category (
    side VARCHAR CHECK (side IN ('A','B')), source_label VARCHAR,
    target_code VARCHAR REFERENCES dim_category(code),
    status VARCHAR NOT NULL CHECK (status IN ('comparable','pending','out_of_scope')),
    version VARCHAR NOT NULL, PRIMARY KEY (side, source_label)
);
