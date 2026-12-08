-- Unity Catalog setup for the fulfilment control tower (run once as catalog admin).

CREATE CATALOG IF NOT EXISTS supplychain COMMENT 'Supply chain and fulfilment data products';
CREATE SCHEMA IF NOT EXISTS supplychain.control_tower     COMMENT 'Pipeline-managed tables (prod)';
CREATE SCHEMA IF NOT EXISTS supplychain.control_tower_dev COMMENT 'Bundle dev target';
CREATE SCHEMA IF NOT EXISTS supplychain.governance        COMMENT 'Security functions and mapping tables';

-- Region managers see only their region; leadership sees all.
CREATE OR REPLACE FUNCTION supplychain.governance.region_filter(region STRING)
RETURNS BOOLEAN
COMMENT 'Row filter: regional managers see their own region only'
RETURN is_account_group_member('supply-chain-leadership')
    OR (region = 'North' AND is_account_group_member('region-north-managers'))
    OR (region = 'South' AND is_account_group_member('region-south-managers'))
    OR (region = 'West'  AND is_account_group_member('region-west-managers'))
    OR (region = 'East'  AND is_account_group_member('region-east-managers'));

-- Secured views for direct SQL / Genie access (Power BI enforces the same rule with model RLS)
CREATE OR REPLACE VIEW supplychain.control_tower.v_order_risk_secured AS
SELECT * FROM supplychain.control_tower.gold_order_risk WHERE supplychain.governance.region_filter(region);

CREATE OR REPLACE VIEW supplychain.control_tower.v_fulfilment_secured AS
SELECT * FROM supplychain.control_tower.gold_fulfilment_fact WHERE supplychain.governance.region_filter(region);

-- Least privilege: analysts read gold only; Fabric mirroring uses a dedicated service principal
GRANT USE CATALOG ON CATALOG supplychain TO `supply-chain-analysts`;
GRANT USE SCHEMA ON SCHEMA supplychain.control_tower TO `supply-chain-analysts`;
GRANT SELECT ON VIEW supplychain.control_tower.v_order_risk_secured TO `supply-chain-analysts`;
GRANT SELECT ON VIEW supplychain.control_tower.v_fulfilment_secured TO `supply-chain-analysts`;

GRANT USE CATALOG ON CATALOG supplychain TO `sp-fabric-mirroring`;
GRANT USE SCHEMA ON SCHEMA supplychain.control_tower TO `sp-fabric-mirroring`;
GRANT SELECT ON TABLE supplychain.control_tower.gold_fulfilment_fact   TO `sp-fabric-mirroring`;
GRANT SELECT ON TABLE supplychain.control_tower.gold_fulfilment_hourly TO `sp-fabric-mirroring`;
GRANT SELECT ON TABLE supplychain.control_tower.gold_order_risk        TO `sp-fabric-mirroring`;
GRANT SELECT ON TABLE supplychain.control_tower.gold_dim_date          TO `sp-fabric-mirroring`;
GRANT SELECT ON TABLE supplychain.control_tower.gold_dim_warehouse     TO `sp-fabric-mirroring`;
GRANT EXTERNAL USE SCHEMA ON SCHEMA supplychain.control_tower TO `sp-fabric-mirroring`;
