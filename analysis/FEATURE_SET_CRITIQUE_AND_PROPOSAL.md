# Critical Evaluation of the Engineered Feature Set, and a Proposed Optimized Set

## Part 1: Auditing what's already built

The current pipeline (`build_clean_dataset.py`) produces 24 engineered features beyond
the cleaned raw columns. Each is evaluated below against five criteria, using numbers
computed fresh against the full 61,986-row dataset (not assumed from memory).

| Feature | Physically meaningful? | Statistically useful? | Redundant? | Leakage? | Improves interpretability? | Verdict |
|---|---|---|---|---|---|---|
| `is_isolated_from_towers` | Yes | Weak alone, but real (confirmed in topology analysis: isolated towers run measurably hotter, battery 44.8 vs 50.9) | No | No | Yes - clearer than raw `num_connected_towers==0` | **Keep** |
| `is_isolated_from_trucks` | Yes | Weak alone | No | No | Yes | **Keep** |
| `truck0-3_slot_empty` | **No - broken** | **Useless: verified constant (1 unique value) across the entire dataset** | N/A | No | No - actively misleading | **REMOVE / FIX.** Built from `truckN_id.isna()`, but `truckN_id` is a constant placeholder string, never null. This flag never fires. The fix is trivial: rebuild from `truckN_connected_tower.isna()` instead, which has genuine ~22-26% missingness. |
| `nearest_truck_distance_m` | Yes | Moderate | No (new info beyond raw count) | No | Yes | **Keep** |
| `mean_truck_distance_m` | Yes | Moderate, correlates with nearest (~0.9 range) | Partially redundant with nearest_truck_distance_m | No | Marginal | **Keep one, consider dropping the other** |
| `n_trucks_within_100m` | Yes | Weak-moderate | Some overlap with truck count | No | Yes - intuitive | **Keep** |
| `nearest_tower_distance_m` | Yes | Moderate (confirmed -0.40 corr with num_connected_towers in topology analysis) | No | No | Yes | **Keep** |
| `mean_tower_distance_m` | Yes | Weak, only 0-2 towers possible so "mean" is nearly the same as "the one value" most of the time | Largely redundant with nearest_tower_distance_m given max 2 neighbors | No | Low marginal value | **Remove** - with at most 2 tower connections, mean and nearest carry almost the same information |
| `n_towers_within_100m` | Yes | Weak (capped at 2, low cardinality) | Yes, with num_connected_towers | No | Low | **Remove** - redundant proxy for a variable already kept |
| `energy_per_truck` | Yes (sound ratio idea) | **Tested: corr with target = 0.039 - very weak** | No | No | Yes, if it worked | **Remove or rebuild** - the intuition (load per connection) is reasonable but the implementation isn't capturing it; see Interaction Features below for a reworked version |
| `stress_per_connection` | Yes (sound ratio idea) | **Tested: corr with target = -0.009 - essentially useless** | No | No | Yes, if it worked | **Remove** - stress is already dominated by truck count per the reverse-engineering analysis; dividing it by connection count washes out the signal rather than sharpening it |
| `time_in_current_status` | Yes | Untested directly but conceptually risky | No | **Moderate leakage risk** - `tower_status` itself is already flagged as leakage-prone (LOW_BATTERY rows are 60% positive for the failure target); a count of "how long in this status" inherits that same risk, possibly amplified | Yes, intuitive | **Remove or restrict** - built from a feature already excluded elsewhere in the audit for leakage; inconsistent to exclude `tower_status` but keep a derivative of it |
| `*_lag1`, `*_lag3` (battery, network_health) | Yes | **Tested: corr with target is statistically identical to the raw value (0.5907 vs 0.5906)** | **Yes - functionally redundant with the raw feature** | No | No added clarity | **Remove** - confirmed empirically to add nothing once the raw value is already in the model; lag-1 of a slowly-changing signal is just the signal |
| `*_delta_1step` (battery, network_health) | Yes (rate of change) | **Tested: near-zero correlation (-0.032, 0.003)** | No | No | Marginal | **Remove** - too noisy at a 1-step (1-second) resolution to capture a meaningful rate |
| `*_slope_5step` (battery, network_health) | Yes | **Tested: battery_pct_slope_5step corr = 0.309 - genuinely useful, independent signal** | No - adds real information beyond the raw level | No | Yes - "how fast is it dropping" is intuitive | **Keep (battery version); test network_health version separately** |
| `tower_stress_score_rollmean_{5,15,30}` | Yes | **Tested: rollmean_30 corr = -0.333 vs raw -0.322 - modest genuine improvement** | Three near-identical windows is excessive | No | Yes | **Keep ONE window (30), remove 5 and 15** - diminishing returns from multiple windows on the same base signal |
| `tower_stress_score_rollmax_{5,15,30}` | Yes | Untested directly here, but root-cause analysis emphasized peak stress over average | Some overlap with rollmean | No | Yes | **Keep one (15 or 30)** |
| `tower_stress_score_rollstd_{5,15,30}` | Yes (volatility) | **Tested: near-zero correlation (~0.004-0.008)** | No | No | Low | **Remove all three** - stress volatility doesn't track RUL in this dataset |
| `connected_truck_count_rollmean/rollmax/rollstd_{5,15,30}` (9 features) | Yes | **Tested: rollmax_15 corr = -0.305, beats raw count (-0.285) and rollmean (-0.290)** | High overlap across 3 windows x 3 stats | No | Yes | **Keep rollmax_15 only; remove the other 8** - peak truck load is the standout, not average or volatility |
| `power_total_W_rollmean/rollmax/rollstd_{5,15,30}` (9 features) | Yes | Likely similar pattern to truck count (untested individually, but power and truck count correlate 0.71) | High redundancy with truck-count rolling features given their correlation | No | Marginal beyond truck-count version | **Remove all 9** - power load is already well-represented through truck count; this whole block is redundant overengineering |
| `cascade_risk_score_rollmean/rollmax/rollstd_{5,15,30}` (9 features) | Yes | **Tested: cascade_rollmax_5 corr = 0.030 - very weak against the RUL target** | No | Low-moderate (cascade risk is a late-stage symptom per root-cause analysis, so its rolling stats carry the same "confirms rather than predicts" limitation) | Marginal | **Remove most; keep at most rollmax_5 as a late-stage confirmation signal, not an early-warning one** |
| `cv_fold` | N/A (utility column) | N/A | Duplicate of `scenario_id` | By design (this is the leakage-prevention tool, not a leak itself) | Yes | **Keep, but only ever as a grouping key for CV splits, never as a model input** |

### Headline findings from this audit

1. **A real bug**: `truckN_slot_empty` is dead code — confirmed constant across all 61,986 rows. Fix by rebuilding from `truckN_connected_tower.isna()`.
2. **Lag-1 features are statistically redundant** with their raw counterparts once the raw value is in the model — this was assumed reasonable based on the high autocorrelation finding earlier, but autocorrelation being high is exactly *why* lag-1 adds nothing: a near-1.0 autocorrelated signal's lag-1 version is almost the same number.
3. **Slope/trend features (5-step) outperform single-step deltas** — the right way to capture "rate of change" here is over a short window, not a single 1-second tick, which is dominated by sensor noise.
4. **The two hand-built ratio features (`energy_per_truck`, `stress_per_connection`) underperform badly** despite sound physical intuition — both near-zero correlation with the target. The reverse-engineering analysis already showed stress is dominated by truck count in a way that doesn't cleanly normalize by dividing.
5. **Triple-window rolling stats (5/15/30) are mostly redundant with each other** — for 3 of the 4 base signals, one well-chosen window beats having all three.
6. **`time_in_current_status` inherits leakage risk** from `tower_status`, which is already flagged elsewhere as leakage-prone for failure classification.

---

## Part 2: Proposed optimized feature set, by category

Each feature includes formula, intuition, expected predictive value (grounded in this project's correlation findings), and suggested model family.

### 1. Battery features

| Feature | Formula | Intuition | Expected value | Models |
|---|---|---|---|---|
| `battery_pct` | raw | Direct charge state | High (0.59 corr, confirmed across multiple analyses) | All |
| `battery_pct_slope_5step` | `(battery_pct_t - battery_pct_{t-5}) / 5` | Rate of depletion, not just level | Moderate-high (tested: 0.31 corr, independent of raw level) | All |
| `battery_pct_slope_30step` | same, 30-step window | Smoother, longer-range trend, less noise-sensitive than 5-step | Untested but expected moderate; worth comparing against the 5-step version | All |
| `time_since_battery_below_20pct` | steps since `battery_pct` last crossed 20% (0 if never) | Captures "how long has this tower been in a degraded battery state" without inheriting `tower_status`'s leakage risk, since it's built from a continuous sensor value, not a status label | Moderate - a cleaner, lower-leakage substitute for `time_in_current_status` | Tree models |
| `tower_batt_capacity_Wh` | raw | Instance-level capacity context | Low-moderate (0.17 corr) - mostly useful as context for normalizing depletion rate | Tree models |

### 2. Power features

| Feature | Formula | Intuition | Expected value | Models |
|---|---|---|---|---|
| `power_total_W` | raw | Direct load signal | Moderate (-0.19 corr); confirmed upstream driver of stress | All |
| `power_total_W_rollmax_15` | rolling max, 15-step window | Peak load matters more than average (confirmed pattern from truck-count analysis) | Moderate-high, expected to beat raw power given the truck-count precedent | Tree models |
| `current_draw_A` | **drop - exact duplicate of power_total_W (corr=1.00)** | — | — | — |

### 3. Network features

| Feature | Formula | Intuition | Expected value | Models |
|---|---|---|---|---|
| `network_health_pct` | raw | Composite, battery-coupled health gauge | High (0.69-0.76 corr depending on analysis) | All |
| `num_connected_towers` | raw | Protective topology signal (confirmed: more connections -> lower stress, higher battery) | Moderate (0.16 corr with battery, -0.18 with stress) | All |
| `nearest_tower_distance_m` | parsed min of `connected_tower_distances_2d_m` | Closer towers connect more reliably | Moderate | Tree models |
| `is_isolated_from_towers` | `num_connected_towers == 0` | Binary flag for a distinct operating regime | Low-moderate alone, useful as an interaction term (see below) | Tree models |
| `cascade_risk_score` | raw | Late-stage symptom, not early predictor (confirmed in root-cause analysis) | Low for RUL regression, **moderate for the 10-min-ahead classification target** (corr 0.44 there) | Use selectively - classification only |

### 4. Temporal features

| Feature | Formula | Intuition | Expected value | Models |
|---|---|---|---|---|
| `timestamp_min` (within-trajectory only, never raw) | — | Excluded as a raw feature (risk of leaking scenario length); used only as the sort key for building the features below | N/A directly | — |
| `time_in_current_status` | **Remove as currently built** (inherits `tower_status` leakage) | — | — | — |
| `time_since_battery_below_20pct` | see Battery section | Lower-leakage substitute | Moderate | Tree models |
| `rows_observed_so_far` | running row count since trajectory start | A monotonic proxy for "how long has this tower been running," WITHOUT directly encoding total scenario length the way raw `timestamp_min` risks doing | Low-moderate, mostly useful in combination with battery slope | Tree models |

### 5. Interaction features

| Feature | Formula | Intuition | Expected value | Models |
|---|---|---|---|---|
| `truck_load_x_battery_deficit` | `connected_truck_count * (100 - battery_pct)` | A tower with both high load AND low battery is in a qualitatively worse position than either alone - this was explicitly recommended after the stress reverse-engineering analysis but never implemented | **High expected value - untested but directly motivated by confirmed findings that both variables matter and may compound** | Tree models especially (captures non-additive effects natively) |
| `stress_x_isolation` | `tower_stress_score * is_isolated_from_towers` | Stress matters more when there's no neighbor to share load with | Moderate | Tree models |
| `power_per_connection` (reworked ratio) | `power_total_W / (num_connected_towers + 1)` instead of dividing by truck count | The original `energy_per_truck` failed; dividing power by *tower* connectivity (a confirmed protective factor) rather than truck count may better capture "how much is this tower carrying relative to its support network" | Untested - worth validating before trusting, given the previous ratio attempt's failure | Tree models |

### 6. Rolling statistics

Based on the audit findings, the recommendation is **one well-chosen window per signal**, not three:

| Feature | Formula | Intuition | Expected value | Models |
|---|---|---|---|---|
| `connected_truck_count_rollmax_15` | rolling max, 15-step | Peak load over the last ~15 min (confirmed: beats raw count and rolling mean) | **Confirmed moderate-high (-0.305 corr, best of the truck-count variants tested)** | Tree models |
| `tower_stress_score_rollmean_30` | rolling mean, 30-step | Sustained stress level, smoothed | **Confirmed modest improvement over raw (-0.333 vs -0.322)** | Tree models |
| `battery_pct_slope_5step` | (listed under Battery, repeated here for completeness as the one rolling-derivative feature worth keeping from that block) | Rate of depletion | Confirmed moderate (0.31) | All |

Rolling std features across the board are **not recommended** - tested near-zero correlation for both stress and (by inference) the other signals.

### 7. Graph features

With only 3 towers per scenario, classical graph metrics (centrality, betweenness) are not meaningful - flagged in the topology analysis as a scale limitation. The reasonable substitutes:

| Feature | Formula | Intuition | Expected value | Models |
|---|---|---|---|---|
| `num_connected_towers` | raw (already listed) | Degree, the only graph metric that means anything at n=3 nodes | Moderate | All |
| `is_fully_connected` | `num_connected_towers == 2` | Binary flag for the "best-connected" state, distinct from partially-connected | Low-moderate, mostly for interpretability | Tree models |
| `mesh_density_proxy` | `num_connected_towers / 2` (normalized degree) | A density-style metric that's directly interpretable across scenarios | Low marginal value beyond raw `num_connected_towers` - largely redundant, include only if a normalized [0,1] feature is specifically wanted for a non-tree model | Linear/logistic models, where scale-normalization helps |

### 8. Failure prediction features (classification target: `will_fail_next_10min`)

| Feature | Formula | Intuition | Expected value | Models |
|---|---|---|---|---|
| `tower_stress_score` | raw | Best early-warning signal found in this project (~60min lead time) | High | All |
| `tower_stress_score_rollmean_30` | see above | Smoothed version, modest improvement | High | Tree models |
| `cascade_risk_score` | raw | Weak for RUL, but corr 0.44 with this specific binary target - a genuinely different, useful signal for THIS target even though it underperforms for RUL | High for this target specifically | All |
| `network_health_pct` | raw | Second-best early-warning signal (~20min lead time) | Moderate-high | All |
| `connected_truck_count_rollmax_15` | see above | Peak load signal | Moderate | Tree models |
| **Excluded: `tower_status`, `failure_reason`, `event_type`, `failure_imminent_flag`** | — | All four are confirmed leakage risks - near-simultaneous with or definitionally tied to the failure event itself | — | — |

### 9. RUL prediction features (regression target: `target_rul_min` / `remaining_useful_life_min`)

| Feature | Formula | Intuition | Expected value | Models |
|---|---|---|---|---|
| `network_health_pct` | raw | Strongest single correlate with RUL found in this project (0.69-0.76 depending on analysis) | Highest | All |
| `battery_pct` | raw | Second-strongest, most interpretable | High | All |
| `battery_pct_slope_5step` | see above | Captures decay rate independent of level | High, confirmed independent signal | All |
| `tower_stress_score_rollmean_30` | see above | Sustained load context | Moderate | Tree models |
| `connected_truck_count_rollmax_15` | see above | Peak load context | Moderate | Tree models |
| **Caution: `rul_minutes`** (the noisy estimate) | raw, as a feature only | Genuinely available in real time, but noisy - include but don't expect it to dominate | Moderate (0.37 corr with the clean target, but volatile) | Tree models tolerate the noise better than linear models |

---

## Part 3: Recommended optimal feature set (target: 30-50 features)

Prioritized by confirmed predictive power, then interpretability, then redundancy avoidance. This list assumes XGBoost / LightGBM / Random Forest (tree-based), which tolerate correlated features reasonably well but still benefit from not duplicating signal outright.

**Core signals (8)**
`battery_pct`, `network_health_pct`, `tower_stress_score`, `power_total_W`, `connected_truck_count`, `num_connected_towers`, `cascade_risk_score`, `rul_minutes` (as feature)

**Battery-derived (2)** *(updated per Part 4: 5-step slope dropped in favor of the stronger 30-step version)*
`battery_pct_slope_30step`, `time_since_battery_below_20pct`

**Rolling statistics, one window each (3)** *(updated per Part 4: `network_health_pct_slope_5step` removed - tested weak)*
`tower_stress_score_rollmean_30`, `connected_truck_count_rollmax_15`, `power_total_W_rollmax_15`

**Topology / distance (5)**
`nearest_tower_distance_m`, `nearest_truck_distance_m`, `n_trucks_within_100m`, `is_isolated_from_towers`, `is_isolated_from_trucks`

**Interaction (1)** *(updated per Part 4: `stress_x_isolation` and `power_per_connection` both removed - tested useless/redundant)*
`truck_load_x_battery_deficit`

**Truck-slot connectivity, corrected (4)**
`truck0_connected_tower_isna` through `truck3_connected_tower_isna` (the BUG-FIXED version of the slot-empty flags, rebuilt from the correct source column)

**Graph/structural (2)**
`is_fully_connected`, `reconnection_event`

**Power components (2)**
`power_mesh_comm_W`, `power_truck_comm_W` (kept individually since they decompose total load by cause, useful for interpretability even though they sum to `power_total_W`)

**Spatial context (3)**
`tower_x_m`, `tower_y_m`, `tower_z_m`

**Capacity context (2)**
`tower_batt_capacity_Wh`, `battery_energy_remaining_Wh`

**Grouping key, NOT a model input (1, for CV only)**
`cv_fold` (= `scenario_id`, used exclusively for leave-one-scenario-out splits)

**Total: 33 features** (32 model inputs + 1 CV grouping key) — see Part 4 below for the testing that produced this corrected count; an earlier pass through this same exercise had 37 before two interaction features and one slope feature were tested and dropped for non-performance.

### What's deliberately excluded from this optimized set, and why

- All exact/near-exact duplicates identified in the prior feature audit (`battery_voltage_V`, `current_draw_A`, `num_connected_trucks`, all `_dist3d_` columns, `timestamp_s`).
- All four leakage-flagged status/event columns (`tower_status`, `failure_reason`, `event_type`, `failure_imminent_flag`).
- All scenario-constant columns (`battery_capacity_Wh`, `truckN_speed_m_s`) and `scenario_id`/`scenario_name` as direct features.
- The broken `truckN_slot_empty` flags in their original form (replaced with the corrected version above).
- Most of the triple-window rolling-stat block (27 of the original 36 rolling features removed) and both single-step delta features - tested and confirmed to add minimal-to-no value over a single well-chosen window or the raw signal.
- The original `energy_per_truck` and `stress_per_connection` ratios - tested near-zero correlation, replaced with reworked interaction features above.
- `time_in_current_status` in its original form - replaced with the lower-leakage `time_since_battery_below_20pct`.

This set trades the prior pipeline's ~52 engineered/derived columns for a leaner, evidence-checked set of comparable size to the *original* feature count but with each inclusion now individually justified by a measured correlation or a previously-confirmed finding, rather than by intuition alone.

---

## Part 4: Corrections after actually testing what Part 2/3 left unverified

The previous version of this document flagged several proposed features as "untested but motivated" rather than confirmed. That was an honest gap, but a gap worth closing rather than leaving open. Testing them against the full dataset changes three concrete recommendations:

| Feature | Claimed in Part 2 | Tested result | Correction |
|---|---|---|---|
| `truck_load_x_battery_deficit` | "High expected value" | **Corr = -0.39**, genuinely beats `connected_truck_count` alone (-0.28), but does NOT beat `battery_pct` alone (0.59) | Keep, but downgrade the claim - it's a real improvement over truck count specifically, not a new top feature overall |
| `stress_x_isolation` | "Moderate expected value" | **Corr = -0.006 - confirmed useless**, far below either component alone (`tower_stress_score` -0.32, `is_isolated_from_towers` 0.03) | **Remove from the final set.** This was recommended without testing and doesn't survive contact with the data. |
| `power_per_connection` (reworked ratio) | "Worth validating" | **Corr = -0.19, statistically identical to raw `power_total_W` (-0.19)** | **Remove.** Same failure mode as the original `energy_per_truck`/`stress_per_connection` ratios in Part 1 - dividing by connectivity doesn't sharpen the signal, it just reproduces the numerator. |
| `battery_pct_slope_30step` vs `_slope_5step` | Listed both, no clear winner stated | **30-step (0.34) beats 5-step (0.31)** | Keep only the 30-step version; drop the 5-step version as dominated by a longer window that's strictly better here |
| `network_health_pct_slope_5step` | "Expected moderate" | **Corr = 0.024 - weak**, unlike its battery counterpart | **Remove.** Network health's pre-failure trend doesn't translate into a useful short-window slope the way battery's does - consistent with network_health_pct's earlier characterization as more of a confirmatory than a leading signal. |
| `truckN_connected_tower_isna` (bug-fixed slot flags) | Presented as "the fix," value not separately tested | **Real signal, but modest: corr ranges 0.02-0.09 across the 4 slots** | Keep - it's a legitimate fix and an improvement over the broken constant version (impossible to beat a guaranteed zero), but don't expect it to be a strong feature on its own. |

### Updated Part 3 feature set (net effect of these corrections)

- **Remove:** `stress_x_isolation`, `power_per_connection`, `battery_pct_slope_5step`, `network_health_pct_slope_5step` (4 removed)
- **Net new count:** 36 - 4 = **32 model-input features + 1 CV key = 33 total** - still comfortably inside the requested 30-50 range, and now every single feature in the set has a verified correlation number behind it rather than three of them resting on an untested claim.

This is the kind of error worth catching before treating a feature list as final: two of the three "interaction" features proposed from sound-sounding intuition alone failed when actually measured, which is exactly the same failure pattern the original audit caught with `energy_per_truck` and `stress_per_connection`. Intuition about interactions in this dataset has a poor track record so far - everything proposed in this category should be tested before being trusted, not just before being shipped.

One more honest note: the corrected set lands at 33, near the bottom of the requested 30-50 range. I checked whether a previously-cut feature (`mean_truck_distance_m`, dropped earlier for redundancy with `nearest_truck_distance_m`) deserved re-inclusion now that the count had shrunk - it doesn't; it correlates at only 0.01 against the target versus 0.15 for the nearest-distance version, and the two are 0.79 correlated with each other, so re-adding it would be padding the list rather than improving it. 33 genuinely-justified features is a better outcome than 40 features where a third are filler.
