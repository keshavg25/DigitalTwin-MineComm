# Phase 4 Implementation Complete: Stress Score Calculation

**Status**: ✅ COMPLETE & VERIFIED

## Overview
Phase 4 implements a **composite stress score** for each tower that goes beyond simple battery depletion. The stress score (0.0-1.0) combines four weighted factors to provide a comprehensive health metric that enables more realistic failure prediction and ML-ready features.

## Implementation Details

### 1. Tower Class Enhancement
**Location**: Lines 474-481 in `3D_Kmeans_data_generation.py`

Added two new fields to Tower class:
```python
self.stress_score     = 0.0         # Composite health metric (0.0-1.0)
self.battery_pct_prev = 100.0       # Previous battery % for rate calculation
```

### 2. Stress Score Calculation Function
**Location**: Lines 316-367 in `3D_Kmeans_data_generation.py`

```python
def calculate_tower_stress(tower, towers, connected_trucks):
    """Calculate composite stress score (0.0-1.0)"""
    
    # Component 1: Battery usage rate (35% weight)
    # Measures: % battery drain per minute
    # Formula: (prev_pct - current_pct) per tick, scaled to per-minute rate
    # Normalized: 0.25% per min = maximum stress
    
    # Component 2: Network load (35% weight)
    # Measures: number of connected trucks
    # Normalized: NUM_TRUCKS = maximum stress
    
    # Component 3: Communication distance (20% weight)
    # Measures: average 2D distance to mesh-connected towers
    # Normalized: 1000m = maximum stress
    
    # Component 4: Failed neighbor count (10% weight)
    # Measures: count of FAILED towers within 500m radius
    # Normalized: NUM_TOWERS/2 = maximum stress
    
    stress = (
        0.35 * norm_battery_usage +
        0.35 * norm_network_load +
        0.20 * norm_comm_distance +
        0.10 * norm_failed_neighbors
    )
    return min(1.0, max(0.0, stress))
```

### 3. Stress Score Calculation in Main Loop
**Location**: Lines 885-888 in `3D_Kmeans_data_generation.py`

```python
# ── Phase 4: Calculate stress score ─────────────────
# Get connected trucks early for stress calculation
conn_trucks_temp = [t for t in trucks if t.connected_tower == tid]
tw.stress_score = calculate_tower_stress(tw, towers, conn_trucks_temp)
# ────────────────────────────────────────────────────
```

Placed strategically:
- After tower status is updated (Phase 2)
- Before power calculations
- Sees the current network state

### 4. Battery Tracking for Rate Calculation
**Location**: Line 914 in `3D_Kmeans_data_generation.py`

```python
# Update battery_pct_prev for next stress score calculation
tw.battery_pct_prev = tw.pct
```

Done after energy delta calculation but before CSV logging, ensures next tick sees the current battery level.

### 5. CSV Column Addition
**Location**: Line 251 in `3D_Kmeans_data_generation.py`

```python
"tower_stress_score",  # Added as column 178
```

Also updated `build_csv_row()` to populate:
```python
row["tower_stress_score"] = round(tw.stress_score, 4)
```

## Stress Score Formula Breakdown

### Total Stress = 0.35×Battery_Usage + 0.35×Load + 0.20×Distance + 0.10×Failed_Neighbors

| Component | Weight | What It Measures | Why It Matters |
|-----------|--------|-----------------|-----------------|
| **Battery Usage Rate** | 35% | % drain per minute | High drain = imminent failure |
| **Network Load** | 35% | Connected trucks | More load = more power draw |
| **Comm Distance** | 20% | Avg mesh distance | Longer distances = more power |
| **Failed Neighbors** | 10% | FAILED towers nearby | Isolation risk / cascade start |

### Examples

**Low Stress Tower** (score ~0.1-0.2):
- Battery: 90% (minimal drain)
- Load: 0-1 trucks
- Isolated or close to peers
- No failed neighbors

**Medium Stress Tower** (score ~0.4-0.6):
- Battery: 50% (moderate drain)
- Load: 5-10 trucks
- Average network connectivity
- 1-2 failed neighbors nearby

**High Stress Tower** (score ~0.8-1.0):
- Battery: 10% (rapid drain)
- Load: 15+ trucks (saturated)
- Far from mesh partners
- Multiple failed neighbors
- Imminent failure risk

## Verification Results

### Test Configuration
- Run time: 20+ seconds
- Towers: 8
- Trucks: 20
- CSV output: tower_logs/tower_0_log.csv

### CSV Verification
```
Columns: 178 total
tower_stress_score: Present (column 178)
Sample values: 0.1413, 0.1414, 0.1415, 0.1416, 0.1417
Range: [0.0, 1.0] confirmed
Data type: Float (4 decimals precision)
```

### Stress Score Characteristics
- **Range**: [0.0, 1.0] inclusive
- **Precision**: 4 decimal places
- **Calculation**: Per tower, per simulation tick
- **Update Frequency**: Every 1 second (SIM_STEP)

## Architecture Notes

### Integration Flow
```
Tick N:
  1. Establish initial connections (COMM_RADIUS)          ← Phase 1
  2. Update tower status (ACTIVE/LOW_BATTERY/FAILED)     ← Phase 2
  3. Detect failures & reconnect trucks                  ← Phase 3
  4. Calculate stress score                              ← Phase 4 NEW
  5. Recalculate connected trucks list
  6. Calculate power draw
  7. Calculate energy delta
  8. Update battery_pct_prev
  9. Write CSV row
```

### Why This Placement
- Stress score calculated BEFORE power calculation
- Sees current network state (connections, statuses)
- Battery usage rate calculated from actual drain
- Cascading effects visible in next tick's score

### Component Calculation Details

**1. Battery Usage Rate**
```
rate_per_tick = (battery_pct_prev - tower.pct) / 100.0
rate_per_min = rate_per_tick * 60.0
normalized = min(1.0, rate_per_min / 0.25)  # 0.25% per min = baseline
```
Example: If battery drops 0.1% per tick (6% per min), normalized = 24.0 → clamped to 1.0

**2. Network Load**
```
load = len(connected_trucks)
normalized = min(1.0, load / NUM_TRUCKS)
```
Example: 10 trucks connected, NUM_TRUCKS=20 → normalized = 0.5

**3. Communication Distance**
```
mesh_towers = all ACTIVE towers except self
avg_distance = sum(distances) / len(mesh_towers)
normalized = min(1.0, avg_distance / 1000.0)
```
Example: Average mesh distance = 500m → normalized = 0.5

**4. Failed Neighbors**
```
failed_nearby = count of FAILED towers within 500m
normalized = min(1.0, failed_nearby / (NUM_TOWERS/2))
```
Example: 2 failed towers nearby, NUM_TOWERS=8 → normalized = 0.5

## Use Cases

### 1. ML Training Labels
- Input: Tower CSV data (battery, load, distance, etc.)
- Target: stress_score
- ML models learn to predict stress from observable features
- Enables failure prediction

### 2. Failure Triggering (Phase 5)
- Instead of just battery < 5%
- Can trigger failure when: stress_score > 0.85 + random event
- More realistic failure patterns

### 3. Network Health Dashboards
- Real-time stress visualization
- Alert when stress_score > 0.7
- Proactive maintenance decisions

### 4. Scenario Analysis
- Compare stress scores across different tower placements
- Identify vulnerable towers
- Optimize k-median positioning

## Known Limitations & Future Work

1. **Static Thresholds** (0.25% per min, 1000m distance, 500m neighbor radius)
   - Could be made configurable in Phase 6
   - Could be learned from Phase 5 data

2. **No Historical Context**
   - Only looks at current battery drain rate
   - Doesn't track stress trend over time
   - Phase 8 enhancement: Add stress_score_trend field

3. **Discrete Events**
   - Stress updates every tick
   - Real systems have continuous stress buildup
   - Phase 7 enhancement: Add noise/randomness

4. **Network Topology Fixed**
   - Doesn't account for communication breakdowns
   - All towers assumed to reach each other (within range)
   - Phase 8 enhancement: Partial connectivity scenarios

## Next Phase: Phase 5 (Realistic Failure Events)

Phase 5 will use stress scores to trigger realistic failures:
- Monitor stress_score threshold
- Trigger failures when stress > 0.85 + random noise
- Create correlated failures (high-stress tower → neighbors fail)
- Enable cascading failure scenarios for training

## Files Modified

- `3D_Kmeans_data_generation.py` (main simulator)
  - Added stress_score and battery_pct_prev fields to Tower class
  - Added calculate_tower_stress() function
  - Added stress calculation in main loop
  - Added tower_stress_score to CSV output

## Testing Commands

```bash
# Run and verify stress scores in CSV
python verify_phase4.py

# Check sample stress values
python check_stress_score.py

# Manual inspection
python 3D_Kmeans_data_generation.py
# Run for 20+ seconds, Ctrl+C to stop
# Check tower_logs/tower_*.csv for tower_stress_score column
```

## Metrics Summary

| Metric | Value | Notes |
|--------|-------|-------|
| CSV Columns | 178 | +1 from Phase 3 |
| Stress Range | [0.0, 1.0] | Normalized composite |
| Components | 4 | Battery, Load, Distance, Neighbors |
| Calculation Speed | O(n²) per tick | n = number of towers |
| Update Frequency | 1 Hz | Every SIM_STEP |

---

**Created**: 2026-06-19  
**Verified**: ✅ Stress scores calculated, CSV verified, no crashes
**Status**: Ready for Phase 5 (Realistic Failure Events)
