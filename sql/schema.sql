-- The Interest Rate Risk Movement Analysis Handbook (Rajesh Ranjan Mahapatra)
-- Minimum working records for an auditable movement walk, normalised at their natural grains.
-- Conventions:
--   * Raw money columns (suffix _k) are INTEGER thousands of the row's currency: exact, unrounded
--     grain for footing checks. Display rounding is stored separately and never used for arithmetic.
--   * Dates are ISO-8601 TEXT. business_date / as_of_date = valid time; known_at = observation time.
--     effective_to NULL means "still effective".
--   * Sign: metric value = shock minus base; positive means the measure rises under the scenario.
PRAGMA foreign_keys = ON;

CREATE TABLE basis (                       -- grain: one measurement basis version
  basis_id                 TEXT PRIMARY KEY,
  description              TEXT NOT NULL,
  horizon_months           INTEGER CHECK (horizon_months IS NULL OR horizon_months > 0), -- NULL: full-life (value) basis
  balance_sheet_assumption TEXT NOT NULL CHECK (balance_sheet_assumption IN ('constant','runoff','dynamic')),
  effective_from           TEXT NOT NULL,
  effective_to             TEXT,           -- NULL: currently effective
  CHECK (effective_to IS NULL OR effective_to > effective_from)
);

CREATE TABLE entity (                      -- grain: one legal or reporting entity
  entity_id        TEXT PRIMARY KEY,
  entity_name      TEXT NOT NULL,
  setting          TEXT NOT NULL CHECK (setting IN ('domestic_retail_bank','cross_border_group','mutual_building_society')),
  parent_entity_id TEXT REFERENCES entity(entity_id)   -- NULL: top of group
);

CREATE TABLE scenario (                    -- grain: one scenario definition version
  scenario_id    TEXT PRIMARY KEY,
  description    TEXT NOT NULL,
  shock_type     TEXT NOT NULL CHECK (shock_type IN ('parallel','steepener','flattener','short_up','short_down','custom')),
  shock_bp       INTEGER,                 -- NULL: non-parallel shape defined elsewhere
  effective_from TEXT NOT NULL,
  effective_to   TEXT
);

CREATE TABLE metric (                      -- grain: one metric definition
  metric_id       TEXT PRIMARY KEY,        -- neutral ids: EARN_SENS_12M, EV_SENS
  description     TEXT NOT NULL,
  unit            TEXT NOT NULL,
  horizon         TEXT NOT NULL,
  owner_role      TEXT NOT NULL,
  sign_convention TEXT NOT NULL
);

CREATE TABLE driver (                      -- grain: one attribution driver
  driver_id   TEXT PRIMARY KEY,
  description TEXT NOT NULL,
  owner_role  TEXT NOT NULL,
  is_residual INTEGER NOT NULL DEFAULT 0 CHECK (is_residual IN (0,1))
);

CREATE TABLE run (                         -- grain: one engine execution (the run inventory)
  run_id         TEXT PRIMARY KEY,
  run_kind       TEXT NOT NULL CHECK (run_kind IN ('official','counterfactual')),
  as_of_date     TEXT NOT NULL,            -- business date described
  known_at       TEXT NOT NULL,            -- when the result became available
  basis_id       TEXT NOT NULL REFERENCES basis(basis_id),
  engine_version TEXT NOT NULL,
  assumption_set TEXT NOT NULL,
  status         TEXT NOT NULL CHECK (status IN ('preliminary','final','superseded')),
  supersedes     TEXT REFERENCES run(run_id), -- NULL: original issue
  source_lineage TEXT NOT NULL
);

CREATE TABLE run_result (                  -- grain: run x entity x currency x scenario x metric
  run_id      TEXT NOT NULL REFERENCES run(run_id),
  entity_id   TEXT NOT NULL REFERENCES entity(entity_id),
  currency    TEXT NOT NULL CHECK (length(currency) = 3),
  scenario_id TEXT NOT NULL REFERENCES scenario(scenario_id),
  metric_id   TEXT NOT NULL REFERENCES metric(metric_id),
  value_k     INTEGER NOT NULL,
  PRIMARY KEY (run_id, entity_id, currency, scenario_id, metric_id)
);

CREATE TABLE walk (                        -- grain: one opening->closing bridge for one result cell
  walk_id        TEXT PRIMARY KEY,
  opening_run    TEXT NOT NULL REFERENCES run(run_id),
  closing_run    TEXT NOT NULL REFERENCES run(run_id),
  basis_id       TEXT NOT NULL REFERENCES basis(basis_id),
  entity_id      TEXT NOT NULL REFERENCES entity(entity_id),
  currency       TEXT NOT NULL CHECK (length(currency) = 3),
  scenario_id    TEXT NOT NULL REFERENCES scenario(scenario_id),
  metric_id      TEXT NOT NULL REFERENCES metric(metric_id),
  tolerance_k    INTEGER NOT NULL CHECK (tolerance_k >= 0),
  residual_owner TEXT NOT NULL,
  created_at     TEXT NOT NULL,
  known_at       TEXT NOT NULL,            -- latest known_at of any input used
  CHECK (opening_run <> closing_run)
);

CREATE TABLE walk_step (                   -- grain: walk x driver_order
  walk_id            TEXT NOT NULL REFERENCES walk(walk_id),
  driver_order       INTEGER NOT NULL CHECK (driver_order >= 1),
  driver_id          TEXT NOT NULL REFERENCES driver(driver_id),
  signed_delta_k     INTEGER NOT NULL,     -- raw, thousands of walk.currency
  display_rounding   TEXT NOT NULL DEFAULT 'mn_1dp',
  residual_status    TEXT NOT NULL CHECK (residual_status IN ('explained','within_tolerance','open')),
  counterfactual_run TEXT REFERENCES run(run_id), -- NULL only for the residual step
  lineage            TEXT,
  PRIMARY KEY (walk_id, driver_order),
  UNIQUE (walk_id, driver_id),
  CHECK ((residual_status = 'explained') = (counterfactual_run IS NOT NULL))
);

-- The brief's flat record, reconstructed as a view over the normalised tables.
CREATE VIEW driver_row AS
SELECT w.walk_id, w.opening_run, w.closing_run, w.basis_id, w.entity_id, w.currency, w.scenario_id,
       s.driver_order, s.driver_id, s.signed_delta_k AS signed_delta, s.residual_status
FROM walk w JOIN walk_step s ON s.walk_id = w.walk_id;
