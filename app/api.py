"""JSON API blueprint.

The single integration surface. The browser frontend and the MCP server both
call exactly these endpoints. Analysis endpoints expose the decision engine:
fleet summary, ranked replacement candidates, and the budget optimizer.
"""

from flask import Blueprint, jsonify, request, abort
from . import db

api_bp = Blueprint("api", __name__)

VALID_STATUS = {"active", "out_of_service", "surplus"}
VALID_CATEGORY = {"preventive", "corrective", "accident"}


@api_bp.get("/health")
def health():
    return jsonify({"status": "ok"})


@api_bp.get("/departments")
def departments():
    return jsonify(db.departments())


# ---- Vehicles ------------------------------------------------------------- #

@api_bp.get("/vehicles")
def vehicles():
    return jsonify(db.list_vehicles(
        department=request.args.get("department"),
        vehicle_class=request.args.get("vehicle_class"),
        recommendation=request.args.get("recommendation"),
        status=request.args.get("status"),
    ))


@api_bp.get("/vehicles/<int:vehicle_id>")
def vehicle_detail(vehicle_id):
    v = db.get_vehicle(vehicle_id)
    if v is None:
        abort(404, description="Vehicle not found")
    return jsonify(v)


@api_bp.get("/vehicles/<int:vehicle_id>/repairs")
def vehicle_repairs(vehicle_id):
    if db.get_vehicle(vehicle_id) is None:
        abort(404, description="Vehicle not found")
    return jsonify(db.list_repairs(vehicle_id))


@api_bp.post("/vehicles")
def create_vehicle():
    data = request.get_json(force=True, silent=True) or {}
    for f in ("unit_number", "department", "vehicle_class", "current_value",
              "replacement_cost", "in_service_date"):
        if data.get(f) in (None, ""):
            abort(400, description=f"'{f}' is required")
    if data.get("status") and data["status"] not in VALID_STATUS:
        abort(400, description="invalid status")
    return jsonify(db.create_vehicle(data)), 201


@api_bp.patch("/vehicles/<int:vehicle_id>")
def patch_vehicle(vehicle_id):
    if db.get_vehicle(vehicle_id) is None:
        abort(404, description="Vehicle not found")
    data = request.get_json(force=True, silent=True) or {}
    if data.get("status") and data["status"] not in VALID_STATUS:
        abort(400, description="invalid status")
    return jsonify(db.update_vehicle(vehicle_id, data))


# ---- Repairs -------------------------------------------------------------- #

@api_bp.post("/repairs")
def create_repair():
    data = request.get_json(force=True, silent=True) or {}
    if not data.get("vehicle_id"):
        abort(400, description="'vehicle_id' is required")
    if db.get_vehicle(data["vehicle_id"]) is None:
        abort(400, description="vehicle_id does not exist")
    if data.get("category") and data["category"] not in VALID_CATEGORY:
        abort(400, description="invalid category")
    return jsonify(db.create_repair(data)), 201


# ---- Analysis ------------------------------------------------------------- #

@api_bp.get("/fleet/summary")
def fleet_summary():
    return jsonify(db.fleet_summary())


@api_bp.get("/analysis/replacement-candidates")
def replacement_candidates():
    limit = request.args.get("limit", type=int)
    return jsonify(db.replacement_candidates(limit=limit))


@api_bp.post("/analysis/replacement-plan")
def replacement_plan():
    data = request.get_json(force=True, silent=True) or {}
    budget = data.get("budget")
    if budget is None or budget < 0:
        abort(400, description="'budget' (non-negative number) is required")
    return jsonify(db.replacement_plan(float(budget)))


# ---- Errors --------------------------------------------------------------- #

@api_bp.errorhandler(400)
@api_bp.errorhandler(404)
def json_error(err):
    return jsonify({"error": err.description}), err.code
