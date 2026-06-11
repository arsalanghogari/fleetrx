"""Database access layer.

Thin wrapper over the standard-library sqlite3 module. All SQL lives here. This
layer computes the raw aggregates for each vehicle (lifetime and trailing-year
repair cost, downtime, cost-per-mile, repair-to-value, age) and hands them to
the analytics module for scoring. The API and view layers never touch SQL.
"""

import os
import sqlite3
from datetime import date, datetime
from flask import g, current_app
from . import analytics

DEFAULT_DB_PATH = os.path.join(os.path.dirname(__file__), "fleetrx.sqlite3")
TRAILING_DAYS = 365


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"], detect_types=sqlite3.PARSE_DECLTYPES)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    with open(os.path.join(os.path.dirname(__file__), "schema.sql"), encoding="utf-8") as f:
        db.executescript(f.read())
    db.commit()


def _row(r):
    return {k: r[k] for k in r.keys()} if r is not None else None


# --------------------------------------------------------------------------- #
# Metrics
# --------------------------------------------------------------------------- #

def _age_years(in_service_date, as_of):
    start = datetime.strptime(in_service_date, "%Y-%m-%d").date()
    return round((as_of - start).days / 365.25, 1)


def compute_metrics(vehicle_row, as_of=None):
    """Build the raw metric dict that analytics.analyze() expects."""
    as_of = as_of or date.today()
    cutoff = (as_of.toordinal() - TRAILING_DAYS)
    db = get_db()

    lifetime = db.execute(
        "SELECT COALESCE(SUM(cost),0) AS c, COALESCE(SUM(downtime_hours),0) AS d "
        "FROM repair WHERE vehicle_id = ?",
        (vehicle_row["id"],),
    ).fetchone()

    rows = db.execute(
        "SELECT cost, downtime_hours, service_date FROM repair WHERE vehicle_id = ?",
        (vehicle_row["id"],),
    ).fetchall()
    annual_cost = 0.0
    annual_downtime = 0.0
    for r in rows:
        try:
            ordn = datetime.strptime(r["service_date"], "%Y-%m-%d").date().toordinal()
        except ValueError:
            continue
        if ordn >= cutoff:
            annual_cost += r["cost"]
            annual_downtime += r["downtime_hours"]

    current_value = vehicle_row["current_value"] or 0
    odometer = vehicle_row["odometer_miles"] or 0
    repair_to_value = (annual_cost / current_value) if current_value > 0 else 1.0
    cost_per_mile = (lifetime["c"] / odometer) if odometer > 0 else 0.0

    return {
        "vehicle_class": vehicle_row["vehicle_class"],
        "current_value": current_value,
        "replacement_cost": vehicle_row["replacement_cost"],
        "odometer_miles": odometer,
        "age_years": _age_years(vehicle_row["in_service_date"], as_of),
        "lifetime_repair_cost": round(lifetime["c"], 2),
        "annual_repair_cost": round(annual_cost, 2),
        "annual_downtime_hours": round(annual_downtime, 1),
        "repair_to_value": round(repair_to_value, 3),
        "cost_per_mile": round(cost_per_mile, 3),
    }


def _vehicle_with_analysis(vehicle_row, as_of=None):
    v = _row(vehicle_row)
    metrics = compute_metrics(vehicle_row, as_of)
    analysis = analytics.analyze(metrics)
    v["metrics"] = metrics
    v["analysis"] = analysis
    # Promote the most-used fields to the top level for easy table rendering.
    v["replacement_score"] = analysis["replacement_score"]
    v["recommendation"] = analysis["recommendation"]
    v["repair_to_value"] = metrics["repair_to_value"]
    v["projected_annual_savings"] = analysis["projected_annual_savings"]
    return v


# --------------------------------------------------------------------------- #
# Vehicles
# --------------------------------------------------------------------------- #

def list_vehicles(department=None, vehicle_class=None, recommendation=None, status=None):
    sql = "SELECT * FROM vehicle WHERE 1=1"
    params = []
    if department:
        sql += " AND department = ?"; params.append(department)
    if vehicle_class:
        sql += " AND vehicle_class = ?"; params.append(vehicle_class)
    if status:
        sql += " AND status = ?"; params.append(status)
    sql += " ORDER BY unit_number"
    rows = get_db().execute(sql, params).fetchall()
    vehicles = [_vehicle_with_analysis(r) for r in rows]
    if recommendation:
        vehicles = [v for v in vehicles if v["recommendation"] == recommendation]
    return vehicles


def get_vehicle(vehicle_id):
    r = get_db().execute("SELECT * FROM vehicle WHERE id = ?", (vehicle_id,)).fetchone()
    return _vehicle_with_analysis(r) if r else None


def get_vehicle_by_unit(unit_number):
    r = get_db().execute("SELECT * FROM vehicle WHERE unit_number = ?", (unit_number,)).fetchone()
    return _vehicle_with_analysis(r) if r else None


def create_vehicle(data):
    db = get_db()
    cur = db.execute(
        """INSERT INTO vehicle
           (unit_number, department, vehicle_class, make, model, model_year,
            acquisition_cost, current_value, replacement_cost, in_service_date,
            odometer_miles, status)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            data["unit_number"], data["department"], data["vehicle_class"],
            data.get("make"), data.get("model"), data.get("model_year"),
            data.get("acquisition_cost"), data["current_value"], data["replacement_cost"],
            data["in_service_date"], data.get("odometer_miles", 0), data.get("status", "active"),
        ),
    )
    db.commit()
    return get_vehicle(cur.lastrowid)


def update_vehicle(vehicle_id, data):
    allowed = {"department", "vehicle_class", "make", "model", "model_year",
               "acquisition_cost", "current_value", "replacement_cost",
               "in_service_date", "odometer_miles", "status"}
    fields = {k: v for k, v in data.items() if k in allowed}
    if not fields:
        return get_vehicle(vehicle_id)
    assigns = ", ".join(f"{k} = ?" for k in fields)
    db = get_db()
    db.execute(f"UPDATE vehicle SET {assigns} WHERE id = ?", list(fields.values()) + [vehicle_id])
    db.commit()
    return get_vehicle(vehicle_id)


# --------------------------------------------------------------------------- #
# Repairs
# --------------------------------------------------------------------------- #

def list_repairs(vehicle_id):
    rows = get_db().execute(
        "SELECT * FROM repair WHERE vehicle_id = ? ORDER BY service_date DESC",
        (vehicle_id,),
    ).fetchall()
    return [_row(r) for r in rows]


def create_repair(data):
    db = get_db()
    cur = db.execute(
        """INSERT INTO repair (vehicle_id, service_date, description, cost, downtime_hours, category)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (
            data["vehicle_id"],
            data.get("service_date") or date.today().isoformat(),
            data.get("description"),
            data.get("cost", 0),
            data.get("downtime_hours", 0),
            data.get("category", "corrective"),
        ),
    )
    db.commit()
    return _row(db.execute("SELECT * FROM repair WHERE id = ?", (cur.lastrowid,)).fetchone())


# --------------------------------------------------------------------------- #
# Fleet-level analysis
# --------------------------------------------------------------------------- #

def departments():
    rows = get_db().execute(
        "SELECT department, COUNT(*) AS units FROM vehicle GROUP BY department ORDER BY department"
    ).fetchall()
    return [_row(r) for r in rows]


def fleet_summary():
    vehicles = list_vehicles()
    total = len(vehicles)
    recs = {"KEEP": 0, "MONITOR": 0, "REPLACE": 0}
    over_40 = 0
    annual_spend = 0.0
    age_sum = 0.0
    downtime_sum = 0.0
    for v in vehicles:
        recs[v["recommendation"]] += 1
        if v["metrics"]["repair_to_value"] >= analytics.REPAIR_TO_VALUE_REPLACE:
            over_40 += 1
        annual_spend += v["metrics"]["annual_repair_cost"]
        age_sum += v["metrics"]["age_years"]
        downtime_sum += v["metrics"]["annual_downtime_hours"]
    return {
        "total_units": total,
        "recommend_replace": recs["REPLACE"],
        "recommend_monitor": recs["MONITOR"],
        "recommend_keep": recs["KEEP"],
        "over_40pct_rule": over_40,
        "annual_repair_spend": round(annual_spend),
        "annual_downtime_hours": round(downtime_sum),
        "avg_age_years": round(age_sum / total, 1) if total else 0,
    }


def replacement_candidates(limit=None):
    vehicles = [v for v in list_vehicles() if v["recommendation"] in ("REPLACE", "MONITOR")]
    vehicles.sort(key=lambda v: v["replacement_score"], reverse=True)
    return vehicles[:limit] if limit else vehicles


def replacement_plan(budget):
    candidates = []
    for v in list_vehicles():
        if v["recommendation"] == "REPLACE" and v["projected_annual_savings"] > 0:
            candidates.append({
                "id": v["id"],
                "unit_number": v["unit_number"],
                "department": v["department"],
                "vehicle_class": v["vehicle_class"],
                "replacement_cost": v["replacement_cost"],
                "projected_annual_savings": v["projected_annual_savings"],
                "replacement_score": v["replacement_score"],
            })
    return analytics.build_replacement_plan(candidates, budget)
