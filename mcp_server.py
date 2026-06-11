"""FleetRx MCP server.

Exposes the fleet repair-or-replace decision engine to AI agents via the Model
Context Protocol. A fleet manager can ask an assistant to "rank the worst units"
or "build a $2M replacement plan and tell me the payback," and the agent calls
these tools to answer with real numbers.

Design note: this server is a thin adapter. Every tool calls the same REST API
the browser uses (FAMM_API_BASE, default http://127.0.0.1:5000/api) via
requests, so the scoring and optimization logic live in exactly one place.

Run:
    pip install mcp requests
    python mcp_server.py        # Flask app must already be running
"""

import os
import requests
from mcp.server.fastmcp import FastMCP

API_BASE = os.environ.get("FLEETRX_API_BASE", "http://127.0.0.1:5000/api")
mcp = FastMCP("fleetrx")


def _get(path, **params):
    r = requests.get(f"{API_BASE}{path}", params={k: v for k, v in params.items() if v}, timeout=15)
    r.raise_for_status()
    return r.json()


def _post(path, payload):
    r = requests.post(f"{API_BASE}{path}", json=payload, timeout=15)
    r.raise_for_status()
    return r.json()


@mcp.tool()
def get_fleet_summary() -> dict:
    """Headline fleet metrics: total units, how many are recommended for
    replacement / monitoring / keeping, how many are past the 40%-of-value rule,
    annual repair spend, total downtime hours, and average fleet age."""
    return _get("/fleet/summary")


@mcp.tool()
def list_vehicles(department: str = "", vehicle_class: str = "", recommendation: str = "") -> list:
    """List fleet vehicles with their lifecycle analysis, optionally filtered.

    Args:
        department: e.g. Sanitation, Street Services, Transportation (optional)
        vehicle_class: Sedan | Light Truck | Heavy Truck | Refuse Truck | Street Sweeper (optional)
        recommendation: KEEP | MONITOR | REPLACE (optional)
    """
    return _get("/vehicles", department=department, vehicle_class=vehicle_class, recommendation=recommendation)


@mcp.tool()
def get_vehicle_analysis(vehicle_id: int) -> dict:
    """Full repair-or-replace analysis for one vehicle: economics, the 0-100
    replacement score, the signal breakdown, projected annual savings, payback,
    and plain-language reasons for the recommendation."""
    return _get(f"/vehicles/{vehicle_id}")


@mcp.tool()
def get_replacement_candidates(limit: int = 0) -> list:
    """Vehicles recommended for replacement or monitoring, ranked worst-first by
    replacement score. Pass a limit to cap the list (0 = all)."""
    return _get("/analysis/replacement-candidates", limit=(limit or None))


@mcp.tool()
def build_replacement_plan(budget: float) -> dict:
    """Given a replacement budget, return the set of vehicles to replace that
    recovers the most annual cost per dollar spent without exceeding the budget,
    plus totals (units, spend, remaining, annual savings, blended payback).

    Args:
        budget: total replacement dollars available
    """
    return _post("/analysis/replacement-plan", {"budget": budget})


@mcp.tool()
def log_repair(vehicle_id: int, cost: float, downtime_hours: float = 0,
               description: str = "", category: str = "corrective") -> dict:
    """Record a repair event against a vehicle. New repairs immediately change
    that vehicle's annual costs and may change its recommendation.

    Args:
        vehicle_id: the vehicle repaired
        cost: repair cost in dollars
        downtime_hours: hours the unit was out of service
        description: what was done
        category: preventive | corrective | accident
    """
    return _post("/repairs", {
        "vehicle_id": vehicle_id, "cost": cost, "downtime_hours": downtime_hours,
        "description": description, "category": category,
    })


if __name__ == "__main__":
    mcp.run()
