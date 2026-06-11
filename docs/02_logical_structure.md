# Logical Structure — FleetRx

This document describes the architecture, the data model, the analytics pipeline,
and the request flows. The companion **Technical Implementation Guide** gives the
exact, reproducible build steps and the scoring math.

## 1. Architectural overview

FleetRx is layered, with **one authoritative data path**. The browser UI and the
AI agent both reach the engine only through the same JSON API. The decision logic
(scoring, recommendation, optimization) lives in a single pure-Python module that
the API calls — so the human and the agent always get identical answers.

```
        ┌──────────────────────────┐        ┌──────────────────────────┐
        │     Browser frontend     │        │   AI agent / MCP client  │
        │  (Jinja + app.js fetch)  │        │  "build a $2M plan…"     │
        └────────────┬─────────────┘        └────────────┬─────────────┘
                     │ HTTP (JSON)                         │ MCP tool calls (stdio)
                     │                                     ▼
                     │                          ┌────────────────────────┐
                     │                          │  MCP server            │
                     │                          │  (mcp_server.py)       │
                     │                          │  thin adapter          │
                     │                          └───────────┬────────────┘
                     │                                       │ HTTP (JSON) via requests
                     ▼                                       ▼
        ┌─────────────────────────────────────────────────────────────────┐
        │                       JSON API  (app/api.py)                      │
        │     CRUD + analysis endpoints. The single integration surface.    │
        └───────────────┬───────────────────────────────┬──────────────────┘
                        │ python calls                    │ python calls
                        ▼                                 ▼
        ┌───────────────────────────────┐   ┌───────────────────────────────┐
        │   Data access layer (db.py)   │──▶│   Analytics core (analytics.py)│
        │   SQL + raw metric aggregates │   │   score · recommend · savings  │
        │                               │   │   · budget optimizer (pure)    │
        └───────────────┬───────────────┘   └───────────────────────────────┘
                        │ sqlite3
                        ▼
        ┌───────────────────────────────┐
        │   SQLite database             │
        │   vehicle · repair            │
        └───────────────────────────────┘
```

The separation of **db.py** (data + aggregation) from **analytics.py** (pure
decision math) is the key structural choice: the math has no database or framework
dependency, so it is independently testable and the recommendations are auditable.

## 2. Components

| Component | File | Responsibility |
|-----------|------|----------------|
| App factory | `app/__init__.py` | Build app, register blueprints, CLI commands |
| Data layer | `app/db.py` | Connections, all SQL, raw metric aggregates |
| Analytics core | `app/analytics.py` | Scoring, recommendation, savings, optimizer |
| Schema | `app/schema.sql` | `vehicle` and `repair` tables |
| Seed | `app/seed.py` | Sample municipal fleet + repair histories |
| JSON API | `app/api.py` | CRUD + analysis endpoints |
| Web views | `app/views.py` | Server-rendered pages |
| Templates | `app/templates/*.html` | Dashboard, fleet list, vehicle detail |
| Frontend JS | `app/static/app.js` | Budget planner, log-repair, filters (via API) |
| MCP server | `mcp_server.py` | Exposes the engine as agent tools |
| Entry point | `run.py` | Dev server |

## 3. Data model

Two tables. A vehicle accumulates many repairs.

```
 vehicle (1) ───< (many) repair
```

**vehicle** — `id, unit_number, department, vehicle_class, make, model,
model_year, acquisition_cost, current_value, replacement_cost, in_service_date,
odometer_miles, status`

**repair** — `id, vehicle_id→vehicle, service_date, description, cost,
downtime_hours, category[preventive|corrective|accident]`

Everything analytical is **computed, never stored**, so it is always current:

- *Raw metrics* (db.py, from SQL + the vehicle row): age, lifetime repair cost,
  trailing-12-month repair cost, trailing-12-month downtime, cost-per-mile, and
  repair-to-value ratio.
- *Derived decision* (analytics.py, from the metrics): three 0–100 signals, the
  weighted replacement score, the KEEP/MONITOR/REPLACE recommendation, projected
  annual savings, and payback.

## 4. The analytics pipeline

```
 vehicle row + repairs
        │
        ▼  db.compute_metrics()                 (SQL aggregation + date math)
 raw metrics  { age, repair_to_value, annual_downtime, odometer, … }
        │
        ▼  analytics.signals()                  (normalize against thresholds)
 signals  { ratio 0-100, downtime 0-100, usage 0-100 }
        │
        ├─▶ analytics.replacement_score()       (weighted blend → 0-100)
        ├─▶ analytics.recommend()               (bands + 40% hard trigger)
        └─▶ analytics.projected_annual_savings()(keep-cost − new-unit-cost)
        │
        ▼  (across the fleet)
 analytics.build_replacement_plan(budget)        (greedy savings-per-dollar knapsack)
```

The thresholds and weights — the 40%-of-value rule, the 72-hour downtime mark, the
per-class service lives and cost-growth rates — are declared as named constants in
`analytics.py`, so policy changes are one-line edits, not code rewrites.

## 5. Key data flows

**A. A manager runs a budget plan (browser)**
1. User enters a budget and clicks "Build plan."
2. `app.js` sends `POST /api/analysis/replacement-plan {budget}`.
3. The API asks db.py for all REPLACE-recommended units with positive savings;
   db.py builds them via the analytics pipeline.
4. `analytics.build_replacement_plan` greedily selects by savings-per-dollar.
5. The API returns the chosen units + roll-up totals; the page renders them.

**B. An AI agent answers "build a $2M plan and tell me the payback"**
1. Agent calls the MCP tool `build_replacement_plan(budget=2000000)`.
2. The MCP server issues the same `POST /api/analysis/replacement-plan`.
3. Identical logic runs; the agent receives the plan, payback included.

**C. A new repair changes a recommendation**
1. `POST /api/repairs` (from the log-repair drawer or the agent's `log_repair`).
2. The row is inserted; nothing derived is cached, so the next read of that
   vehicle recomputes its metrics, score, and recommendation from scratch.

## 6. Why these choices

- **Pure analytics module** — recommendations are deterministic and unit-testable,
  which matters for a tool whose output justifies spending public money.
- **API as the only path** — the agent cannot reach a state a person couldn't, and
  the scoring logic exists once.
- **Standard-library SQLite** — runs immediately with no setup; the data layer is
  isolated, so moving to PostgreSQL touches only `db.py` and a connection string.
