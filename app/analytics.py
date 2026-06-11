"""Fleet lifecycle analytics — the decision core of FleetRx.

Pure functions over plain dictionaries. No database, no Flask: everything here
is deterministic and unit-testable, which is also what makes the recommendations
explainable in a review. The data layer supplies raw aggregates (computed in
SQL); this module turns them into a 0-100 replacement score, a KEEP / MONITOR /
REPLACE recommendation, an estimated annual saving, and a budget-constrained
replacement plan.

Industry rules of thumb encoded here:
  * Replace when annual repair cost exceeds ~40% of the vehicle's value.
  * Treat ~72 hours/year of unplanned downtime as the unreliability threshold.
  * Aging vehicles' maintenance cost trends upward ~25-30% per year.
These are configurable per vehicle class below.
"""

# Replace/monitor thresholds (tunable policy knobs)
REPAIR_TO_VALUE_REPLACE = 0.40   # 40% rule
DOWNTIME_REPLACE_HOURS = 72.0    # annual downtime that signals unreliability

# Score weights — must sum to 1.0
WEIGHTS = {"ratio": 0.45, "downtime": 0.25, "usage": 0.30}

# Score bands -> recommendation
REPLACE_SCORE = 70
MONITOR_SCORE = 45

# Per-class lifecycle profiles. life_* feed the age/usage signal; maint_growth
# projects next year's repair cost; downtime_hourly prices lost availability;
# new_maint_rate estimates a replacement unit's annual upkeep as a fraction of
# its purchase price.
CLASS_PROFILES = {
    "Sedan":          {"life_years": 8,  "life_miles": 100000, "maint_growth": 0.25, "downtime_hourly": 45,  "new_maint_rate": 0.04},
    "Light Truck":    {"life_years": 10, "life_miles": 120000, "maint_growth": 0.27, "downtime_hourly": 60,  "new_maint_rate": 0.04},
    "Heavy Truck":    {"life_years": 12, "life_miles": 150000, "maint_growth": 0.28, "downtime_hourly": 90,  "new_maint_rate": 0.045},
    "Refuse Truck":   {"life_years": 8,  "life_miles": 130000, "maint_growth": 0.30, "downtime_hourly": 110, "new_maint_rate": 0.05},
    "Street Sweeper": {"life_years": 8,  "life_miles": 110000, "maint_growth": 0.30, "downtime_hourly": 95,  "new_maint_rate": 0.05},
}
DEFAULT_PROFILE = {"life_years": 10, "life_miles": 120000, "maint_growth": 0.27, "downtime_hourly": 60, "new_maint_rate": 0.04}


def profile_for(vehicle_class):
    return CLASS_PROFILES.get(vehicle_class, DEFAULT_PROFILE)


def _capped_ratio(value, threshold):
    """value/threshold clamped to [0, 1], guarding divide-by-zero."""
    if threshold <= 0:
        return 0.0
    return max(0.0, min(value / threshold, 1.0))


def signals(metrics, profile):
    """Three normalized 0-100 pressure signals."""
    s_ratio = _capped_ratio(metrics["repair_to_value"], REPAIR_TO_VALUE_REPLACE) * 100
    s_downtime = _capped_ratio(metrics["annual_downtime_hours"], DOWNTIME_REPLACE_HOURS) * 100
    # Usage = the more advanced of age-life and mileage-life.
    age_use = _capped_ratio(metrics["age_years"], profile["life_years"])
    mile_use = _capped_ratio(metrics["odometer_miles"], profile["life_miles"])
    s_usage = max(age_use, mile_use) * 100
    return {"ratio": round(s_ratio, 1), "downtime": round(s_downtime, 1), "usage": round(s_usage, 1)}


def replacement_score(sig):
    score = WEIGHTS["ratio"] * sig["ratio"] + WEIGHTS["downtime"] * sig["downtime"] + WEIGHTS["usage"] * sig["usage"]
    return round(score)


def recommend(score, repair_to_value):
    # The 40% rule is a hard trigger regardless of the composite score.
    if repair_to_value >= REPAIR_TO_VALUE_REPLACE or score >= REPLACE_SCORE:
        return "REPLACE"
    if score >= MONITOR_SCORE:
        return "MONITOR"
    return "KEEP"


def projected_annual_savings(metrics, profile):
    """Estimated annual cost avoided by replacing the unit now.

    keep_cost = next year's projected repair spend (grown) + priced downtime
    new_cost  = a replacement unit's expected annual upkeep
    savings   = keep_cost - new_cost (never negative)
    """
    grown_repair = metrics["annual_repair_cost"] * (1 + profile["maint_growth"])
    downtime_cost = metrics["annual_downtime_hours"] * profile["downtime_hourly"]
    keep_cost = grown_repair + downtime_cost
    new_cost = metrics["replacement_cost"] * profile["new_maint_rate"]
    return round(max(0.0, keep_cost - new_cost))


def analyze(metrics):
    """Full analysis for one vehicle.

    `metrics` must contain: vehicle_class, repair_to_value, annual_repair_cost,
    annual_downtime_hours, age_years, odometer_miles, current_value,
    replacement_cost, cost_per_mile, lifetime_repair_cost.
    """
    profile = profile_for(metrics["vehicle_class"])
    sig = signals(metrics, profile)
    score = replacement_score(sig)
    rec = recommend(score, metrics["repair_to_value"])
    savings = projected_annual_savings(metrics, profile)
    payback = round(metrics["replacement_cost"] / savings, 1) if savings > 0 else None
    return {
        "signals": sig,
        "replacement_score": score,
        "recommendation": rec,
        "projected_annual_savings": savings,
        "simple_payback_years": payback,
        "drivers": _explain(sig, metrics),
    }


def _explain(sig, metrics):
    """Human-readable reasons, ordered by which signal is most elevated."""
    reasons = []
    if metrics["repair_to_value"] >= REPAIR_TO_VALUE_REPLACE:
        reasons.append(
            f"Annual repairs are {metrics['repair_to_value']*100:.0f}% of the vehicle's value "
            f"(over the {int(REPAIR_TO_VALUE_REPLACE*100)}% replacement threshold)."
        )
    if metrics["annual_downtime_hours"] >= DOWNTIME_REPLACE_HOURS:
        reasons.append(
            f"{metrics['annual_downtime_hours']:.0f} hours of downtime in the last year "
            f"exceeds the {int(DOWNTIME_REPLACE_HOURS)}-hour reliability threshold."
        )
    if sig["usage"] >= 90:
        reasons.append("The unit is at or past its expected service life by age or mileage.")
    if not reasons:
        reasons.append("Operating costs and reliability are within normal range for the class.")
    return reasons


def build_replacement_plan(candidates, budget):
    """Greedy budget optimizer.

    Given a budget and a list of candidate vehicles (each with replacement_cost
    and projected_annual_savings), select the set that maximizes total annual
    savings without exceeding the budget. We sort by savings-per-dollar and take
    greedily — a fast, defensible heuristic for the 0/1 knapsack this represents.

    Returns the chosen units plus roll-up totals.
    """
    eligible = [c for c in candidates if c.get("projected_annual_savings", 0) > 0 and c.get("replacement_cost", 0) > 0]
    eligible.sort(key=lambda c: c["projected_annual_savings"] / c["replacement_cost"], reverse=True)

    selected, spent, saved = [], 0.0, 0.0
    for c in eligible:
        if spent + c["replacement_cost"] <= budget:
            selected.append(c)
            spent += c["replacement_cost"]
            saved += c["projected_annual_savings"]

    payback = round(spent / saved, 1) if saved > 0 else None
    return {
        "budget": budget,
        "units_selected": len(selected),
        "total_replacement_cost": round(spent),
        "budget_remaining": round(budget - spent),
        "total_annual_savings": round(saved),
        "blended_payback_years": payback,
        "selected": selected,
    }
