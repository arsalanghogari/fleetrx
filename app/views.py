"""Web UI blueprint — server-rendered pages.

First paint is rendered server-side from the data layer; the interactive budget
planner and the log-repair action call the JSON API from app.js.
"""

from flask import Blueprint, render_template
from . import db

views_bp = Blueprint("views", __name__)


@views_bp.get("/")
def dashboard():
    return render_template(
        "dashboard.html",
        summary=db.fleet_summary(),
        candidates=db.replacement_candidates(limit=8),
    )


@views_bp.get("/vehicles")
def vehicles():
    return render_template(
        "vehicles.html",
        vehicles=db.list_vehicles(),
        departments=db.departments(),
    )


@views_bp.get("/vehicles/<int:vehicle_id>")
def vehicle_detail(vehicle_id):
    v = db.get_vehicle(vehicle_id)
    if v is None:
        return render_template("not_found.html"), 404
    return render_template("vehicle_detail.html", v=v, repairs=db.list_repairs(vehicle_id))
