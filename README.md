# FleetRx — Fleet Repair-or-Replace Decision Engine

A decision-support tool for a municipal fleet operator. FleetRx scores every
vehicle for replacement pressure, recommends KEEP / MONITOR / REPLACE with
explainable reasons, estimates the annual savings of replacing each unit, and —
given a budget — builds the replacement plan that recovers the most cost per
dollar. The whole engine is exposed through an **MCP server** so an AI agent can
answer fleet questions in plain language.

Built with Python's standard-library SQLite (no database to install) and no
front-end build step.

## Submission packet

| Component | Location |
|---|---|
| Business Statement | `docs/01_business_statement.md` |
| Logical Structure / Architecture | `docs/02_logical_structure.md` |
| Technical Implementation Guide (the blueprint) | `docs/03_technical_implementation_guide.md` |
| Application Code | `app/`, `mcp_server.py`, `run.py` |

The `docs/` files are written as a precise blueprint — schema, the exact scoring
and optimization algorithm, every API endpoint, and every MCP tool — so the app
can be regenerated from the text alone.

## Quick start

```bash
# Requires Python>=3.12
pip install -r requirements.txt
flask --app app seed-db     # create tables + load the sample fleet
python run.py               # http://127.0.0.1:5000
```

The seeded fleet spans real City departments and all five vehicle classes, tuned
so KEEP, MONITOR, and REPLACE cases (including several past the 40%-of-value rule)
are all visible immediately.

### Drive it with an AI agent

```bash
pip install mcp requests    # already in requirements.txt
python mcp_server.py        # second terminal, with the web app running
```

Point an MCP client (e.g. Claude Desktop) at `mcp_server.py`. Then ask it to
"rank the worst units," "build a $2M replacement plan and tell me the payback," or
"what's driving the recommendation on SAN-4471?" — it calls the same API the
browser uses.

## How the recommendation works

Each vehicle gets three 0–100 signals — repair-cost-to-value, annual downtime, and
age/mileage against its class service life — blended into a replacement score. The
industry "40% rule" (annual repairs over 40% of the unit's value) is a hard
REPLACE trigger. Projected savings compare next year's grown operating cost
against a new unit's expected upkeep. The budget planner is a greedy
savings-per-dollar selection over the replace-recommended units.

All thresholds and weights are named constants in `app/analytics.py`.

## What to look at first

- `app/analytics.py` — the decision math, pure and testable.
- `app/db.py` — the SQL aggregates that feed it.
- `mcp_server.py` — the agent interface.

## Architecture in one line

`Browser & AI agent → JSON API → data layer + pure analytics core → SQLite.`
Human and agent share one path, so the decision logic lives in exactly one place.
