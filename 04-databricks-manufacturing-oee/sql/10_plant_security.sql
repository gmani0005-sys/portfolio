-- Plant-level row security: plant managers see only their own plant.
-- Group naming convention: plant-<plant name>-managers (e.g. plant-chennai-managers).

CREATE OR REPLACE VIEW manufacturing.oee.v_oee_hourly_secured
COMMENT 'OEE filtered to the plants the caller is entitled to see'
AS
SELECT *
FROM manufacturing.oee.gold_oee_hourly
WHERE is_account_group_member('manufacturing-leadership')
   OR (plant = 'Chennai' AND is_account_group_member('plant-chennai-managers'))
   OR (plant = 'Pune'    AND is_account_group_member('plant-pune-managers'));

GRANT SELECT ON VIEW manufacturing.oee.v_oee_hourly_secured TO `plant-chennai-managers`;
GRANT SELECT ON VIEW manufacturing.oee.v_oee_hourly_secured TO `plant-pune-managers`;
