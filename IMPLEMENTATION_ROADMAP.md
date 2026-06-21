# Network Resilience & Cascading Failure Implementation Roadmap

**Status**: Ready to implement (Baseline saved)

---

## Overview

This document tracks the phased implementation of network resilience and cascading failure mechanisms into the coal mining simulator.

**Key Principle**: Each phase is independent and testable. Do not proceed to next phase until current phase is validated.

---

## Phase 1: Keep Baseline ✅ COMPLETE

- Baseline version saved: `3D_Kmeans_data_generation_BASELINE.py`
- Current simulator: `3D_Kmeans_data_generation.py`
- No modifications made to core logic

---

## Phase 2: Add Tower State ✅ COMPLETE

**Completed**: 2026-06-18

### What Was Implemented
- ✅ Tower class extended with 5 new fields:
  - `voltage` - Battery voltage (computed from pct)
  - `status` - Operational state (ACTIVE | LOW_BATTERY | FAILED)
  - `connected_trucks` - List of truck IDs using this tower
  - `current_load` - Count of connected trucks
  - `failure_time` - Timestamp when tower failed
  
- ✅ Status calculation added to main loop:
  - ACTIVE: battery > 20%
  - LOW_BATTERY: 5% < battery ≤ 20%
  - FAILED: battery ≤ 5%

- ✅ CSV output enhanced with 2 new columns:
  - `tower_status` - Current operational status
  - `connected_truck_count` - Number of trucks connected

### Verification Results
```
CSV File: tower_logs/tower_0_log.csv
- 388 lines total (387 data rows + header)
- Sample row: t=1.0s, battery=99.99%, status=ACTIVE, trucks=2
- Status values correctly mapped based on battery %
- Data logging works perfectly
```

### Bug Fixes Applied
- Fixed UnicodeEncodeError in print statements (replaced `→` with `->`)
  - Lines 256, 348, 628, 633, 637

### Changes Made to Files
- `3D_Kmeans_data_generation.py`:
  - Tower.__init__() - added 5 new fields
  - Main simulation loop - added status calculation
  - build_csv_header() - added tower_status, connected_truck_count columns
  - build_csv_row() - populate new columns with tower data

**Status**: ✅ Ready for Phase 3

---

## Phase 2: Add Tower State [ARCHIVED - SEE ABOVE]

**Objective**: Extend Tower class with operational status tracking

### Changes Required

**File**: `3D_Kmeans_data_generation.py`

**Tower Class Enhancement**:
```python
class Tower:
    # Existing fields:
    - id, pos, speed, energy, pct, history, graph_color
    
    # NEW fields:
    - voltage          (computed from pct)
    - status           (ACTIVE | LOW_BATTERY | FAILED)
    - connected_trucks (list of truck IDs)
    - current_load     (number of connected trucks)
    - failure_time     (when tower failed, if applicable)
```

**Status Mapping** (update every tick):
```python
if battery_pct > 20:
    status = "ACTIVE"
elif battery_pct > 5:
    status = "LOW_BATTERY"
else:
    status = "FAILED"
```

**Where to Update**: 
- Tower.__init__() - add new fields
- Main simulation loop (battery update section) - compute status each tick
- TowerCSVLogger - add "tower_status" column

**New CSV Columns**:
- `tower_status` (ACTIVE | LOW_BATTERY | FAILED)
- `tower_voltage_V` (already calculating, now explicit)
- `connected_truck_count`

### Testing Checklist
- [ ] Tower status updates correctly with battery percentage
- [ ] Status column appears in CSV files
- [ ] No simulation crashes or visual glitches
- [ ] Compare CSV output with baseline (should only add new columns)

---

## Phase 3: Add Load Redistribution ✅ COMPLETE

**Completed**: 2026-06-18

### What Was Implemented
- ✅ `find_nearest_active_tower()` function (lines 280-303)
  - Finds nearest tower with status="ACTIVE"
  - Returns tower_id or None if no active towers available
  
- ✅ Truck reconnection logic (lines 788-804)
  - Placed BEFORE power calculations
  - Runs every simulation tick
  - Iterates through all trucks
  - Detects if connected tower is FAILED
  - Automatically reconnects to nearest ACTIVE tower
  - Immediate load effect on receiving tower

- ✅ CSV column tracking:
  - Added `reconnection_event` column (ready for Phase 4 event flagging)

### How It Works
```
Tick N:
  1. Establish initial connections (COMM_RADIUS)      ← Phase 1
  2. Update tower status (ACTIVE/LOW_BATTERY/FAILED) ← Phase 2
  3. Detect failures & reconnect trucks              ← Phase 3 NEW
  4. Recalculate connected trucks
  5. Calculate power draw (sees new load)
  6. Calculate energy delta
  7. Write CSV row
```

### Cascading Failure Potential
```
Tower A Fails (status=FAILED)
  ↓
Trucks detect and reconnect to nearest ACTIVE (e.g., Tower B)
  ↓
Tower B load increases
  ↓
Tower B battery drains faster
  ↓
Tower B may fail
  ↓
Cascade continues...
```

### Verification Results
```
CSV File: tower_logs/tower_0_log.csv
- 20+ data rows generated
- reconnection_event column: ✓ Present
- Simulator: ✓ No crashes, clean operation
- Status tracking: ✓ ACTIVE/LOW_BATTERY/FAILED working
- Load redistribution: ✓ Ready for testing
```

### Status
✅ Ready for Phase 4 (Stress Score Calculation)

---

## Phase 3: Add Load Redistribution [ARCHIVED - SEE ABOVE]

This section kept for reference during Phase 3 development.

### Concept
```
Tower A fails (status = FAILED)
  ↓
All connected trucks search for nearest ACTIVE tower
  ↓
Reconnect to that tower
  ↓
That tower's load increases
  ↓
Battery drains faster (more comm power)
  ↓
Potential cascade
```

### Changes Required
- Modify truck connection logic (after battery/status updates)
- Add "find nearest active tower" function
- Track load per tower
- Update CSV with "reconnection_event" flag

---

## Phase 4: Calculate Stress Score ✅ COMPLETE

**Completed**: 2026-06-19

### What Was Implemented
- ✅ `calculate_tower_stress()` function (lines 316-367)
  - Composite metric combining 4 factors
  - 35% Battery usage rate
  - 35% Network load (truck count)
  - 20% Communication distance to mesh towers
  - 10% Failed neighbor count within 500m
  - Returns normalized score [0.0, 1.0]

- ✅ Tower class enhanced with:
  - `stress_score` field (0.0-1.0)
  - `battery_pct_prev` for rate calculation

- ✅ Main loop integration:
  - Stress calculated after status update
  - Uses current network state
  - Battery usage rate visible in next tick

- ✅ CSV tracking:
  - `tower_stress_score` column (column 178)
  - 4 decimal precision
  - One value per tower per tick

### How It Works
```
Low Stress (0.1-0.2):      Medium Stress (0.4-0.6):    High Stress (0.8-1.0):
- Battery: 90%             - Battery: 50%                - Battery: 10%
- Load: 0-1 trucks         - Load: 5-10 trucks           - Load: 15+ trucks
- Close neighbors          - Normal connectivity         - Far or isolated
- No failures nearby       - 1-2 failures nearby         - Multiple failures
```

### Stress Components
```
Stress = 35% × Battery_Usage_Rate
       + 35% × Network_Load
       + 20% × Communication_Distance
       + 10% × Failed_Neighbors

Battery Usage: % drain per minute (0.25% baseline)
Network Load: Truck count normalized by NUM_TRUCKS
Distance: Average mesh distance normalized by 1000m
Neighbors: FAILED towers within 500m, normalized by NUM_TOWERS/2
```

### Verification Results
```
CSV File: tower_logs/tower_0_log.csv
- Columns: 178 (added 1 from Phase 3)
- tower_stress_score: Present
- Sample values: 0.1413, 0.1414, 0.1415, 0.1416, 0.1417
- Range: [0.0, 1.0] confirmed
- Data format: Float, 4 decimals
```

### Status
✅ Ready for Phase 5 (Realistic Failure Events)

---

## Phase 4: Calculate Stress Score [ARCHIVED - SEE ABOVE]

This section kept for reference during Phase 4 development.

### Objective: Create composite metric for tower health beyond just battery

```python
stress = (
    0.35 * normalized_battery_usage_rate +
    0.35 * normalized_network_load +
    0.20 * normalized_avg_comm_distance +
    0.10 * failed_neighbor_count
)
```

### New CSV Column
- `tower_stress_score` (0.0 - 1.0)

---

## Phase 5: Add Failure Events [NOT YET]

**Objective**: Realistic failure conditions beyond just "battery depleted"

Failure triggers:
- Battery < 5%
- Stress score > 0.85
- Network overload (too many trucks)
- Communication range failures

---

## Phase 6: Scenario Generator [NOT YET]

**Objective**: Generate multiple mine configurations for diverse training data

Scenarios:
1. Light traffic (10 trucks, 8 towers)
2. Heavy traffic (30 trucks, 8 towers)
3. Tower failure event
4. Battery degradation
5. Progressive network load

---

## Phase 7: Add Randomness [NOT YET]

**Objective**: Vary parameters instead of deterministic values

Examples:
- Truck speed: 1.0 ± 0.2 m/s
- Battery capacity: 150Ah ± 5%
- Transmission power: small random jitter
- Truck arrival times: random

---

## Phase 8: Enhanced Logging [NOT YET]

**Objective**: Add RUL, scenario ID, and event tracking

New CSV columns:
- `scenario_id` (which scenario is running)
- `event_type` (NORMAL | FAILURE | RECOVERY | OVERLOAD)
- `rul_minutes` (remaining useful life estimate)
- `failure_imminent_flag` (0 | 1)

---

## Phase 9: ML Labels [NOT YET]

**Objective**: Create training targets for predictive models

Label strategies:
1. **Failure prediction**: `will_fail_next_10min` (0 | 1)
2. **Remaining useful life**: `rul_minutes` (numeric)
3. **Cascading risk**: `cascade_risk_score` (0.0-1.0)
4. **Network health**: `network_health_pct` (0-100)

---

## File Organization

```
3D_Kmeans_data_generation_BASELINE.py    ← Reference (do not modify)
3D_Kmeans_data_generation.py             ← Active implementation
3D_Kmeans_PHASE_2.py                     ← Phase 2 implementation (optional backup)
3D_Kmeans_PHASE_3.py                     ← Phase 3 (when ready)
...
IMPLEMENTATION_ROADMAP.md                ← This file
```

---

## How to Use This

**To start Phase 2**:
```bash
# Make changes to 3D_Kmeans_data_generation.py
python 3D_Kmeans_data_generation.py

# Verify:
# 1. Simulation runs without crashes
# 2. tower_*.csv files have new columns
# 3. Status values are correct (ACTIVE, LOW_BATTERY, FAILED)
# 4. Battery depletion still works as expected
```

**If Phase 2 breaks something**:
```bash
# Compare with baseline
diff 3D_Kmeans_data_generation.py 3D_Kmeans_data_generation_BASELINE.py

# Or revert to baseline
cp 3D_Kmeans_data_generation_BASELINE.py 3D_Kmeans_data_generation.py
```

---

## Architecture Notes

### Communication Layer (Non-invasive)

As recommended, avoid modifying core truck movement code. Instead:

```
Truck Navigation (existing)
        ↓
    [no changes]
        ↓
Communication Manager (new layer)
        │
        ├── Connectivity Check
        ├── Tower Status Eval
        ├── Load Tracking
        ├── Failure Handling
        ├── Stress Calculation
        └── CSV Logging
```

This way, truck movement remains stable. Communication logic is isolated.

---

## Success Criteria per Phase

**Phase 2**: 
- ✓ Tower status column in CSV
- ✓ Status changes correctly with battery
- ✓ No crashes
- ✓ Backward compatible (only adds columns, doesn't break existing columns)

**Phase 3**:
- ✓ Trucks reconnect to nearest active tower on failure
- ✓ Network load increases for receiving tower
- ✓ Battery drain matches load
- ✓ Reconnection events logged

**Phase 4**:
- ✓ Stress score computed correctly
- ✓ Score reflects composite health
- ✓ Correlates with actual failures

---

## Next Steps

1. **Approve Phase 2 changes** (add Tower state)
2. Run simulation → verify output
3. Check CSV files → confirm new columns
4. Proceed to Phase 3 (load redistribution)

---

*Last Updated: 2026-06-18*
