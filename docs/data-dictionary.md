# Data Dictionary (opening case)

All data synthetic. Classification for every field: synthetic teaching data, no restrictions. Raw money: INTEGER thousands of XTS. Valid time = business date (as_of_date); observed time = known_at.

| Table.field | Grain / key | Type | Unit / currency | Null means | Time role | Source | Owner |
|---|---|---|---|---|---|---|---|
| basis.basis_id | one basis version; PK | TEXT | none | never null | none | methodology register | Methodology lead |
| basis.horizon_months | per basis | INTEGER | months | full-life (value) basis | none | methodology register | Methodology lead |
| basis.effective_from / effective_to | per basis | TEXT date | none | effective_to null: still effective | valid time | methodology register | Methodology lead |
| entity.entity_id | one entity; PK | TEXT | none | never null | none | legal entity register | Finance |
| entity.parent_entity_id | per entity; FK | TEXT | none | top of group | none | legal entity register | Finance |
| scenario.scenario_id | one scenario version; PK | TEXT | none | never null | none | scenario register | Market risk |
| scenario.shock_bp | per scenario | INTEGER | basis points | non-parallel shape defined elsewhere | none | scenario register | Market risk |
| metric.metric_id | one metric; PK | TEXT | none | never null | none | metric register | Methodology lead |
| metric.unit / horizon / owner_role | per metric | TEXT | stated | never null | none | metric register | Methodology lead |
| driver.driver_id | one driver; PK | TEXT | none | never null | none | driver register | Walk author |
| driver.is_residual | per driver | INTEGER 0/1 | none | never null | none | driver register | Walk author |
| run.run_id | one engine execution; PK | TEXT | none | never null | none | run inventory | Run controller |
| run.as_of_date | per run | TEXT date | none | never null | valid time | run inventory | Run controller |
| run.known_at | per run | TEXT timestamp | none | never null | observed time | run inventory | Run controller |
| run.engine_version / assumption_set | per run | TEXT | none | never null | none | run inventory | Run controller |
| run.status | per run | TEXT | preliminary, final, superseded | never null | none | run inventory | Run controller |
| run.supersedes | per run; FK | TEXT | none | original issue | none | run inventory | Run controller |
| run_result.value_k | run x entity x currency x scenario x metric; PK | INTEGER | thousands of currency | never null | inherits run | engine output | Metric owner |
| walk.walk_id | one bridge for one result cell; PK | TEXT | none | never null | none | walk register | Walk author |
| walk.opening_run / closing_run | per walk; FK | TEXT | none | never null | none | walk register | Walk author |
| walk.tolerance_k | per walk | INTEGER | thousands | never null | none | walk policy | Desk lead |
| walk.residual_owner | per walk | TEXT | none | never null | none | walk policy | Desk lead |
| walk.known_at | per walk | TEXT timestamp | none | never null | observed time (latest input) | walk register | Walk author |
| walk_step.driver_order | walk x driver_order; PK | INTEGER | none | never null | none | walk engine | Walk author |
| walk_step.signed_delta_k | per step | INTEGER | thousands of walk currency (raw) | never null | none | walk engine | Driver owner |
| walk_step.display_rounding | per step | TEXT | e.g. mn_1dp | never null | none | walk engine | Walk author |
| walk_step.residual_status | per step | TEXT | explained, within_tolerance, open | never null | none | walk engine | Walk author |
| walk_step.counterfactual_run | per step; FK | TEXT | none | residual step (no run) | none | walk engine | Driver owner |
| driver_row (view) | walk x driver_order | view | as above; signed_delta in thousands | as above | as above | derived | Walk author |

## Chapter 2 position record (data/ch02/*_fixture.json)

| Field | Grain / key | Type | Unit | Null meaning | Time semantics | Source | Owner |
|---|---|---|---|---|---|---|---|
| position_id | one contract; key within fixture | TEXT | none | never null | none | position system | Position owner |
| side | per position | asset / liability | none | never null | none | position system | Position owner |
| kind | per position | fixed / demand | none | never null | none | product catalogue | Product owner |
| balance | per position | number | currency millions, positive (side carries sign) | never null | as of reporting date | position system | Position owner |
| rate | fixed positions | decimal per year | none | demand: not used | fixed at origination | contract | Product owner |
| start, maturity | fixed positions | ISO date | none | demand: not used | valid time | contract | Position owner |
| pay_months | per position | integer | months | never null | none | contract | Product owner |
| day_count | per position | ACT/365F or ACT/360 | none | null = ACT/365F | none | contract | Product owner |
| reset {date, base_rate, beta} | fixed positions with a contractual reset | object | date; decimal; ratio | null = fixed to maturity | reset date must be a payment date | contract and pricing policy | Pricing committee / board |
| replacement_rate | fixed positions | decimal per year | none | null = own rate | earnings only (constant balance sheet) | earnings measure definition | Earnings risk owner |
| spread / base_rate / beta | demand positions | decimal; ratio | none | base_rate null = overnight pillar + spread; beta null = 1 | applies to fixings after reporting date | contract or administered-rate policy | Product owner |
| market_curves.{id}.as_of | per curve | ISO date | none | null = undated (not allowed for comparisons) | must equal reporting date | market data | Market data owner |
| market_curves.{id}.pillars | per curve | [[years, zero rate]] | years; decimal, annual compounding | must include pillar 0 | as of as_of | market data | Market data owner |

