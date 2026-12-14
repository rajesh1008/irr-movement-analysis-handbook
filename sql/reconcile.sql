-- Parameterised reconciliation query. Parameter :walk_id (TEXT, or NULL for every walk).
-- A walk passes only if opening + sum(all steps) = closing exactly at raw grain, it has exactly one
-- residual row, and the recorded residual status agrees with the tolerance test.
WITH step_totals AS (
  SELECT s.walk_id,
         SUM(CASE WHEN d.is_residual = 0 THEN s.signed_delta_k ELSE 0 END) AS explained_k,
         SUM(CASE WHEN d.is_residual = 1 THEN s.signed_delta_k ELSE 0 END) AS recorded_residual_k,
         SUM(s.signed_delta_k)                                            AS total_delta_k,
         MAX(CASE WHEN d.is_residual = 1 THEN s.residual_status END)       AS recorded_residual_status,
         SUM(d.is_residual)                                               AS n_residual_rows
  FROM walk_step s JOIN driver d ON d.driver_id = s.driver_id
  GROUP BY s.walk_id
)
SELECT w.walk_id,
       ro.value_k AS opening_k,
       rc.value_k AS closing_k,
       t.explained_k,
       t.recorded_residual_k,
       rc.value_k - ro.value_k - t.explained_k AS computed_residual_k,
       w.residual_owner,
       CASE
         WHEN ro.value_k IS NULL OR rc.value_k IS NULL THEN 'FAIL_MISSING_RUN_RESULT'
         WHEN t.walk_id IS NULL THEN 'FAIL_NO_STEPS'
         WHEN t.n_residual_rows <> 1 THEN 'FAIL_RESIDUAL_ROW_COUNT'
         WHEN ro.value_k + t.total_delta_k <> rc.value_k THEN 'FAIL_BRIDGE_DOES_NOT_FOOT'
         WHEN ABS(rc.value_k - ro.value_k - t.explained_k) <= w.tolerance_k THEN
              CASE WHEN t.recorded_residual_status = 'within_tolerance' THEN 'PASS_CLOSED' ELSE 'FAIL_STATUS_MISMATCH' END
         ELSE CASE WHEN t.recorded_residual_status = 'open' THEN 'PASS_OPEN_RESIDUAL' ELSE 'FAIL_STATUS_MISMATCH' END
       END AS check_status
FROM walk w
LEFT JOIN run_result ro ON ro.run_id = w.opening_run AND ro.entity_id = w.entity_id
     AND ro.currency = w.currency AND ro.scenario_id = w.scenario_id AND ro.metric_id = w.metric_id
LEFT JOIN run_result rc ON rc.run_id = w.closing_run AND rc.entity_id = w.entity_id
     AND rc.currency = w.currency AND rc.scenario_id = w.scenario_id AND rc.metric_id = w.metric_id
LEFT JOIN step_totals t ON t.walk_id = w.walk_id
WHERE (:walk_id IS NULL OR w.walk_id = :walk_id)
ORDER BY w.walk_id;
